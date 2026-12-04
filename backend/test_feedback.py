"""
Requests & feedback: students send, see their own with status and reply; the admin lists, filters,
replies, sets status and deletes; students can't see others' messages or use admin routes.
Runs on SQLite in memory: python test_feedback.py
"""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import httpx
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from models.all_models import Base, User, Quiz


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        admin = User(name="Admin", email="a@t", hashed_password="x", role="admin")
        ravi = User(name="Ravi", email="ravi@t", hashed_password="x", role="student")
        sita = User(name="Sita", email="sita@t", hashed_password="x", role="student")
        db.add_all([admin, ravi, sita]); await db.commit()
        qz = Quiz(title="JEE Main Mock 1", creator_id=admin.id, status="published"); db.add(qz); await db.commit()

    import main as app_main
    from database.config import get_db
    from utils.dependencies import get_current_user

    async def _db():
        async with sf() as s:
            yield s
            await s.commit()
    current = {"u": ravi}
    app_main.app.dependency_overrides[get_db] = _db
    app_main.app.dependency_overrides[get_current_user] = lambda: current["u"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_main.app), base_url="http://t") as c:
        # student sends
        r = await c.post("/feedback", json={"kind": "test_request", "message": "Please add a full test on Rotation"})
        assert r.status_code == 200 and r.json()["status"] == "new", r.text
        r = await c.post("/feedback", json={"kind": "test_feedback", "message": "Q12 answer key looks wrong", "quiz_id": qz.id, "rating": 4})
        assert r.status_code == 200 and r.json()["quiz_title"] == "JEE Main Mock 1" and r.json()["rating"] == 4, r.text
        fb_id = r.json()["id"]
        assert (await c.post("/feedback", json={"kind": "nope", "message": "hello"})).status_code == 400
        assert (await c.post("/feedback", json={"kind": "bug", "message": "  "})).status_code == 422
        assert (await c.post("/feedback", json={"kind": "bug", "message": "hello", "rating": 9})).status_code == 422
        assert (await c.post("/feedback", json={"kind": "test_feedback", "message": "hello", "quiz_id": "missing"})).status_code == 400
        # student routes for admin are refused
        assert (await c.get("/feedback")).status_code == 403
        assert (await c.patch(f"/feedback/{fb_id}", json={"status": "done"})).status_code == 403
        assert (await c.delete(f"/feedback/{fb_id}")).status_code == 403
        mine = (await c.get("/feedback/mine")).json()["items"]
        assert len(mine) == 2 and mine[0]["kind_label"]

        current["u"] = sita
        await c.post("/feedback", json={"kind": "app_feedback", "message": "Dark mode please", "rating": 5})
        assert len((await c.get("/feedback/mine")).json()["items"]) == 1        # only her own

        # admin
        current["u"] = admin
        d = (await c.get("/feedback")).json()
        assert d["total"] == 3 and d["counts"]["new"] == 3 and d["items"][0]["user_name"] == "Sita", d
        assert (await c.get("/feedback?kind=test_feedback")).json()["total"] == 1
        r = await c.patch(f"/feedback/{fb_id}", json={"reply": "Thanks, fixed the key."})
        assert r.status_code == 200 and r.json()["status"] == "seen" and r.json()["reply"] == "Thanks, fixed the key.", r.text
        r = await c.patch(f"/feedback/{fb_id}", json={"status": "done"}); assert r.json()["status"] == "done"
        assert (await c.patch(f"/feedback/{fb_id}", json={"status": "weird"})).status_code == 400
        d = (await c.get("/feedback?status=new")).json()
        assert d["total"] == 2 and d["counts"] == {"new": 2, "seen": 0, "planned": 0, "done": 1}, d

        # student sees the reply and status
        current["u"] = ravi
        item = next(i for i in (await c.get("/feedback/mine")).json()["items"] if i["id"] == fb_id)
        assert item["status"] == "done" and item["reply"] == "Thanks, fixed the key." and item["replied_at"]

        # daily limit
        for _ in range(18):
            await c.post("/feedback", json={"kind": "other", "message": "spam spam"})
        assert (await c.post("/feedback", json={"kind": "other", "message": "one more"})).status_code == 429

        # admin deletes
        current["u"] = admin
        assert (await c.delete(f"/feedback/{fb_id}")).status_code == 200
        assert (await c.delete(f"/feedback/{fb_id}")).status_code == 404
    await engine.dispose()
    print("test_feedback PASSED")


asyncio.run(main())
