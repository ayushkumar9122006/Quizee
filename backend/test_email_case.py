"""E-mail capitals: one account per address, whatever capitals are typed. Runs on SQLite in memory."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from fastapi import HTTPException
from models.all_models import Base, User
from schemas.user import UserCreate, UserLogin
from crud.user import get_user_by_email
from routers.auth import register, login


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        # 1. sign up with capitals (phones often capitalise the first letter) → saved in small letters
        u = await register(UserCreate(email="Riya.Sharma@Gmail.com", name="Riya", password="Kota#Phy42"), db)
        await db.commit()
        assert u.email == "riya.sharma@gmail.com", u.email

        # 2. log in with any capitals
        for typed in ("riya.sharma@gmail.com", "Riya.Sharma@Gmail.com", "  RIYA.SHARMA@GMAIL.COM "):
            tok = await login(UserLogin(email=typed.strip(), password="Kota#Phy42"), db)
            assert tok.access_token, typed

        # 3. a second sign-up with the same address (other capitals, other name) is refused
        for typed in ("riya.sharma@gmail.com", "RIYA.sharma@gmail.com"):
            try:
                await register(UserCreate(email=typed, name="Riya New Name", password="Mango#Tree7"), db)
                raise AssertionError("duplicate account was created for " + typed)
            except HTTPException as e:
                assert e.status_code == 400 and "already registered" in e.detail, e.detail
        await db.commit()

        # 4. an old account saved with capitals (before this fix) is still found and can log in
        from utils.security import hash_password
        db.add(User(email="Old.Student@Gmail.com", name="Old", hashed_password=hash_password("Old@12345"), role="student"))
        await db.commit()
        assert (await get_user_by_email(db, "old.student@gmail.com")).name == "Old"
        assert (await login(UserLogin(email="old.student@gmail.com", password="Old@12345"), db)).access_token
        try:
            await register(UserCreate(email="old.student@gmail.com", name="Copy", password="Blue#River9"), db)
            raise AssertionError("duplicate of an old capitalised account was created")
        except HTTPException as e:
            assert e.status_code == 400

        from sqlalchemy import select, func
        n = (await db.execute(select(func.count()).select_from(User))).scalar()
        assert n == 2, n
    await engine.dispose()
    print("test_email_case PASSED")

asyncio.run(main())
