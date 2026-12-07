from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from pydantic_settings import BaseSettings
from functools import lru_cache
import os
from dotenv import load_dotenv

load_dotenv()


from urllib.parse import urlparse, parse_qs, urlunparse, urlencode


def normalize_db_url(url: str) -> str:
    if not url:
        return url
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://") and not url.startswith("postgresql+asyncpg://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    try:
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        clean_qs = {}
        if "sslmode" in qs or "ssl" in qs:
            clean_qs["ssl"] = "require"
        clean_query = urlencode(clean_qs)
        return urlunparse((
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            clean_query,
            parsed.fragment
        ))
    except Exception:
        return url


class Settings(BaseSettings):
    database_url: str = normalize_db_url(os.getenv("DATABASE_URL", "postgresql+asyncpg://quizforge:quizforge123@localhost:5432/quizforge_db"))
    secret_key: str = os.getenv("SECRET_KEY", "change-this-secret-key-in-production")
    algorithm: str = os.getenv("ALGORITHM", "HS256")
    access_token_expire_minutes: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    refresh_token_expire_days: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))
    openrouter_api_key: str = os.getenv("OPENROUTER_API_KEY", "")
    openrouter_model: str = os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.1-8b-instruct:free")
    # Model used only for chapter tagging (a stronger model tags far better); falls back to OPENROUTER_MODEL
    openrouter_tag_model: str = os.getenv("OPENROUTER_TAG_MODEL", "")
    # Vision model that reads image-only questions before tagging (optional; free models are tried otherwise)
    openrouter_vision_model: str = os.getenv("OPENROUTER_VISION_MODEL", "")
    frontend_url: str = os.getenv("FRONTEND_URL", "http://localhost:5173")
    upload_dir: str = os.getenv("UPLOAD_DIR", "uploads")
    # "Sign in with Google": OAuth Web client ID(s), comma-separated. Not a secret.
    google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "")
    # Email configuration: Brevo HTTPS API (primary), Resend API, then SMTP.
    # Render's free plan blocks SMTP ports, so an HTTPS API is the reliable option there.
    brevo_api_key: str = os.getenv("BREVO_API_KEY", "")
    brevo_sender_email: str = os.getenv("BREVO_SENDER_EMAIL", "")
    brevo_sender_name: str = os.getenv("BREVO_SENDER_NAME", "QuiZee")
    resend_api_key: str = os.getenv("RESEND_API_KEY", "")
    email_from: str = os.getenv("EMAIL_FROM", os.getenv("SMTP_FROM_EMAIL", "onboarding@resend.dev"))
    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_username: str = os.getenv("SMTP_USERNAME", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_from_email: str = os.getenv("SMTP_FROM_EMAIL", "noreply@quizee.com")
    smtp_use_tls: bool = os.getenv("SMTP_USE_TLS", "true").lower() in ("true", "1", "yes")
    otp_expire_minutes: int = int(os.getenv("OTP_EXPIRE_MINUTES", "5"))
    # Image storage (Cloudinary). Either CLOUDINARY_URL=cloudinary://<key>:<secret>@<cloud>
    # or the three separate variables. When unset, images stay in the database.
    cloudinary_url: str = os.getenv("CLOUDINARY_URL", "")
    cloudinary_cloud_name: str = os.getenv("CLOUDINARY_CLOUD_NAME", "")
    cloudinary_api_key: str = os.getenv("CLOUDINARY_API_KEY", "")
    cloudinary_api_secret: str = os.getenv("CLOUDINARY_API_SECRET", "")
    cloudinary_folder: str = os.getenv("CLOUDINARY_FOLDER", "quizforge")
    environment: str = os.getenv("ENVIRONMENT", os.getenv("APP_ENV", "development"))
    # Payments (Razorpay). Off until PAYMENTS_ENABLED=true AND keys are set: nobody is locked out before that.
    payments_enabled_flag: bool = os.getenv("PAYMENTS_ENABLED", "false").lower() in ("true", "1", "yes")
    razorpay_key_id: str = os.getenv("RAZORPAY_KEY_ID", "")
    razorpay_key_secret: str = os.getenv("RAZORPAY_KEY_SECRET", "")
    razorpay_webhook_secret: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
    pass_main_paise: int = int(os.getenv("PASS_MAIN_PAISE", "9900"))           # JEE Main plan: ₹99
    pass_advanced_paise: int = int(os.getenv("PASS_ADVANCED_PAISE", "19900"))  # JEE Main + Advanced plan: ₹199
    pass_days: int = int(os.getenv("PASS_DAYS", "30"))
    trial_days: int = int(os.getenv("TRIAL_DAYS", "7"))

    @property
    def payments_enabled(self) -> bool:
        return self.payments_enabled_flag and bool(self.razorpay_key_id and self.razorpay_key_secret)

    @property
    def is_production(self) -> bool:
        env = (self.environment or "").lower().strip()
        return env in ("production", "prod") or bool(os.getenv("RENDER"))

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

DEFAULT_SECRET_KEY = "change-this-secret-key-in-production"
if settings.is_production:
    # Login tokens are signed with this key: with the public default anyone could make an admin token.
    if not settings.secret_key or settings.secret_key == DEFAULT_SECRET_KEY:
        raise RuntimeError("SECRET_KEY is not set. Set a long random value in the hosting dashboard.")
    if len(settings.secret_key) < 32:
        import logging
        logging.getLogger("quizee").warning("SECRET_KEY is shorter than 32 characters; use a longer random value.")

# Async engine
engine = create_async_engine(
    normalize_db_url(settings.database_url),
    echo=False,          # set True to see SQL in console during dev
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    """FastAPI dependency — yields a DB session and closes it after the request."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """Create all tables. Called on app startup."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
