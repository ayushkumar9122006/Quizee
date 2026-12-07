"""Login limit (utils/login_limit.py): 10 wrong passwords for one email in 10 minutes → 429 until
the window passes; a correct password clears the count; other emails are not affected."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import login_limit as ll

# Unit: window arithmetic with a fake clock
ll._fails.clear()
for i in range(ll.MAX_FAILS - 1):
    ll.record_failure("a@x.com", now=1000 + i)
assert ll.blocked_for("a@x.com", now=1010) == 0
ll.record_failure("a@x.com", now=1010)
w = ll.blocked_for("a@x.com", now=1011)
assert 0 < w <= ll.WINDOW, w
assert ll.blocked_for("b@x.com", now=1011) == 0
assert ll.blocked_for("a@x.com", now=1000 + ll.WINDOW + 1) == 0   # oldest try expired
ll.clear("a@x.com"); assert ll.blocked_for("a@x.com", now=1011) == 0


async def api_checks():
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from sqlalchemy.pool import StaticPool
    from fastapi import HTTPException
    from models.all_models import Base
    from schemas.user import UserCreate, UserLogin
    from routers.auth import register, login
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    ll._fails.clear()
    async with sf() as db:
        await register(UserCreate(email="neha@test.com", name="Neha Test", password="Kota#Phy42"), db)
        await db.commit()
        # a few wrong tries, then the right one clears the count
        for _ in range(3):
            try: await login(UserLogin(email="neha@test.com", password="wrong-pass-1"), db)
            except HTTPException as e: assert e.status_code == 401
        assert (await login(UserLogin(email="NEHA@test.com", password="Kota#Phy42"), db)).access_token
        assert ll.blocked_for("neha@test.com") == 0
        # 10 wrong tries → blocked, even with the right password
        for _ in range(ll.MAX_FAILS):
            try: await login(UserLogin(email="neha@test.com", password="wrong-pass-1"), db)
            except HTTPException as e: assert e.status_code == 401
        try:
            await login(UserLogin(email="neha@test.com", password="Kota#Phy42"), db)
            raise AssertionError("not blocked")
        except HTTPException as e:
            assert e.status_code == 429 and "Too many wrong passwords" in e.detail and e.headers["Retry-After"]
        # unknown emails are counted too (same reply as a real account)
        try: await login(UserLogin(email="nobody@test.com", password="x"), db)
        except HTTPException as e: assert e.status_code == 401
    await engine.dispose()

asyncio.run(api_checks())
print("test_login_limit PASSED")
