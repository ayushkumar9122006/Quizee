"""
7-day free trial, then 30-day passes (one-time payment, no auto-renewal) via Razorpay. Two plans:

  main      JEE Main plan (₹99):            JEE Main full syllabus, part syllabus and formula tests
  advanced  JEE Main + Advanced plan (₹199): everything above + JEE Advanced full syllabus tests

Each plan has its own end date (users.access_until = Main, users.advanced_until = Main + Advanced),
so buying one never shortens the other.

Free (users.trial_until, separate from the plans since 12 Dec 2026): for 7 days from the first check
a new student can write only the tests the admin marked "free" (quizzes.is_free, e.g. JEE Main Test 1
and Test 2). Every other test is locked until they buy a plan; after the 7 days the free tests lock too.
A student's tag is worked out from the dates: JEE Main + Advanced (advanced_until running), JEE Main
(access_until running) or Free. The admin can put any student on any tag for N days (set_plan).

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
    """Start the free trial (Free tag: free tests only) the first time a student is checked (payments on).
    A student who has had a plan before gets no new trial."""
    if _is_admin(user):
        return None
    if user.trial_until is None and user.access_until is None and user.advanced_until is None:
        user.trial_until = max(user.created_at or _now(), _now()) + timedelta(days=settings.trial_days)
        await db.flush()
    return user.trial_until


def _active(d: Optional[datetime]) -> bool:
    return d is not None and d > _now()


def current_plan(user: User) -> Optional[str]:
    """"advanced" (JEE Main + Advanced), "main" (JEE Main) or None (Free tag / nothing running)."""
    if _active(user.advanced_until):
        return "advanced"
    if _active(user.access_until):
        return "main"
    return None


def _until(user: User, plan: str) -> Optional[datetime]:
    """Access end for a plan. Main + Advanced covers Main."""
    if plan == "advanced":
        return user.advanced_until
    vals = [d for d in (user.access_until, user.advanced_until) if d]
    return max(vals) if vals else None


class Access:
    """What one student may start right now (worked out once per request)."""

    def __init__(self, everything: bool = False, user: Optional[User] = None):
        self.everything, self.user = everything, user

    def can_start(self, category: Optional[str] = None, is_free: bool = False) -> bool:
        if self.everything:
            return True
        if _active(_until(self.user, plan_for_category(category))):
            return True
        # a free test: open on the Free tag while it runs, and with any running plan
        return bool(is_free) and (_active(self.user.trial_until) or current_plan(self.user) is not None)

    def lock_reason(self, category: Optional[str] = None, is_free: bool = False) -> Optional[str]:
        if self.can_start(category, is_free):
            return None
        if current_plan(self.user) == "main" and plan_for_category(category) == "advanced":
            return "advanced"
        if _active(self.user.trial_until):
            return "trial"              # Free tag running, but this test is not a free one
        if self.user.access_until or self.user.advanced_until:
            return "expired"            # had a plan, it ended
        return "trial_over"


async def access_for(db: AsyncSession, user: User) -> Access:
    if not settings.payments_enabled or _is_admin(user):
        return Access(everything=True)
    await ensure_access_until(db, user)
    return Access(user=user)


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
    plan = current_plan(user)
    if plan:
        return {**out, "status": "active", "plan": plan,
                "access_until": _until(user, "main"), "advanced_until": user.advanced_until,
                "days_left": _left(_until(user, "main")), "advanced_days_left": _left(user.advanced_until)}
    if _active(user.trial_until):
        return {**out, "status": "trial", "plan": None, "access_until": user.trial_until, "advanced_until": None,
                "days_left": _left(user.trial_until), "advanced_days_left": 0}
    return {**out, "status": "expired", "plan": None, "access_until": _until(user, "main") or user.trial_until,
            "advanced_until": user.advanced_until, "days_left": 0, "advanced_days_left": 0}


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
    payment.access_until = await _extend(db, payment.user_id, payment.days, payment.plan or "main")
    await db.flush()
    return payment


TAGS = ("free", "main", "advanced")


async def set_plan(db: AsyncSession, user_id: str, plan: str, days: int, note: str = "") -> Payment:
    """
    Admin puts a student on a tag for `days`: "free" (free tests only), "main" (JEE Main) or
    "advanced" (JEE Main + Advanced). Same tag as now → the days are added after the current end;
    another tag → the current one ends now and the new one runs from today. Saved as a ₹0 "granted" row.
    """
    if plan not in TAGS:
        raise ValueError("unknown plan")
    user = (await db.execute(select(User).where(User.id == user_id).with_for_update())).scalar_one()
    now = _now()

    def end(attr: str) -> None:
        if _active(getattr(user, attr)):
            setattr(user, attr, now)

    cur = current_plan(user)
    if plan == "free":
        end("access_until")
        end("advanced_until")
        start = user.trial_until if (cur is None and _active(user.trial_until)) else now
        user.trial_until = start + timedelta(days=days)
        until = user.trial_until
    elif plan == "main":
        if cur == "advanced":
            end("advanced_until")
        user.access_until = max(user.access_until or now, now) + timedelta(days=days)
        until = user.access_until
    else:
        if cur == "main":
            end("access_until")
        user.advanced_until = max(user.advanced_until or now, now) + timedelta(days=days)
        until = user.advanced_until
    p = Payment(user_id=user_id, amount_paise=0, days=days, plan=plan, status="granted",
                note=(note or "Set by admin")[:255], access_until=until, paid_at=now)
    db.add(p)
    await db.flush()
    return p


async def grant_days(db: AsyncSession, user_id: str, days: int, note: str = "", plan: str = "advanced") -> Payment:
    """Older name: add days on a plan (see set_plan)."""
    return await set_plan(db, user_id, plan if plan in TAGS else "advanced", days, note or "Free days from admin")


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
    # when the student loses access: the later of the two plans, or the Free tag's end
    end = _until(user, "main") if current_plan(user) else (user.trial_until if _active(user.trial_until) else None)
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
    Everything: admins, payments switched off. Free tag / ended: both plans' tests (shown locked).
    Students on a plan: that plan's tests.
    """
    if not settings.payments_enabled or _is_admin(user):
        return None
    await ensure_access_until(db, user)
    plan = current_plan(user)
    return {plan} if plan else {"main", "advanced"}


def visible_to(audience: Optional[str], plans: Optional[set]) -> bool:
    return plans is None or (audience or "all") == "all" or audience in plans
