"""
7-day free trial, then 30-day passes (one-time payment, no auto-renewal) via Razorpay. Two plans:

  main      JEE Main plan (₹99):            JEE Main full syllabus, part syllabus and formula tests
  advanced  JEE Main + Advanced plan (₹199): everything above + JEE Advanced full syllabus tests

Each plan has its own end date (users.access_until = Main, users.advanced_until = Main + Advanced),
so buying one never shortens the other.

Free trial: for 7 days from the first check a student who has never paid can write only the tests
the admin marked "free" (quizzes.is_free, e.g. JEE Main Test 1 and Test 2). Every other test is
locked until they buy a plan; after the 7 days the free tests are locked too. The first payment
(or free days from the admin) ends the trial, so paid days always count from that day.

Flow:  POST /billing/order {plan} → Razorpay order (server-side amount)
       Razorpay Checkout in the browser
       POST /billing/verify → HMAC-SHA256(order_id|payment_id, key_secret) must match, then +30 days
       POST /billing/webhook (Razorpay → server) catches payments where the student closed the app
Access is extended exactly once per order (row status "created" → "paid").

Nothing is enforced until settings.payments_enabled (PAYMENTS_ENABLED=true and keys set).
Existing students get their trial counted from the first time they are checked after that.
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta
from typing import Optional

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database.config import settings
from models.all_models import Payment, User, UserRole

REMIND_DAYS = 2
ADVANCED_ONLY = {"jee_advanced"}   # test categories that need the Main + Advanced plan


def plans() -> dict:
    return {
        "main": {"id": "main", "name": "JEE Main", "price_paise": settings.pass_main_paise, "days": settings.pass_days,
                 "includes": ["JEE Main full syllabus tests", "Part syllabus tests", "Formula tests"]},
        "advanced": {"id": "advanced", "name": "JEE Main + Advanced", "price_paise": settings.pass_advanced_paise, "days": settings.pass_days,
                     "includes": ["JEE Main full syllabus tests", "JEE Advanced full syllabus tests", "Part syllabus tests", "Formula tests"]},
    }


def plan_for_category(category: Optional[str]) -> str:
    return "advanced" if (category or "jee_main") in ADVANCED_ONLY else "main"


def _now() -> datetime:
    return datetime.utcnow()


def _is_admin(user: User) -> bool:
    return user.role in (UserRole.admin, "admin")


# ── access ────────────────────────────────────────────────────────────────────

async def ensure_access_until(db: AsyncSession, user: User) -> Optional[datetime]:
    """Start the free trial (both plans) the first time a student is checked (payments on)."""
    if _is_admin(user):
        return None
    if user.access_until is None and user.advanced_until is None:
        end = max(user.created_at or _now(), _now()) + timedelta(days=settings.trial_days)
        user.access_until = end
        user.advanced_until = end
        await db.flush()
    return user.access_until


def _until(user: User, plan: str) -> Optional[datetime]:
    """Access end for a plan. Main + Advanced covers Main."""
    if plan == "advanced":
        return user.advanced_until
    vals = [d for d in (user.access_until, user.advanced_until) if d]
    return max(vals) if vals else None


async def _has_paid(db: AsyncSession, user_id: str, exclude_id: Optional[str] = None) -> bool:
    q = select(Payment.id).where(Payment.user_id == user_id, Payment.status.in_(["paid", "granted"]))
    if exclude_id:
        q = q.where(Payment.id != exclude_id)
    return (await db.execute(q.limit(1))).first() is not None


class Access:
    """What one student may start right now (worked out once per request)."""

    def __init__(self, everything: bool = False, paid: bool = False, user: Optional[User] = None):
        self.everything, self.paid, self.user = everything, paid, user

    def can_start(self, category: Optional[str] = None, is_free: bool = False) -> bool:
        if self.everything:
            return True
        now = _now()
        if not self.paid:   # free trial: only the free tests, only while the trial lasts
            until = _until(self.user, "main")
            return bool(is_free) and until is not None and until > now
        until = _until(self.user, plan_for_category(category))
        if until is not None and until > now:
            return True
        # a free test is open to anyone with an active plan, whatever its category
        return bool(is_free) and (_until(self.user, "main") or now) > now

    def lock_reason(self, category: Optional[str] = None, is_free: bool = False) -> Optional[str]:
        if self.can_start(category, is_free):
            return None
        if not self.paid:
            until = _until(self.user, "main")
            if until is not None and until > _now():
                return "trial"          # trial running, but this test is not a free one
            return "trial_over"
        if plan_for_category(category) == "advanced" and _until(self.user, "main") and _until(self.user, "main") > _now():
            return "advanced"
        return "expired"


async def access_for(db: AsyncSession, user: User) -> Access:
    if not settings.payments_enabled or _is_admin(user):
        return Access(everything=True)
    await ensure_access_until(db, user)
    return Access(paid=await _has_paid(db, user.id), user=user)


async def has_access(db: AsyncSession, user: User, category: Optional[str] = None, is_free: bool = False) -> bool:
    return (await access_for(db, user)).can_start(category, is_free)


async def free_test_titles(db: AsyncSession) -> list[str]:
    from models.all_models import Quiz
    rows = (await db.execute(
        select(Quiz.title).where(Quiz.is_free.is_(True), Quiz.status == "published").order_by(Quiz.created_at)
    )).scalars().all()
    return list(rows)


def _left(until: Optional[datetime]) -> int:
    if not until:
        return 0
    secs = (until - _now()).total_seconds()
    return max(0, int(-(-secs // 86400))) if secs > 0 else 0


async def status_for(db: AsyncSession, user: User) -> dict:
    out = {
        "enabled": settings.payments_enabled,
        "key_id": settings.razorpay_key_id if settings.payments_enabled else None,
        "plans": list(plans().values()),
        "pass_days": settings.pass_days,
        "trial_days": settings.trial_days,
        "free_tests": await free_test_titles(db),
    }
    if not settings.payments_enabled or _is_admin(user):
        return {**out, "status": "free", "plan": None, "access_until": None, "advanced_until": None, "days_left": None, "advanced_days_left": None}
    await ensure_access_until(db, user)
    paid = await _has_paid(db, user.id)
    main_left, adv_left = _left(_until(user, "main")), _left(user.advanced_until)
    if main_left <= 0:
        status, plan = "expired", None
    else:
        status = "active" if paid else "trial"
        plan = "advanced" if adv_left > 0 else "main"
    return {
        **out, "status": status, "plan": plan,
        "access_until": _until(user, "main"), "advanced_until": user.advanced_until,
        "days_left": main_left, "advanced_days_left": adv_left,
    }


async def _end_trial_if_first(db: AsyncSession, user_id: str, exclude_id: Optional[str] = None) -> None:
    """First payment / grant: the trial (free tests only) ends, paid days count from today."""
    if await _has_paid(db, user_id, exclude_id=exclude_id):
        return
    user = (await db.execute(select(User).where(User.id == user_id).with_for_update())).scalar_one()
    if user.access_until and user.access_until > _now():
        user.access_until = None
    if user.advanced_until and user.advanced_until > _now():
        user.advanced_until = None
    await db.flush()


async def _extend(db: AsyncSession, user_id: str, days: int, plan: str) -> datetime:
    user = (await db.execute(select(User).where(User.id == user_id).with_for_update())).scalar_one()
    if plan == "advanced":
        user.advanced_until = max(user.advanced_until or _now(), _now()) + timedelta(days=days)
        until = user.advanced_until
    else:
        user.access_until = max(user.access_until or _now(), _now()) + timedelta(days=days)
        until = user.access_until
    await db.flush()
    return until


# ── Razorpay ─────────────────────────────────────────────────────────────────

def _auth() -> tuple[str, str]:
    return settings.razorpay_key_id, settings.razorpay_key_secret


async def create_order(db: AsyncSession, user: User, plan: str = "main") -> dict:
    """Server decides the amount from the plan; the browser only gets the order id."""
    p = plans().get(plan)
    if not p:
        raise ValueError("Unknown plan")
    payment = Payment(user_id=user.id, amount_paise=p["price_paise"], days=p["days"], plan=plan, status="created")
    db.add(payment)
    await db.flush()
    async with httpx.AsyncClient(timeout=20, auth=_auth()) as client:
        r = await client.post("https://api.razorpay.com/v1/orders", json={
            "amount": p["price_paise"],
            "currency": "INR",
            "receipt": payment.id[:40],
            "notes": {"user_id": user.id, "plan": plan, "pass_days": str(p["days"])},
        })
        r.raise_for_status()
        order = r.json()
    payment.razorpay_order_id = order["id"]
    await db.flush()
    return {
        "order_id": order["id"],
        "amount": p["price_paise"],
        "currency": "INR",
        "key_id": settings.razorpay_key_id,
        "name": user.name,
        "email": user.email,
        "pass_days": p["days"],
        "plan": plan,
        "plan_name": p["name"],
    }


def valid_payment_signature(order_id: str, payment_id: str, signature: str) -> bool:
    expected = hmac.new(settings.razorpay_key_secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def valid_webhook_signature(body: bytes, signature: str) -> bool:
    if not settings.razorpay_webhook_secret:
        return False
    expected = hmac.new(settings.razorpay_webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


async def mark_paid(db: AsyncSession, order_id: str, payment_id: str) -> Optional[Payment]:
    """Add the pass once. Returns the payment if this call added it, None if it was already added / unknown."""
    res = await db.execute(
        update(Payment)
        .where(Payment.razorpay_order_id == order_id, Payment.status.in_(["created", "failed"]))
        .values(status="paid", razorpay_payment_id=payment_id, paid_at=_now())
        .returning(Payment.id)
    )
    pid = res.scalar_one_or_none()
    if not pid:
        return None
    payment = (await db.execute(select(Payment).where(Payment.id == pid))).scalar_one()
    await _end_trial_if_first(db, payment.user_id, exclude_id=payment.id)
    payment.access_until = await _extend(db, payment.user_id, payment.days, payment.plan or "main")
    await db.flush()
    return payment


async def grant_days(db: AsyncSession, user_id: str, days: int, note: str = "", plan: str = "advanced") -> Payment:
    plan = plan if plan in ("main", "advanced") else "advanced"
    await _end_trial_if_first(db, user_id)
    until = await _extend(db, user_id, days, plan)
    p = Payment(user_id=user_id, amount_paise=0, days=days, plan=plan, status="granted", note=(note or "Free days from admin")[:255],
                access_until=until, paid_at=_now())
    db.add(p)
    await db.flush()
    return p


# ── emails ────────────────────────────────────────────────────────────────────

def _fmt_day(d: datetime) -> str:
    ist = d + timedelta(hours=5, minutes=30)
    return ist.strftime("%d %b %Y")


async def send_receipt(user_name: str, user_email: str, payment_id: str, amount_paise: int, days: int, until: datetime, plan: str = "main") -> None:
    from services.email_service import send_email, simple_email_html
    lines = [
        f"Hi {user_name}, thank you for your payment.",
        f"Amount: ₹{amount_paise / 100:.2f}",
        f"Plan: {plans().get(plan, {}).get('name', 'QuiZee')} · {days} days",
        f"Payment ID: {payment_id}",
        f"Your access is valid until {_fmt_day(until)}.",
        "You can download a PDF bill any time: QuiZee → Subscription → Your payments → Download bill.",
        "For any problem, reply with your payment ID.",
    ]
    await send_email(user_email, user_name, f"QuiZee receipt · ₹{amount_paise / 100:.0f} · {payment_id}", "\n".join(lines), simple_email_html("Payment receipt", lines))


async def maybe_send_reminder(db: AsyncSession, user: User) -> None:
    """Once per access period: an email when 2 days or less are left."""
    if not settings.payments_enabled or _is_admin(user):
        return
    end = _until(user, "main")   # the later of the two plans: when the student loses all access
    if not end:
        return
    left = end - _now()
    if left <= timedelta(0) or left > timedelta(days=REMIND_DAYS) or user.reminder_sent_for == end:
        return
    user.reminder_sent_for = end
    await db.flush()
    from services.email_service import send_email, simple_email_html
    pl = plans()
    lines = [
        f"Hi {user.name}, your QuiZee access ends on {_fmt_day(end)}.",
        f"To keep writing tests, open QuiZee and tap Subscribe: JEE Main ₹{pl['main']['price_paise'] / 100:.0f} or "
        f"JEE Main + Advanced ₹{pl['advanced']['price_paise'] / 100:.0f}, for {settings.pass_days} days.",
        "Your results and progress stay saved either way.",
    ]
    try:
        await send_email(user.email, user.name, "Your QuiZee access ends in 2 days", "\n".join(lines), simple_email_html("Access ending soon", lines))
    except Exception as e:
        print(f"[billing] reminder email failed: {e}")


# ── who sees plan-limited tests / test plans ──────────────────────────────────

async def viewer_plans(db: AsyncSession, user: User) -> Optional[set]:
    """
    Plans whose tests / test plans this user sees (None = everything).
    Everything: admins, payments switched off, students still on the free trial.
    Paid students: their current plan (the one that ends later).
    """
    if not settings.payments_enabled or _is_admin(user):
        return None
    await ensure_access_until(db, user)
    paid = await _has_paid(db, user.id)
    if not paid:
        return {"main", "advanced"}
    a, m = user.advanced_until, user.access_until
    return {"advanced"} if a and (not m or a >= m) else {"main"}


def visible_to(audience: Optional[str], plans: Optional[set]) -> bool:
    return plans is None or (audience or "all") == "all" or audience in plans
