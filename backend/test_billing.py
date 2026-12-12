"""Phase 5: trial (free tests only), Razorpay order / verify / webhook, lock after expiry, grants, reminders,
tags (Free / JEE Main / JEE Main + Advanced) and the admin's "Change plan". SQLite, Razorpay mocked."""
import asyncio, hashlib, hmac, json, os, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from sqlalchemy import select
from fastapi import BackgroundTasks, HTTPException
import httpx
from database.config import settings
from models.all_models import Base, User, Quiz, QuizSession, Attempt, Payment
from services import billing_service as bs
from routers import billing as br
from routers.quiz import start_quiz_attempt, published_quizzes

KEY_SECRET, HOOK_SECRET = "test_secret", "hook_secret"


class FakeResp:
    def __init__(self, data): self._d = data
    def raise_for_status(self): pass
    def json(self): return self._d


async def fake_post(self, url, json=None, **kw):
    fake_post.n += 1
    return FakeResp({"id": f"order_TEST{fake_post.n}", "amount": json["amount"]})
fake_post.n = 0


class FakeRequest:
    def __init__(self, body, sig): self._b, self.headers = body, {"X-Razorpay-Signature": sig}
    async def body(self): return self._b


def sign(order_id, payment_id):
    return hmac.new(KEY_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    sent = []
    async def fake_send(to, name, subject, text, html):
        sent.append(subject); return True
    import services.email_service as es
    es.send_email = fake_send
    httpx.AsyncClient.post = fake_post

    async with sf() as db:
        admin = User(name="A", email="a@t", hashed_password="x", role="admin")
        st = User(name="Ravi", email="r@t", hashed_password="x", role="student")
        db.add_all([admin, st]); await db.commit()
        quiz = Quiz(title="Mock", creator_id=admin.id, status="published")
        quiz2 = Quiz(title="Mock 2", creator_id=admin.id, status="published")
        adv = Quiz(title="Advanced 1", creator_id=admin.id, status="published", category="jee_advanced")
        free1 = Quiz(title="JEE Main Test 1", creator_id=admin.id, status="published", is_free=True)
        free2 = Quiz(title="JEE Main Test 2", creator_id=admin.id, status="published", is_free=True)
        late = User(name="Late", email="late@t", hashed_password="x", role="student")
        db.add_all([quiz, quiz2, adv, free1, free2, late]); await db.commit()
        q1_id, q2_id, adv_id, f1_id, f2_id, admin_id = quiz.id, quiz2.id, adv.id, free1.id, free2.id, admin.id

        # 1. Payments off: nothing changes, nobody is locked
        settings.payments_enabled_flag = False
        assert await bs.has_access(db, st)
        assert (await bs.status_for(db, st))["status"] == "free"
        assert st.access_until is None

        # 2. On: a 7-day trial starts at the first check
        settings.payments_enabled_flag, settings.razorpay_key_id, settings.razorpay_key_secret = True, "rzp_test_x", KEY_SECRET
        settings.razorpay_webhook_secret = HOOK_SECRET
        s = await bs.status_for(db, st)
        assert s["status"] == "trial" and s["days_left"] == 7 and s["free_tests"] == ["JEE Main Test 1", "JEE Main Test 2"], s
        # the trial is the Free tag: it does not touch the plan dates (it used to show as "Main + Advanced")
        assert s["plan"] is None and st.access_until is None and st.advanced_until is None and st.trial_until is not None
        # trial: only the free tests (same two for every free account), everything else locked
        assert await bs.has_access(db, st, "jee_main", is_free=True)
        assert not await bs.has_access(db, st, "jee_main") and not await bs.has_access(db, st, "jee_advanced")
        cards = {c["title"]: c["locked"] for c in await published_quizzes(db, st)}
        assert cards == {"Mock": True, "Mock 2": True, "Advanced 1": True, "JEE Main Test 1": False, "JEE Main Test 2": False}, cards
        r = await start_quiz_attempt(f1_id, db, st); assert not r.resumed           # free test opens
        await db.commit()
        try:
            await start_quiz_attempt(q2_id, db, st); raise SystemExit("paid test opened on the trial")
        except HTTPException as e:
            assert e.status_code == 402 and "free tests" in e.detail, e.detail
        await db.rollback()
        st = (await db.execute(select(User).where(User.email == "r@t"))).scalar_one()
        # a student who first logs in later (new tests published since) still gets only Test 1 and Test 2
        late = (await db.execute(select(User).where(User.email == "late@t"))).scalar_one()
        db.add(Quiz(title="Mock 3", creator_id=admin_id, status="published")); await db.commit()
        cards = {c["title"]: c["locked"] for c in await published_quizzes(db, late)}
        assert sorted(t for t, lk in cards.items() if not lk) == ["JEE Main Test 1", "JEE Main Test 2"] and cards["Mock 3"], cards
        # paying during the trial: the trial ends, the plan gets exactly 30 days from today
        o0 = await br.order(br.OrderIn(plan="main"), db, late); await db.commit()
        s = await br.verify(br.VerifyIn(razorpay_order_id=o0["order_id"], razorpay_payment_id="pay_0",
                                        razorpay_signature=sign(o0["order_id"], "pay_0")), BackgroundTasks(), db, late)
        assert s["status"] == "active" and s["days_left"] == 30 and s["advanced_days_left"] == 0, s
        assert await bs.has_access(db, late, "jee_main") and not await bs.has_access(db, late, "jee_advanced")
        assert await bs.has_access(db, late, "jee_main", is_free=True)
        await db.delete(late); await db.execute(Payment.__table__.delete().where(Payment.user_id == late.id)); await db.commit()

        # 3. Expired: a NEW test is refused (402), a started one still opens
        sess = QuizSession(quiz_id=q1_id, status="active"); db.add(sess); await db.flush()
        db.add(Attempt(session_id=sess.id, student_id=st.id, status="in_progress")); await db.commit()
        st.trial_until = datetime.utcnow() - timedelta(hours=1); await db.commit()
        assert not await bs.has_access(db, st)
        assert not await bs.has_access(db, st, "jee_main", is_free=True)   # after 7 days the free tests lock too
        assert (await bs.status_for(db, st))["status"] == "expired"
        resp = await start_quiz_attempt(q1_id, db, st)          # resume: allowed
        assert resp.resumed
        try:
            await start_quiz_attempt(f2_id, db, st); raise SystemExit("free test opened after the trial")
        except HTTPException as e:
            assert e.status_code == 402 and "trial has ended" in e.detail, e.detail
        await db.rollback()
        st = (await db.execute(select(User).where(User.email == "r@t"))).scalar_one()
        try:
            await start_quiz_attempt(q2_id, db, st); raise SystemExit("new test should be refused")
        except HTTPException as e:
            assert e.status_code == 402, e
        await db.rollback()
        admin = (await db.execute(select(User).where(User.email == "a@t"))).scalar_one()
        assert (await start_quiz_attempt(q2_id, db, admin)) is not None   # admins never locked
        await db.rollback()
        admin = (await db.execute(select(User).where(User.email == "a@t"))).scalar_one()
        st = (await db.execute(select(User).where(User.email == "r@t"))).scalar_one()

        # 4. Order: amount decided by the server from the plan (JEE Main ₹99)
        o = await br.order(br.OrderIn(plan="main"), db, st)
        assert o["amount"] == 9900 and o["order_id"].startswith("order_TEST") and o["plan"] == "main"
        try:
            await br.order(br.OrderIn(plan="gold"), db, st); raise SystemExit("unknown plan accepted")
        except HTTPException as e:
            assert e.status_code == 400
        await db.commit()

        # 5. Verify: bad signature refused; good one adds 30 days once
        try:
            await br.verify(br.VerifyIn(razorpay_order_id=o["order_id"], razorpay_payment_id="pay_1", razorpay_signature="bad"), BackgroundTasks(), db, st)
            raise SystemExit("bad signature accepted")
        except HTTPException as e:
            assert e.status_code == 400
        bg = BackgroundTasks()
        good = br.VerifyIn(razorpay_order_id=o["order_id"], razorpay_payment_id="pay_1", razorpay_signature=sign(o["order_id"], "pay_1"))
        s = await br.verify(good, bg, db, st)
        assert s["status"] == "active" and s["days_left"] == 30 and s["plan"] == "main" and s["advanced_days_left"] == 0, s
        # JEE Main plan: Main / part / formula tests open, a JEE Advanced test asks for the bigger plan
        assert await bs.has_access(db, st, "part_syllabus") and await bs.has_access(db, st, "formula")
        try:
            await start_quiz_attempt(adv_id, db, st); raise SystemExit("advanced test opened on the Main plan")
        except HTTPException as e:
            assert e.status_code == 402 and "Advanced" in e.detail, e.detail
        await db.rollback()
        st = (await db.execute(select(User).where(User.email == "r@t"))).scalar_one()
        assert len(bg.tasks) == 1   # receipt email
        until1 = st.access_until
        # same payment again (retry) + webhook for it: no extra days
        await br.verify(good, BackgroundTasks(), db, st)
        body = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1", "order_id": o["order_id"]}}}}).encode()
        hsig = hmac.new(HOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
        await br.webhook(FakeRequest(body, hsig), BackgroundTasks(), db)
        await db.refresh(st)
        assert st.access_until == until1

        # 6. Webhook alone (app closed before returning) adds the Main + Advanced pass (₹199); bad signature refused
        o2 = await br.order(br.OrderIn(plan="advanced"), db, st); await db.commit()
        assert o2["amount"] == 19900
        body2 = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_2", "order_id": o2["order_id"]}}}}).encode()
        try:
            await br.webhook(FakeRequest(body2, "nope"), BackgroundTasks(), db); raise SystemExit("bad webhook accepted")
        except HTTPException as e:
            assert e.status_code == 400
        await br.webhook(FakeRequest(body2, hmac.new(HOOK_SECRET.encode(), body2, hashlib.sha256).hexdigest()), BackgroundTasks(), db)
        await db.refresh(st)
        assert st.access_until == until1                                  # Main end date untouched
        assert abs((st.advanced_until - datetime.utcnow()).total_seconds() - 30 * 86400) < 10
        assert await bs.has_access(db, st, "jee_advanced")
        assert (await bs.status_for(db, st))["plan"] == "advanced"

        # 7. Admin gives 5 free days on top
        before = st.advanced_until
        await br.grant(br.GrantIn(user_id=st.id, days=5, note="topper"), db, admin); await db.commit()
        await db.refresh(st)
        assert abs((st.advanced_until - before).total_seconds() - 5 * 86400) < 5

        # 8. "2 days left" email once per access period
        st.access_until = st.advanced_until = datetime.utcnow() + timedelta(days=1, hours=2); await db.commit()
        await bs.maybe_send_reminder(db, st); await bs.maybe_send_reminder(db, st)
        assert sum("ends in 2 days" in x for x in sent) == 1, sent

        # 9. Admin list
        lst = await br.subscribers(1, 50, "", "", db, admin)
        row = lst["students"][0]
        assert lst["total"] == 1 and row["status"] == "paid" and row["plan"] == "advanced" and lst["month"]["amount_paise"] == 9900 + 19900, lst
        assert row["payments"] == 2 and row["paid_total_paise"] == 9900 + 19900, row   # admin days are not counted as payments
        assert lst["counts"]["paid"] == 1 and lst["counts"]["given"] == 0, lst["counts"]
        assert (await br.subscribers(1, 50, "ravi", "active", db, admin))["total"] == 1
        assert (await br.subscribers(1, 50, "", "expired", db, admin))["total"] == 0

        # 10. Student's own payments (Subscription page): 2 paid passes + 1 grant, newest first, nobody else's
        mine = await br.my_payments(db, st)
        assert [p["status"] for p in mine].count("paid") == 2 and [p["status"] for p in mine].count("granted") == 1, mine
        assert {p["plan_name"] for p in mine} >= {"JEE Main", "JEE Main + Advanced"}
        await db.refresh(admin)
        assert await br.my_payments(db, admin) == []

        # 11. PDF bill: own paid pass only (free days have no bill); another student can't open it
        paid = next(p for p in mine if p["status"] == "paid")
        assert paid["has_bill"] and not next(p for p in mine if p["status"] == "granted")["has_bill"]
        r = await br.payment_receipt(paid["id"], db, st)
        assert r.media_type == "application/pdf" and r.body[:5] == b"%PDF-" and "QuiZee-bill-QZ-" in r.headers["content-disposition"]
        import pymupdf
        txt = pymupdf.open(stream=r.body, filetype="pdf")[0].get_text()
        for want in ("PAYMENT RECEIPT", "Ravi", "r@t", paid["payment_id"], "Rs. ", "not registered under GST"):
            assert want in txt, (want, txt)
        assert (await br.payment_receipt(paid["id"], db, admin)).body[:5] == b"%PDF-"     # admin may open any
        other = User(name="Other", email="o@t", hashed_password="x", role="student"); db.add(other); await db.commit()
        for pid, who, code in ((paid["id"], other, 404), (next(p for p in mine if p["status"] == "granted")["id"], st, 400)):
            try:
                await br.payment_receipt(pid, db, who); raise SystemExit("bill should be refused")
            except HTTPException as e:
                assert e.status_code == code, e
        import tempfile   # sample bill to look at by hand; works on any machine
        open(os.path.join(tempfile.gettempdir(), "sample_bill.pdf"), "wb").write(r.body)

        # 12. Tags + "Change plan" (admin): a new student is Free; the admin can put anyone on any tag
        new = User(name="Neha", email="n@t", hashed_password="x", role="student"); db.add(new); await db.commit()
        await bs.status_for(db, new); await db.commit()                         # first visit: Free trial starts
        sub = lambda st_=None: br.subscribers(1, 50, "neha", st_ or "", db, admin)
        r0 = (await sub())["students"][0]
        assert r0["status"] == "trial" and r0["plan"] == "free" and r0["until"] == new.trial_until, r0
        assert (await sub("trial"))["total"] == 1 and (await sub("advanced"))["total"] == 0
        # → JEE Main for 10 days: Main tests open, Advanced locked, free tests still open; shown as "given", not paid
        await br.set_plan(br.SetPlanIn(user_id=new.id, plan="main", days=10), db, admin); await db.commit()
        await db.refresh(new)
        acc = await bs.access_for(db, new)
        assert acc.can_start("jee_main") and acc.can_start("part_syllabus") and acc.can_start("jee_main", True)
        assert not acc.can_start("jee_advanced") and acc.lock_reason("jee_advanced") == "advanced"
        r1 = (await sub())["students"][0]
        assert r1["status"] == "given" and r1["plan"] == "main" and r1["payments"] == 0 and r1["paid_total_paise"] == 0, r1
        assert (await sub("given"))["total"] == 1 and (await sub("main"))["total"] == 1 and (await sub("paid"))["total"] == 0
        s = await bs.status_for(db, new)
        assert s["status"] == "active" and s["plan"] == "main" and s["days_left"] == 10, s
        # same tag again: days are added after the current end
        end1 = new.access_until
        await br.set_plan(br.SetPlanIn(user_id=new.id, plan="main", days=5), db, admin); await db.commit(); await db.refresh(new)
        assert abs((new.access_until - end1).total_seconds() - 5 * 86400) < 5
        # → JEE Main + Advanced for 7 days: Main ends now, Advanced runs 7 days from today
        await br.set_plan(br.SetPlanIn(user_id=new.id, plan="advanced", days=7), db, admin); await db.commit(); await db.refresh(new)
        assert new.access_until <= datetime.utcnow() and abs((new.advanced_until - datetime.utcnow()).total_seconds() - 7 * 86400) < 10
        assert (await bs.access_for(db, new)).can_start("jee_advanced") and (await sub())["students"][0]["plan"] == "advanced"
        # → Free for 3 days: every plan ends, only the free tests open
        await br.set_plan(br.SetPlanIn(user_id=new.id, plan="free", days=3), db, admin); await db.commit(); await db.refresh(new)
        acc = await bs.access_for(db, new)
        assert not acc.can_start("jee_main") and not acc.can_start("jee_advanced") and acc.can_start("jee_main", True)
        assert acc.lock_reason("jee_main") == "trial" and bs.current_plan(new) is None
        r3 = (await sub())["students"][0]
        assert r3["status"] == "trial" and r3["plan"] == "free" and abs((r3["until"] - datetime.utcnow()).total_seconds() - 3 * 86400) < 10, r3
        s = await bs.status_for(db, new)
        assert s["status"] == "trial" and s["days_left"] == 3 and s["plan"] is None, s
        # Free ends → expired (had a plan before: "expired", not "trial_over")
        new.trial_until = datetime.utcnow() - timedelta(minutes=1); await db.commit()
        acc = await bs.access_for(db, new)
        assert not acc.can_start("jee_main", True) and acc.lock_reason("jee_main") == "expired"
        assert (await sub())["students"][0]["status"] == "expired" and (await sub("expired"))["total"] == 1
        # the student's own list shows the admin's changes with readable names
        names = [p["plan_name"] for p in await br.my_payments(db, new)]
        assert names == ["Free", "JEE Main + Advanced", "JEE Main", "JEE Main"], names
        for bad, code in ((br.SetPlanIn(user_id=new.id, plan="gold", days=3), 400), (br.SetPlanIn(user_id=admin.id, plan="main", days=3), 404)):
            try:
                await br.set_plan(bad, db, admin); raise SystemExit("bad set-plan accepted")
            except HTTPException as e:
                assert e.status_code == code, e
    await engine.dispose()
    print("test_billing PASSED")

asyncio.run(main())
