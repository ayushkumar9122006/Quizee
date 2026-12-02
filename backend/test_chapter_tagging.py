"""
Chapter tagging: keyword accuracy on a fixed JEE benchmark (and a held-out set), and the AI flow
(with a simulated model: agreement, disagreement → second look, garbage → keyword fallback).
"""
import asyncio, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "tests_data"))
from chapter_benchmark import BENCH, NO_SUBJECT, HOLDOUT
from database.config import settings
from services import chapter_tagger as ct
from services.jee_syllabus import keyword_suggest


def acc(rows, give_subject):
    ok = sum(1 for s, ch, t in rows if (keyword_suggest(t, s if give_subject else None) or (None, None))[:2] == (s, ch))
    return ok / len(rows)


# 1. keywords: benchmark (tuned) and held-out (never tuned on)
a1, a2, a3 = acc(BENCH, True), acc(NO_SUBJECT + BENCH, False), acc(HOLDOUT, True)
print(f"keywords: benchmark {a1:.0%}, no subject {a2:.0%}, held-out {a3:.0%}")
assert a1 >= 0.97 and a2 >= 0.95 and a3 >= 0.75, (a1, a2, a3)
# word starts only: "concurrent" is not "current", "using" is not "sin"
assert (keyword_suggest("Three lines are concurrent at a point. Find k.", "Mathematics") or (0, ""))[1] != "Current Electricity"
assert (keyword_suggest("Using the given data find the mean.", "Mathematics") or (0, ""))[1] == "Statistics"

# 2. AI flow with a simulated model
settings.openrouter_api_key = "test"
truth = {t: (s, ch) for s, ch, t in BENCH + HOLDOUT}
calls = []


def model(kind):
    async def fake(messages, max_tokens=0, model=None, temperature=None):
        prompt = messages[-1]["content"]
        calls.append(prompt)
        q = prompt.split("Question:\n", 1)[1].split("\n\n", 1)[0]
        want = truth.get(q)
        if kind == "garbage":
            return "I think it is about physics."
        if "Reply 1 or 2" in prompt:      # second look: an honest model picks the true chapter if offered
            first = re.search(r"^1\. ([^:]+): (.+?)  \(", prompt, re.M).groups()
            return "1" if want and tuple(first) == want else "2"
        lines = re.findall(r"^(\d+)\. (?:(\w+): )?(.+?)  \(", prompt, re.M)
        for num, subj, ch in lines:
            if want and ch == want[1]:
                if kind == "sloppy" and q in sloppy_wrong:   # first answer wrong on some questions
                    return str(int(num) % len(lines) + 1)
                return num
        return "1"
    return fake


sloppy_wrong = {t for i, (_, _, t) in enumerate(HOLDOUT) if i % 3 == 0}

async def run(kind):
    ct.call_openrouter = model(kind)
    res = await ct.suggest_many([{"key": str(i), "text": t, "subject": s} for i, (s, ch, t) in enumerate(HOLDOUT)])
    right = sum(1 for r, (s, ch, t) in zip(res, HOLDOUT) if r["chapter"] == ch)
    return right / len(HOLDOUT), res

good, res = asyncio.run(run("good"))
assert good == 1.0, good
agree = [r for r in res if r["confidence"] >= 0.9]
print(f"AI (accurate model): {good:.0%} right, {len(agree)} of {len(res)} also backed by keywords (confidence 0.95)")

sloppy, res = asyncio.run(run("sloppy"))
print(f"AI (model wrong on 1 in 3 first answers): {sloppy:.0%} right after the second look")
assert sloppy >= 0.75, sloppy

junk, res = asyncio.run(run("garbage"))
assert all(r["source"] in ("keyword", None) for r in res) and abs(junk - a3) < 1e-9, junk
print(f"AI returns garbage: falls back to keywords ({junk:.0%})")

# 3. image-only questions: the plain-text copy saved at import is what "Auto-tag" reads
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from models.all_models import Base, User
from schemas.quiz import QuizCreate, QuestionCreate, OptionCreate
from crud.quiz import create_quiz, get_quiz
from routers.quiz import auto_tag_chapters


async def image_only():
    settings.openrouter_api_key = ""          # keywords only
    eng = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with eng.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=eng, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        admin = User(name="A", email="a@t", hashed_password="x", role="admin"); db.add(admin); await db.commit()
        quiz = await create_quiz(db, QuizCreate(title="Img", questions=[
            QuestionCreate(section="Physics – Section A", text="", question_image="data:image/png;base64,AAAA",
                           tag_text="Light passes through an equilateral prism at minimum deviation. The refractive index is",
                           options=[OptionCreate(order_index=i, text=t) for i, t in enumerate("abcd")], correct_answer=0),
        ]), admin.id)
        await db.commit()
        await auto_tag_chapters(quiz.id, False, db, admin)
        q = (await get_quiz(db, quiz.id)).questions[0]
        assert q.chapter == "Ray Optics" and q.chapter_source == "keyword" and q.chapter_confidence, (q.chapter, q.chapter_source)
    await eng.dispose()

asyncio.run(image_only())
print("image-only question tagged from its saved text")
print("test_chapter_tagging PASSED")
