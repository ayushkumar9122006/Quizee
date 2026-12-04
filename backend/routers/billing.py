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
  POST /billing/grant                   give free days (toppers, refunds, problems)
"""
import json
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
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
    names = {k: v["name"] for k, v in bs.plans().items()}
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
    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    paid = select(Payment.user_id).where(Payment.status.in_(["paid", "granted"])).distinct().subquery()
    base = select(User).where(User.role == UserRole.student.value)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        base = base.where(or_(func.lower(User.name).like(like), func.lower(User.email).like(like)))
    live = or_(User.access_until > now, User.advanced_until > now)
    ended = (or_(User.access_until.is_not(None), User.advanced_until.is_not(None))
             & or_(User.access_until.is_(None), User.access_until <= now)
             & or_(User.advanced_until.is_(None), User.advanced_until <= now))
    if status == "expired":
        base = base.where(ended)
    elif status == "active":
        base = base.where(live, User.id.in_(select(paid.c.user_id)))
    elif status == "trial":
        base = base.where(or_(live, (User.access_until.is_(None) & User.advanced_until.is_(None))), User.id.not_in(select(paid.c.user_id)))
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar()
    per_page = max(1, min(per_page, 200))
    pages = max(1, -(-total // per_page))
    page = max(1, min(page, pages))
    users = (await db.execute(base.order_by(User.created_at.desc()).offset((page - 1) * per_page).limit(per_page))).scalars().all()
    ids = [u.id for u in users]
    pay_rows = (await db.execute(
        select(Payment.user_id, func.count(), func.coalesce(func.sum(Payment.amount_paise), 0), func.max(Payment.paid_at))
        .where(Payment.user_id.in_(ids or ["-"]), Payment.status.in_(["paid", "granted"])).group_by(Payment.user_id)
    )).all()
    pays = {r[0]: r[1:] for r in pay_rows}
    rows = []
    for u in users:
        n, amount, last = pays.get(u.id, (0, 0, None))
        paid_any = (amount or 0) > 0 or n > 0
        main_end = bs._until(u, "main")
        if not settings.payments_enabled and main_end is None:
            st = "free"
        elif main_end is None or main_end > now:
            st = "active" if paid_any else "trial"
        else:
            st = "expired"
        plan = "advanced" if (u.advanced_until and u.advanced_until > now) else ("main" if main_end and main_end > now else None)
        rows.append({
            "id": u.id, "name": u.name, "email": u.email, "status": st, "plan": plan,
            "access_until": main_end, "advanced_until": u.advanced_until,
            "payments": n, "paid_total_paise": int(amount or 0), "last_payment_at": last, "joined": u.created_at,
        })
    month = (await db.execute(
        select(func.count(), func.coalesce(func.sum(Payment.amount_paise), 0))
        .where(Payment.status == "paid", Payment.paid_at >= month_start)
    )).one()
    counts = {
        "active": (await db.execute(select(func.count()).select_from(User).where(
            User.role == UserRole.student.value, live, User.id.in_(select(paid.c.user_id))))).scalar(),
        "expired": (await db.execute(select(func.count()).select_from(User).where(
            User.role == UserRole.student.value, ended))).scalar(),
    }
    return {
        "enabled": settings.payments_enabled,
        "students": rows, "page": page, "pages": pages, "total": total,
        "month": {"payments": month[0], "amount_paise": int(month[1])},
        "counts": counts,
    }


@router.post("/grant")
async def grant(data: GrantIn, db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    u = (await db.execute(select(User).where(User.id == data.user_id))).scalar_one_or_none()
    if not u or u.role == UserRole.admin:
        raise HTTPException(status_code=404, detail="Student not found")
    p = await bs.grant_days(db, u.id, data.days, data.note, data.plan)
    return {"ok": True, "access_until": p.access_until, "plan": p.plan}
