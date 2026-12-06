"""Password rules for sign-up and "Forgot password" (utils/password_policy.py).
The app's own copy of the list (frontend/src/data/common-passwords.json) must be the same file."""
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils.password_policy import password_problem

HERE = os.path.dirname(os.path.abspath(__file__))
a = json.load(open(os.path.join(HERE, "utils/common_passwords.json")))
b = json.load(open(os.path.join(HERE, "../frontend/src/data/common-passwords.json")))
assert a == b, "backend and frontend common-password lists differ"

E, N = "riyasharma08@gmail.com", "Riya Sharma"
bad = {
    "Ab1": "at least 8", "abcdefgh": "letter and one number", "12345678": "letter and one number",
    "password123": "too common", "Password@123": "too common", "Qwerty123": "too common", "jee2026": "at least 8",
    "Jee@2026!": "too common", "India@2026": "too common", "Quizee123": "too common", "aaaa1111": "too common",
    "riyasharma08": "close to your email", "Riya@2008": "close to your name", "Sharma123": "close to your name",
}
for pw, why in bad.items():
    msg = password_problem(pw, E, N)
    assert msg and msg.startswith("You cannot use this password") and why in msg, (pw, msg)
for pw in ("Kota#Phy42", "Neha@1234", "mY7!kq2#Lp", "chemistry4ever", "Rank1 in 2027"):
    assert password_problem(pw, E, N) is None, (pw, password_problem(pw, E, N))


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
    async with sf() as db:
        try:
            await register(UserCreate(email=E, name=N, password="password123"), db)
            raise AssertionError("common password accepted")
        except HTTPException as e:
            assert e.status_code == 400 and "too common" in e.detail
        await register(UserCreate(email=E, name=N, password="Kota#Phy42"), db)
        await db.commit()
        assert (await login(UserLogin(email=E, password="Kota#Phy42"), db)).access_token
    await engine.dispose()

asyncio.run(api_checks())
print("test_password_policy PASSED")
