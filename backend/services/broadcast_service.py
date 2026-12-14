"""
Admin emails to students (notice board → "Email students").

The admin picks who gets it (every student, a plan tag, or chosen people), writes a subject and a
message (or sends a notice), and the emails go out one by one in the background through
email_service.send_email (Brevo first). Each run is an EmailBroadcast row with live counts.

  * Daily limit: EMAIL_DAILY_LIMIT (default 280: Brevo's free plan allows 300 a day, a few are kept
    for password-reset codes). Addresses over the limit are counted as "skipped", not sent.
  * Unsubscribe: every email has a personal link (signed token, no login) that sets
    users.email_opt_out; such students are left out of later emails and counted as "opted out".
  * Addresses are never logged in full (email_service masks them).
"""
from __future__ import annotations

import asyncio
import html as _html
import os
import re
from datetime import datetime, timedelta
from typing import Optional

import jwt
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.config import settings
from models.all_models import EmailBroadcast, Notice, User

AUDIENCES = ("all", "free", "main", "advanced", "expired", "selected")
AUDIENCE_LABELS = {
    "all": "All students", "free": "Free trial", "main": "JEE Main plan", "advanced": "JEE Main + Advanced plan",
    "expired": "Plan or trial ended", "selected": "Chosen people",
}
CONCURRENCY = 4
SESSION_FACTORY = None   # tests point the background sender at their own database
MAX_SELECTED = 500


def daily_limit() -> int:
    try:
        return max(1, int(os.getenv("EMAIL_DAILY_LIMIT", "280")))
    except ValueError:
        return 280


def _now() -> datetime:
    return datetime.utcnow()


def _tag_of(user: User, now: datetime) -> str:
    """free / main / advanced / expired / none (never checked: no dates at all)."""
    if user.advanced_until and user.advanced_until > now:
        return "advanced"
    if user.access_until and user.access_until > now:
        return "main"
    if user.trial_until and user.trial_until > now:
        return "free"
    if user.trial_until or user.access_until or user.advanced_until:
        return "expired"
    return "none"


def _in_audience(user: User, audience: str, now: datetime) -> bool:
    if audience == "all":
        return True
    tag = _tag_of(user, now)
    if audience == "free":
        return tag in ("free", "none")      # a student not yet checked starts as Free
    return tag == audience


async def recipients(db: AsyncSession, audience: str, user_ids: Optional[list[str]] = None) -> list[User]:
    """Active users the email is meant for (opted-out ones included; the sender skips them)."""
    now = _now()
    if audience == "selected":
        ids = list(dict.fromkeys(user_ids or []))[:MAX_SELECTED]
        if not ids:
            return []
        rows = (await db.execute(select(User).where(User.id.in_(ids), User.is_active.is_(True)))).scalars().all()
        return sorted(rows, key=lambda u: ids.index(u.id))
    rows = (await db.execute(
        select(User).where(User.role == "student", User.is_active.is_(True)).order_by(User.created_at)
    )).scalars().all()
    return [u for u in rows if _in_audience(u, audience, now)]


async def counts(db: AsyncSession) -> dict:
    """How many students each audience has right now (for the picker)."""
    now = _now()
    rows = (await db.execute(select(User).where(User.role == "student", User.is_active.is_(True)))).scalars().all()
    out = {a: 0 for a in AUDIENCES if a != "selected"}
    opted = 0
    for u in rows:
        out["all"] += 1
        for a in ("free", "main", "advanced", "expired"):
            if _in_audience(u, a, now):
                out[a] += 1
        opted += 1 if u.email_opt_out else 0
    return {"audiences": out, "opted_out": opted, "sent_today": await sent_today(db), "daily_limit": daily_limit()}


async def sent_today(db: AsyncSession) -> int:
    start = _now().replace(hour=0, minute=0, second=0, microsecond=0)
    return int((await db.execute(
        select(func.coalesce(func.sum(EmailBroadcast.sent + EmailBroadcast.failed), 0)).where(EmailBroadcast.created_at >= start)
    )).scalar() or 0)


# ── unsubscribe link ─────────────────────────────────────────────────────────

def unsubscribe_token(user_id: str) -> str:
    return jwt.encode({"sub": user_id, "p": "unsub"}, settings.secret_key, algorithm=settings.algorithm)


def user_of_token(token: str) -> Optional[str]:
    try:
        data = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except jwt.PyJWTError:
        return None
    return data.get("sub") if data.get("p") == "unsub" else None


