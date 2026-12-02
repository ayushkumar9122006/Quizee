"""
10-day free trial, then ₹100 for a 30-day pass (one-time payment, no auto-renewal), via Razorpay.

Flow:  POST /billing/order  → Razorpay order (server-side amount)
       Razorpay Checkout in the browser
       POST /billing/verify → HMAC-SHA256(order_id|payment_id, key_secret) must match, then +30 days
       POST /billing/webhook (Razorpay → server) catches payments where the student closed the app
Access is extended exactly once per order (row status "created" → "paid"), so verify + webhook
arriving together can never add 60 days.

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


def _now() -> datetime:
    return datetime.utcnow()


# ── access ────────────────────────────────────────────────────────────────────

async def ensure_access_until(db: AsyncSession, user: User) -> Optional[datetime]:
    """Start the free trial the first time a student is checked (payments on)."""
    if user.role == UserRole.admin or user.role == "admin":
        return None
    if user.access_until is None:
        start = max(user.created_at or _now(), _now())
        user.access_until = start + timedelta(days=settings.trial_days)
        await db.flush()
    return user.access_until


async def has_access(db: AsyncSession, user: User) -> bool:
    if not settings.payments_enabled or user.role in (UserRole.admin, "admin"):
        return True
    until = await ensure_access_until(db, user)
    return until is not None and until > _now()


async def status_for(db: AsyncSession, user: User) -> dict:
    out = {
        "enabled": settings.payments_enabled,
        "key_id": settings.razorpay_key_id if settings.payments_enabled else None,
        "price_paise": settings.pass_price_paise,
        "pass_days": settings.pass_days,
        "trial_days": settings.trial_days,
    }
    if not settings.payments_enabled or user.role in (UserRole.admin, "admin"):
        return {**out, "status": "free", "access_until": None, "days_left": None}
    until = await ensure_access_until(db, user)
    paid = (await db.execute(
        select(Payment.id).where(Payment.user_id == user.id, Payment.status.in_(["paid", "granted"])).limit(1)
    )).first() is not None
    left = (until - _now()).total_seconds() if until else -1
    status = ("active" if paid else "trial") if left > 0 else "expired"
    return {**out, "status": status, "access_until": until, "days_left": max(0, int(-(-left // 86400))) if left > 0 else 0}


async def _extend(db: AsyncSession, user_id: str, days: int) -> datetime:
    user = (await db.execute(select(User).where(User.id == user_id).with_for_update())).scalar_one()
    base = max(user.access_until or _now(), _now())
    user.access_until = base + timedelta(days=days)
    await db.flush()
    return user.access_until


# ── Razorpay ─────────────────────────────────────────────────────────────────

def _auth() -> tuple[str, str]:
    return settings.razorpay_key_id, settings.razorpay_key_secret


async def create_order(db: AsyncSession, user: User) -> dict:
    """Server decides the amount; the browser only gets the order id."""
    payment = Payment(user_id=user.id, amount_paise=settings.pass_price_paise, days=settings.pass_days, status="created")
    db.add(payment)
    await db.flush()
    async with httpx.AsyncClient(timeout=20, auth=_auth()) as client:
        r = await client.post("https://api.razorpay.com/v1/orders", json={
            "amount": settings.pass_price_paise,
            "currency": "INR",
            "receipt": payment.id[:40],
            "notes": {"user_id": user.id, "pass_days": str(settings.pass_days)},
        })
        r.raise_for_status()
        order = r.json()
    payment.razorpay_order_id = order["id"]
    await db.flush()
    return {
        "order_id": order["id"],
        "amount": settings.pass_price_paise,
        "currency": "INR",
        "key_id": settings.razorpay_key_id,
        "name": user.name,
        "email": user.email,
        "pass_days": settings.pass_days,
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
    payment.access_until = await _extend(db, payment.user_id, payment.days)
    await db.flush()
    return payment


async def grant_days(db: AsyncSession, user_id: str, days: int, note: str = "") -> Payment:
    until = await _extend(db, user_id, days)
    p = Payment(user_id=user_id, amount_paise=0, days=days, status="granted", note=(note or "Free days from admin")[:255],
                access_until=until, paid_at=_now())
    db.add(p)
    await db.flush()
    return p


# ── emails ────────────────────────────────────────────────────────────────────

def _fmt_day(d: datetime) -> str:
    ist = d + timedelta(hours=5, minutes=30)
    return ist.strftime("%d %b %Y")


async def send_receipt(user_name: str, user_email: str, payment_id: str, amount_paise: int, days: int, until: datetime) -> None:
    from services.email_service import send_email, simple_email_html
    lines = [
        f"Hi {user_name}, thank you for your payment.",
        f"Amount: ₹{amount_paise / 100:.2f}",
        f"Pass: {days} days of full access",
        f"Payment ID: {payment_id}",
        f"Your access is valid until {_fmt_day(until)}.",
        "Keep this email as your receipt. For any problem, reply with your payment ID.",
    ]
    await send_email(user_email, user_name, f"QuiZee receipt · ₹{amount_paise / 100:.0f} · {payment_id}", "\n".join(lines), simple_email_html("Payment receipt", lines))


async def maybe_send_reminder(db: AsyncSession, user: User) -> None:
    """Once per access period: an email when 2 days or less are left."""
    if not settings.payments_enabled or user.role in (UserRole.admin, "admin") or not user.access_until:
        return
    left = user.access_until - _now()
    if left <= timedelta(0) or left > timedelta(days=REMIND_DAYS) or user.reminder_sent_for == user.access_until:
        return
    user.reminder_sent_for = user.access_until
    await db.flush()
    from services.email_service import send_email, simple_email_html
    lines = [
        f"Hi {user.name}, your QuiZee access ends on {_fmt_day(user.access_until)}.",
        f"To keep writing tests, open QuiZee and tap Subscribe: ₹{settings.pass_price_paise / 100:.0f} for {settings.pass_days} days.",
        "Your results and progress stay saved either way.",
    ]
    try:
        await send_email(user.email, user.name, "Your QuiZee access ends in 2 days", "\n".join(lines), simple_email_html("Access ending soon", lines))
    except Exception as e:
        print(f"[billing] reminder email failed: {e}")
