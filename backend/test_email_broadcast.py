"""
Email students from the notice board (routers/broadcast.py, services/broadcast_service.py):
audiences by plan tag, chosen people, notice as email, daily limit, unsubscribe link, admin only.
Runs on SQLite in memory with a fake sender: python test_email_broadcast.py
"""
import asyncio, os, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("SECRET_KEY", "x-local-only-0123456789abcdef0123")
import httpx
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from models.all_models import Base, User, Notice, EmailBroadcast


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    now = datetime.utcnow()
    async with sf() as db:
        admin = User(name="Admin", email="a@t.in", hashed_password="x", role="admin")
        free = User(name="Riya Sharma", email="riya@t.in", hashed_password="x", role="student", trial_until=now + timedelta(days=3))
        new = User(name="Neel", email="neel@t.in", hashed_password="x", role="student")
        main_ = User(name="Kabir", email="kabir@t.in", hashed_password="x", role="student", access_until=now + timedelta(days=20))
        adv = User(name="Diya", email="diya@t.in", hashed_password="x", role="student", advanced_until=now + timedelta(days=5))
        old = User(name="Om", email="om@t.in", hashed_password="x", role="student", trial_until=now - timedelta(days=1))
        off = User(name="Gone", email="gone@t.in", hashed_password="x", role="student", is_active=False)
        db.add_all([admin, free, new, main_, adv, old, off]); await db.commit()
        notice = Notice(title="New test: JEE Main Mock 5", content="Mock 5 is live.\n\nAll the best!", creator_id=admin.id,
                        attachment_url="https://x.test/m5.pdf", attachment_name="Mock 5 timetable.pdf")
        db.add(notice); await db.commit()

    from services import broadcast_service as bs
    import services.email_service as es
    bs.SESSION_FACTORY = sf
    outbox = []

    async def fake_send(to_email, name, subject, text, html, tag="app", headers=None):
        outbox.append({"to": to_email, "name": name, "subject": subject, "text": text, "html": html, "tag": tag, "headers": headers})
        return to_email != "fail@t.in"
    es.send_email = fake_send

    # FRONTEND_URL may list several origins for CORS; email links use one clean address (own domain first)
    from database.config import settings
    old_front = settings.frontend_url
    settings.frontend_url = "http://localhost:5173, https://quizee-family.vercel.app,https://quizee-family.cv/"
    assert bs.app_url() == "https://quizee-family.cv"
    settings.frontend_url = "https://quizee-family.vercel.app,http://localhost:5173"
    assert bs.app_url() == "https://quizee-family.vercel.app"
    # "*" (allow any site, CORS only) is never used as a link: it opened "%2A" in Gmail
    settings.frontend_url = "*"
    assert bs.app_url() == "http://localhost:5173"
    assert bs.app_url("https://quizee-family.cv") == "https://quizee-family.cv", "admin's own address used"
    assert bs.app_url("null") == "http://localhost:5173"
    settings.frontend_url = "*, https://quizee-family.cv"
    assert bs.app_url() == "https://quizee-family.cv"
    t, h = bs.render("Riya", "s", "m", "u1")
    assert "*" not in t and 'href="https://quizee-family.cv"' in h
    os.environ["PUBLIC_APP_URL"] = "https://www.quizee-family.cv/"
    assert bs.app_url("https://other.vercel.app") == "https://www.quizee-family.cv"
    del os.environ["PUBLIC_APP_URL"]
    settings.frontend_url = "*"
    from services.billing_receipt import _site
    assert _site() == "https://quizee-family.cv", "receipt never shows * or localhost"
    settings.frontend_url = "https://quizee-family.vercel.app,https://quizee-family.cv"

    import main as app_main
    from database.config import get_db
    from utils.dependencies import get_current_user

    async def _db():
        async with sf() as s:
            yield s
            await s.commit()
    current = {"u": admin}
    app_main.app.dependency_overrides[get_db] = _db
    app_main.app.dependency_overrides[get_current_user] = lambda: current["u"]

    async def wait_done(c, bid):
        for _ in range(100):
            r = (await c.get(f"/admin/email/{bid}")).json()
            if r["status"] != "sending":
                return r
            await asyncio.sleep(0.02)
        raise AssertionError("still sending")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_main.app), base_url="http://t") as c:
        s = (await c.get("/admin/email/summary")).json()
        assert s["audiences"] == {"all": 5, "free": 2, "main": 1, "advanced": 1, "expired": 1}, s
        assert s["sent_today"] == 0 and s["daily_limit"] == 280 and s["opted_out"] == 0

        # people search
        p = (await c.get("/admin/email/people?q=diy")).json()
        assert [x["email"] for x in p] == ["diya@t.in"] and p[0]["tag"] == "advanced"

        # validation
        assert (await c.post("/admin/email/send", json={"subject": "Hi", "message": "hello there"})).status_code == 400
        assert (await c.post("/admin/email/send", json={"subject": "Hello", "message": ""})).status_code == 400
        assert (await c.post("/admin/email/send", json={"subject": "Hello", "message": "x y z", "audience": "nope"})).status_code == 400
        assert (await c.post("/admin/email/send", json={"subject": "Hello", "message": "x y z", "audience": "selected"})).status_code == 400

        # preview = what a student sees
        r = (await c.post("/admin/email/preview", json={"subject": "Mock 5 is live", "message": "Line one\nline two\n\nPara <b>2</b>", "audience": "main"})).json()
        assert r["recipients"] == 1 and r["sample_name"] == "Kabir" and "Hi Kabir," in r["html"]
        assert "&lt;b&gt;2&lt;/b&gt;" in r["html"] and "Line one<br>line two" in r["html"] and "unsubscribe=" in r["html"]

        # notice to every student
        r = await c.post("/admin/email/send", json={"notice_id": notice.id, "audience": "all"})
        assert r.status_code == 200, r.text
        b = await wait_done(c, r.json()["id"])
        assert b["subject"] == "New test: JEE Main Mock 5" and b["recipients"] == 5 and b["sent"] == 5 and b["status"] == "done", b
        assert sorted(m["to"] for m in outbox) == ["diya@t.in", "kabir@t.in", "neel@t.in", "om@t.in", "riya@t.in"]
        riya = next(m for m in outbox if m["to"] == "riya@t.in")
        assert riya["tag"] == "broadcast" and "Hi Riya," in riya["text"] and "Mock 5 timetable.pdf" in riya["text"]
        assert 'href="https://quizee-family.cv"' in riya["html"] and "," not in riya["html"].split("unsubscribe=")[0].rsplit('href="', 1)[1]
        assert riya["headers"]["List-Unsubscribe"].startswith("<https://quizee-family.cv/?unsubscribe=")
        assert "gone@t.in" not in [m["to"] for m in outbox]       # inactive account left out

        # FRONTEND_URL = "*" on the server: links use the address the admin sent from (browser Origin)
        outbox.clear()
        settings.frontend_url = "*"
        r = await c.post("/admin/email/send", json={"subject": "Link check", "message": "hello there",
                                                    "audience": "selected", "user_ids": [free.id]},
                         headers={"Origin": "https://quizee-family.cv"})
        assert r.status_code == 200, r.text
        await wait_done(c, r.json()["id"])
        assert 'href="https://quizee-family.cv"' in outbox[0]["html"] and "%2A" not in outbox[0]["html"], outbox[0]["html"][:300]
        assert outbox[0]["headers"]["List-Unsubscribe"].startswith("<https://quizee-family.cv/?unsubscribe=")
        settings.frontend_url = "https://quizee-family.vercel.app,https://quizee-family.cv"

        # plan tag audience
        outbox.clear()
        b = await wait_done(c, (await c.post("/admin/email/send", json={"subject": "Free trial ends soon", "message": "Subscribe!", "audience": "free"})).json()["id"])
        assert sorted(m["to"] for m in outbox) == ["neel@t.in", "riya@t.in"] and b["sent"] == 2

        # unsubscribe link from the email (no login), then chosen people skip that student
        token = riya["text"].split("unsubscribe=")[1].split()[0]
        assert (await c.post("/email/unsubscribe", json={"token": "x" * 20})).status_code == 400
        r = (await c.post("/email/unsubscribe", json={"token": token})).json()
        assert r["ok"] and r["email"] == "r***a@t.in" and r["subscribed"] is False
        outbox.clear()
        b = await wait_done(c, (await c.post("/admin/email/send", json={"subject": "Your result", "message": "Well done",
                                                                     "audience": "selected", "user_ids": [free.id, adv.id, admin.id]})).json()["id"])
        assert sorted(m["to"] for m in outbox) == ["a@t.in", "diya@t.in"] and b["opted_out"] == 1 and b["recipients"] == 3
        assert (await c.get("/admin/email/summary")).json()["opted_out"] == 1
        await c.post("/email/unsubscribe", json={"token": token, "subscribe": True})
        assert (await c.get("/admin/email/summary")).json()["opted_out"] == 0

        # daily limit: only what is left today goes out, the rest is "skipped"
        os.environ["EMAIL_DAILY_LIMIT"] = str((await c.get("/admin/email/summary")).json()["sent_today"] + 2)
        outbox.clear()
        b = await wait_done(c, (await c.post("/admin/email/send", json={"subject": "Limit test", "message": "hello", "audience": "all"})).json()["id"])
        assert len(outbox) == 2 and b["sent"] == 2 and b["skipped"] == 3, b
        r = (await c.post("/admin/email/send", json={"subject": "Limit test 2", "message": "hello", "audience": "all"})).json()
        assert r["status"] == "done" and r["sent"] == 0 and r["skipped"] == 5 and "limit" in r["error"], r
        os.environ.pop("EMAIL_DAILY_LIMIT")

        # sending fails → shown as failed with a hint
        async with sf() as db:
            db.add(User(name="Fail", email="fail@t.in", hashed_password="x", role="student")); await db.commit()
            fail_id = (await db.execute(__import__("sqlalchemy").select(User.id).where(User.email == "fail@t.in"))).scalar()
        b = await wait_done(c, (await c.post("/admin/email/send", json={"subject": "Fail test", "message": "hello", "audience": "selected", "user_ids": [fail_id]})).json()["id"])
        assert b["status"] == "failed" and b["failed"] == 1 and "BREVO" in b["error"], b

        h = (await c.get("/admin/email/history")).json()
        assert len(h) == 7 and h[0]["subject"] == "Fail test" and h[-1]["audience_label"] == "All students"

        # students cannot use any of it
        current["u"] = free
        for path in ("/admin/email/summary", "/admin/email/history", "/admin/email/people"):
            assert (await c.get(path)).status_code == 403, path
        assert (await c.post("/admin/email/send", json={"subject": "Hack", "message": "x y z"})).status_code == 403

    async with sf() as db:
        assert (await db.get(EmailBroadcast, h[0]["id"])) is not None
    settings.frontend_url = old_front
    await engine.dispose()
    print("test_email_broadcast PASSED")

asyncio.run(main())