def _clean_url(u: Optional[str]) -> Optional[str]:
    """A usable site address (http(s)://host...), or None. Drops "*", "null" and other CORS-only entries."""
    u = (u or "").strip().rstrip("/")
    if not re.match(r"^https?://[A-Za-z0-9.-]+(:\d+)?(/.*)?$", u) or "*" in u:
        return None
    return u


def app_url(origin: Optional[str] = None) -> str:
    """The site students open, used for links in emails and receipts.
    1. PUBLIC_APP_URL if set; 2. a valid entry of FRONTEND_URL (comma-separated for CORS; may hold "*"):
    an own https domain first, then *.vercel.app, then plain http, localhost last;
    3. the address the admin used (browser Origin); 4. localhost."""
    fixed = _clean_url(os.getenv("PUBLIC_APP_URL"))
    if fixed:
        return fixed
    urls = [c for c in (_clean_url(u) for u in (settings.frontend_url or "").split(",")) if c]
    origin = _clean_url(origin)
    def rank(u: str) -> int:
        if "localhost" in u or "127.0.0.1" in u:
            return 3
        if not u.startswith("https://"):
            return 2
        return 1 if u.endswith(".vercel.app") else 0
    if origin:
        urls.append(origin)
    if not urls:
        return "http://localhost:5173"
    return sorted(urls, key=rank)[0]


def unsubscribe_url(user_id: str, base: Optional[str] = None) -> str:
    return f"{base or app_url()}/?unsubscribe={unsubscribe_token(user_id)}"


# ── the email ────────────────────────────────────────────────────────────────

def render(name: str, subject: str, message: str, user_id: str, link: Optional[str] = None,
           link_label: str = "Open QuiZee", base: Optional[str] = None) -> tuple[str, str]:
    """(text, html) for one student. The message is plain text; blank lines start a new paragraph."""
    base = base or app_url()
    link = link or base
    unsub = unsubscribe_url(user_id, base)
    first = (name or "").strip().split(" ")[0] or "there"
    paras = [p.strip() for p in message.replace("\r\n", "\n").split("\n\n") if p.strip()]
    text = f"Hi {first},\n\n" + "\n\n".join(paras) + f"\n\n{link_label}: {link}\n\n— QuiZee\n\nDon't want these emails? {unsub}\n"
    esc = _html.escape
    body = "".join(
        f'<p style="color:#334155;font-size:15px;line-height:1.6;margin:0 0 14px">{esc(p).replace(chr(10), "<br>")}</p>' for p in paras
    )
    html_ = (
        '<!DOCTYPE html><html><body style="font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;background:#f8fafc;margin:0;padding:24px 10px">'
        '<div style="max-width:560px;margin:0 auto;background:#fff;border-radius:16px;border:1px solid #e2e8f0;overflow:hidden">'
        '<div style="background:linear-gradient(135deg,#6366f1,#8b5cf6);padding:20px 24px">'
        f'<div style="color:#e0e7ff;font-size:13px;font-weight:700;letter-spacing:.04em">QUIZEE</div>'
        f'<h1 style="color:#fff;margin:6px 0 0;font-size:20px;line-height:1.3">{esc(subject)}</h1></div>'
        f'<div style="padding:24px 26px"><p style="color:#0f172a;font-size:15px;margin:0 0 14px">Hi {esc(first)},</p>{body}'
        f'<p style="margin:22px 0 6px"><a href="{esc(link)}" style="display:inline-block;background:#6366f1;color:#fff;'
        f'text-decoration:none;font-weight:700;font-size:14px;padding:11px 20px;border-radius:10px">{esc(link_label)}</a></p></div>'
        '<div style="padding:14px 26px;border-top:1px solid #f1f5f9;color:#94a3b8;font-size:12px;line-height:1.5">'
        f'You get this because you have a QuiZee account. <a href="{esc(unsub)}" style="color:#94a3b8">Unsubscribe</a></div>'
        '</div></body></html>'
    )
    return text, html_


def notice_message(notice: Notice) -> str:
    msg = notice.content.strip()
    if notice.attachment_url:
        msg += f"\n\nAttachment: {notice.attachment_name or 'file'} ({notice.attachment_url})"
    return msg


# ── sending ──────────────────────────────────────────────────────────────────

