"""
QuizForge — FastAPI Application Entry Point
Block 1: Database, Models, CRUD
Block 2: JWT Auth, Quiz/Session APIs, LLM
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import os

from database.config import init_db, settings
from routers import auth, quiz, session, llm, notice, progress, notebook, motivation, billing, admin_users, test_plans, feedback, solutions, csp_report, broadcast, syllabus


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    # Build any missing saved progress numbers in the background (first deploy of
    # Phase 2, or after answer keys / chapters changed), so no page waits for it.
    import asyncio
    from services.stats_store import backfill
    task = asyncio.create_task(backfill())
    yield
    task.cancel()


# Ensure upload directories exist BEFORE StaticFiles mounts below — StaticFiles
# checks the directory exists at import time, which runs before the lifespan
# startup handler above ever gets a chance to run.
os.makedirs(f"{settings.upload_dir}/question_images", exist_ok=True)
os.makedirs(f"{settings.upload_dir}/diagrams", exist_ok=True)

app = FastAPI(
    title="QuiZee API",
    description="AI-powered JEE test platform with progress analytics",
    version="3.0.0",
    lifespan=lifespan,
)

# ── CORS — allow configured frontend origins and localhost ────────────────────
cors_origins = [
    "http://localhost:5173",
    "http://localhost:3000",
    "http://localhost:80",
    "http://localhost",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:8000",
]
if settings.frontend_url:
    for u in settings.frontend_url.split(","):
        clean = u.strip().rstrip("/")
        if clean and clean not in cors_origins:
            cors_origins.append(clean)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Static uploads ─────────────────────────────────────────────────────────────
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")

# ── HTTP routers ──────────────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(quiz.router)
app.include_router(session.router)
app.include_router(llm.router)
app.include_router(notice.router)
app.include_router(notebook.router)   # /progress/target must register before /progress/{...} routes
app.include_router(motivation.router)
app.include_router(progress.router)
app.include_router(billing.router)
app.include_router(admin_users.router)
app.include_router(test_plans.router)
app.include_router(feedback.router)
app.include_router(solutions.router)
app.include_router(csp_report.router)
app.include_router(broadcast.router)
app.include_router(syllabus.router)


@app.get("/health")
async def health():
    from services.chapter_tagger import vision_status as _vision_status
    return {
        "status": "ok",
        "version": "3.0.0",
        "model": settings.openrouter_model,
        **_vision_status(),
    }
