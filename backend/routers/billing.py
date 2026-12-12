"""
Billing Router — free trial + ₹100 / 30-day passes through Razorpay.

Student:
  GET  /billing/status                  trial / active / expired, days left, price (also sends the 2-days-left email once)
  GET  /billing/payments                the student's own paid passes and free days
  GET  /billing/payments/{id}/receipt   PDF bill for one paid pass
  POST /billing/order                   create a Razorpay order for one pass
  POST /billing/verify                  check Razorpay's signature, then add the days
Razorpay:
  POST /billing/webhook                 payment.captured / order.paid (signed with the webhook secret)
Admin:
  GET  /billing/subscribers             students with status, access end and payments; totals this month
  POST /billing/set-plan                put a student on Free / JEE Main / JEE Main + Advanced for N days
  POST /billing/grant                   older: add days on a plan
"""
import json
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.config import get_db, settings
from models.all_models import Payment, User, UserRole
from services import billing_service as bs
from utils.dependencies import get_current_user, require_admin

router = APIRouter(prefix="/billing", tags=["Billing"])


class VerifyIn(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class GrantIn(BaseModel):
    user_id: str
    days: int = Field(ge=1, le=365)
    note: str = ""
    plan: str = "advanced"


class SetPlanIn(BaseModel):
    user_id: str
    plan: str            # free | main | advanced
    days: int = Field(ge=1, le=365)
    note: str = ""


class OrderIn(BaseModel):
    plan: str = "main"


@router.get("/status")
async def status(background: BackgroundTasks, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    out = await bs.status_for(db, user)
    await bs.maybe_send_reminder(db, user)
    return out


@router.get("/payments")
async def my_payments(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """The student's own paid passes and free days (newest first) for the Subscription page."""
    rows = (await db.execute(
        select(Payment).where(Payment.user_id == user.id, Payment.status.in_(["paid", "granted"]))
        .order_by(Payment.created_at.desc()).limit(50)
    )).scalars().all()
    names = {"free": "Free", **{k: v["name"] for k, v in bs.plans().items()}}
    return [{
        "id": r.id, "plan": r.plan, "plan_name": names.get(r.plan, r.plan), "status": r.status,
        "amount_paise": r.amount_paise, "days": r.days, "payment_id": r.razorpay_payment_id,
        "paid_at": r.paid_at or r.created_at, "access_until": r.access_until,
        "has_bill": r.status == "paid",
    } for r in rows]


@router.get("/payments/{payment_id}/receipt")
async def payment_receipt(payment_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """PDF bill for one paid pass: the student's own, or any for the admin."""
    from services.billing_receipt import build_receipt_pdf, receipt_number
    p = (await db.execute(select(Payment).where(Payment.id == payment_id))).scalar_one_or_none()
    if not p or (p.user_id != user.id and user.role != UserRole.admin):
        raise HTTPException(status_code=404, detail="Payment not found")
    if p.status != "paid":
        raise HTTPException(status_code=400, detail="A bill is available only for paid passes.")
    owner = user if p.user_id == user.id else (await db.execute(select(User).where(User.id == p.user_id))).scalar_one()
    plan_name = bs.plans().get(p.plan or "main", {}).get("name", "QuiZee")
    pdf = build_receipt_pdf(p, owner.name, owner.email, plan_name)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="QuiZee-bill-{receipt_number(p)}.pdf"'})


@router.post("/order")
async def order(data: OrderIn = OrderIn(), db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if not settings.payments_enabled:
        raise HTTPException(status_code=400, detail="Payments are not switched on yet.")
    if user.role == UserRole.admin:
        raise HTTPException(status_code=400, detail="Admins don't need a pass.")
    if data.plan not in bs.plans():
        raise HTTPException(status_code=400, detail="Unknown plan.")
    try:
        return await bs.create_order(db, user, data.plan)
    except Exception as e:
        print(f"[billing] order failed: {e}")
        raise HTTPException(status_code=502, detail="Could not start the payment. Please try again in a minute.")


@router.post("/verify")
async def verify(data: VerifyIn, background: BackgroundTasks, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if not settings.payments_enabled:
        raise HTTPException(status_code=400, detail="Payments are not switched on yet.")
    row = (await db.execute(select(Payment).where(Payment.razorpay_order_id == data.razorpay_order_id))).scalar_one_or_none()
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Payment not found.")
    if not bs.valid_payment_signature(data.razorpay_order_id, data.razorpay_payment_id, data.razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment could not be verified. If money was deducted, it will be added automatically or refunded.")
    added = await bs.mark_paid(db, data.razorpay_order_id, data.razorpay_payment_id)
    await db.commit()
    if added:
        background.add_task(bs.send_receipt, user.name, user.email, data.razorpay_payment_id, added.amount_paise, added.days, added.access_until, added.plan)
    return await bs.status_for(db, user)


@router.post("/webhook")
async def webhook(request: Request, background: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    body = await request.body()
    if not bs.valid_webhook_signature(body, request.headers.get("X-Razorpay-Signature", "")):
        raise HTTPException(status_code=400, detail="Bad signature")
    event = json.loads(body or b"{}")
    if event.get("event") in ("payment.captured", "order.paid"):
        ent = (event.get("payload", {}).get("payment") or {}).get("entity") or {}
        order_id, payment_id = ent.get("order_id"), ent.get("id")
        if order_id and payment_id:
            added = await bs.mark_paid(db, order_id, payment_id)
            await db.commit()
            if added:
                u = (await db.execute(select(User).where(User.id == added.user_id))).scalar_one()
                background.add_task(bs.send_receipt, u.name, u.email, payment_id, added.amount_paise, added.days, added.access_until, added.plan)
    elif event.get("event") == "payment.failed":
        ent = (event.get("payload", {}).get("payment") or {}).get("entity") or {}
        row = (await db.execute(select(Payment).where(Payment.razorpay_order_id == ent.get("order_id")))).scalar_one_or_none()
        if row and row.status == "created":
            row.status = "failed"
    return {"ok": True}


@router.get("/subscribers")
async def subscribers(page: int = 1, per_page: int = 50, q: str = "", status: str = "",
                      db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    """
    Students with their tag (plan: free | main | advanced) and where it came from
    (status: trial = Free tag running, paid = a real payment, given = set by the admin, expired = nothing running).
    Filter (status=): trial, main, advanced, paid, given, expired.
    """
    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    # NULL-safe: "NOT (date > now)" must be true when the date is empty
    def running(col):
        return and_(col.is_not(None), col > now)
    adv_on, main_on, free_on = running(User.advanced_until), running(User.access_until), running(User.trial_until)
    live = or_(adv_on, main_on)
    trial_on = and_(free_on, not_(live))
    # a real payment whose days are still running
    paid_live = select(Payment.user_id).where(Payment.status == "paid", Payment.access_until > now).distinct()
    ended = and_(not_(or_(live, free_on)),
                 or_(User.trial_until.is_not(None), User.access_until.is_not(None), User.advanced_until.is_not(None)))
    student = User.role == UserRole.student.value
    base = select(User).where(student)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        base = base.where(or_(func.lower(User.name).like(like), func.lower(User.email).like(like)))
    filters = {
        "trial": or_(trial_on, and_(User.trial_until.is_(None), User.access_until.is_(None), User.advanced_until.is_(None))),
        "main": and_(main_on, not_(adv_on)),
        "advanced": adv_on,
        "paid": and_(live, User.id.in_(paid_live)),
        "active": live,
        "given": and_(live, User.id.not_in(paid_live)),
        "expired": ended,
    }
    if status in filters:
        base = base.where(filters[status])
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar()
    per_page = max(1, min(per_page, 200))
    pages = max(1, -(-total // per_page))
    page = max(1, min(page, pages))
    users = (await db.execute(base.order_by(User.created_at.desc()).offset((page - 1) * per_page).limit(per_page))).scalars().all()
    ids = [u.id for u in users] or ["-"]
    pay_rows = (await db.execute(
        select(Payment.user_id, func.count(), func.coalesce(func.sum(Payment.amount_paise), 0), func.max(Payment.paid_at))
        .where(Payment.user_id.in_(ids), Payment.status == "paid").group_by(Payment.user_id)
    )).all()
    pays = {r[0]: r[1:] for r in pay_rows}
    paid_now = set((await db.execute(paid_live.where(Payment.user_id.in_(ids)))).scalars().all())
    rows = []
    for u in users:
        n, amount, last = pays.get(u.id, (0, 0, None))
        plan = bs.current_plan(u)
        if plan:
            st, until = ("paid" if u.id in paid_now else "given"), (u.advanced_until if plan == "advanced" else u.access_until)
        elif u.trial_until and u.trial_until > now:
            st, until = "trial", u.trial_until
        elif u.trial_until is None and u.access_until is None and u.advanced_until is None:
            st, until = ("trial" if settings.payments_enabled else "off"), None   # trial starts on their next visit
        else:
            st, until = "expired", max([d for d in (u.trial_until, u.access_until, u.advanced_until) if d])
        rows.append({
            "id": u.id, "name": u.name, "email": u.email, "status": st, "plan": plan or "free",
            "until": until, "access_until": bs._until(u, "main"), "advanced_until": u.advanced_until, "trial_until": u.trial_until,
            "payments": n, "paid_total_paise": int(amount or 0), "last_payment_at": last, "joined": u.created_at,
        })
    month = (await db.execute(
        select(func.count(), func.coalesce(func.sum(Payment.amount_paise), 0))
        .where(Payment.status == "paid", Payment.paid_at >= month_start)
    )).one()

    async def count(cond):
        return (await db.execute(select(func.count()).select_from(User).where(student, cond))).scalar()

    counts = {
        "paid": await count(and_(live, User.id.in_(paid_live))),
        "given": await count(and_(live, User.id.not_in(paid_live))),
        "trial": await count(trial_on),
        "expired": await count(ended),
    }
    counts["active"] = counts["paid"]   # older name
    return {
        "enabled": settings.payments_enabled,
        "students": rows, "page": page, "pages": pages, "total": total,
        "month": {"payments": month[0], "amount_paise": int(month[1])},
        "counts": counts,
    }


@router.post("/set-plan")
async def set_plan(data: SetPlanIn, db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    """Put a student on Free (free tests only), JEE Main or JEE Main + Advanced for N days."""
    if data.plan not in bs.TAGS:
        raise HTTPException(status_code=400, detail="Plan must be free, main or advanced")
    u = (await db.execute(select(User).where(User.id == data.user_id))).scalar_one_or_none()
    if not u or u.role in (UserRole.admin, "admin"):
        raise HTTPException(status_code=404, detail="Student not found")
    p = await bs.set_plan(db, u.id, data.plan, data.days, data.note)
    return {"ok": True, "plan": p.plan, "until": p.access_until}


@router.post("/grant")
async def grant(data: GrantIn, db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    u = (await db.execute(select(User).where(User.id == data.user_id))).scalar_one_or_none()
    if not u or u.role == UserRole.admin:
        raise HTTPException(status_code=404, detail="Student not found")
    p = await bs.grant_days(db, u.id, data.days, data.note, data.plan)
    return {"ok": True, "access_until": p.access_until, "plan": p.plan}