async def create(db: AsyncSession, admin: User, subject: str, message: str, audience: str,
                 user_ids: Optional[list[str]] = None, notice_id: Optional[str] = None) -> tuple[EmailBroadcast, list[str]]:
    """Make the broadcast row and work out who gets it. Returns (row, user ids to send to)."""
    people = await recipients(db, audience, user_ids)
    to = [u for u in people if not u.email_opt_out]
    room = max(0, daily_limit() - await sent_today(db))
    b = EmailBroadcast(admin_id=admin.id, notice_id=notice_id, subject=subject.strip()[:200], message=message.strip(),
                       audience=audience, recipients=len(people), opted_out=len(people) - len(to),
                       skipped=max(0, len(to) - room), status="sending" if to and room else "done")
    if b.status == "done":
        b.finished_at = _now()
        if to and not room:
            b.error = "Today's email limit is used up; try again tomorrow."
    db.add(b)
    await db.flush()
    return b, [u.id for u in to[:room]]


async def run(broadcast_id: str, user_ids: list[str], session_factory=None, origin: Optional[str] = None) -> None:
    """Background task: send to each user, saving counts as it goes.
    origin = the admin's site address (browser Origin), used for links when FRONTEND_URL has none."""
    base = app_url(origin)
    from services.email_service import send_email
    session_factory = session_factory or SESSION_FACTORY
    if session_factory is None:
        from database.config import AsyncSessionLocal as session_factory
    async with session_factory() as db:
        b = await db.get(EmailBroadcast, broadcast_id)
        if b is None:
            return
        notice_link = None
        users = {u.id: u for u in (await db.execute(select(User).where(User.id.in_(user_ids)))).scalars().all()} if user_ids else {}
        subject, message = b.subject, b.message
        await db.commit()

    sem = asyncio.Semaphore(CONCURRENCY)
    sent = failed = 0
    lock = asyncio.Lock()

    async def one(uid: str):
        nonlocal sent, failed
        u = users.get(uid)
        if u is None:
            async with lock:
                failed += 1
            return
        text, html_ = render(u.name, subject, message, u.id, notice_link, base=base)
        async with sem:
            try:
                ok = await send_email(u.email, u.name, subject, text, html_, tag="broadcast",
                                      headers={"List-Unsubscribe": f"<{unsubscribe_url(u.id, base)}>"})
            except Exception:
                ok = False
        async with lock:
            if ok:
                sent += 1
            else:
                failed += 1

    error = None
    try:
        batch = 20
        for i in range(0, len(user_ids), batch):
            await asyncio.gather(*(one(uid) for uid in user_ids[i:i + batch]))
            async with session_factory() as db:
                row = await db.get(EmailBroadcast, broadcast_id)
                if row:
                    row.sent, row.failed = sent, failed
                    await db.commit()
    except Exception as exc:          # keep the counts; say what stopped it
        error = f"Stopped: {type(exc).__name__}"
    async with session_factory() as db:
        row = await db.get(EmailBroadcast, broadcast_id)
        if row:
            row.sent, row.failed = sent, failed
            row.status = "failed" if (error or (failed and not sent)) else "done"
            if error:
                row.error = error
            elif failed and not sent:
                row.error = "No email could be sent. Check BREVO_API_KEY and BREVO_SENDER_EMAIL on Render."
            row.finished_at = _now()
            await db.commit()


def out(b: EmailBroadcast) -> dict:
    return {
        "id": b.id, "subject": b.subject, "message": b.message, "audience": b.audience,
        "audience_label": AUDIENCE_LABELS.get(b.audience, b.audience), "notice_id": b.notice_id,
        "recipients": b.recipients, "sent": b.sent, "failed": b.failed, "skipped": b.skipped, "opted_out": b.opted_out,
        "status": b.status, "error": b.error, "created_at": b.created_at, "finished_at": b.finished_at,
    }


async def history(db: AsyncSession, limit: int = 20) -> list[dict]:
    # a run left "sending" by a server restart is shown as stopped
    stale = _now() - timedelta(hours=2)
    rows = (await db.execute(select(EmailBroadcast).order_by(EmailBroadcast.created_at.desc()).limit(limit))).scalars().all()
    res = []
    for b in rows:
        d = out(b)
        if b.status == "sending" and b.created_at < stale:
            d["status"], d["error"] = "failed", d["error"] or "Stopped (server restarted)."
        res.append(d)
    return res
