"""Seed a LOCAL load-test database: admin, N students, 3 finished past tests with results, 1 live JEE test.

    LOAD_DSN=postgresql://user:pass@localhost:5432/qf_load N_STUDENTS=500 python seed.py

Run `alembic upgrade head` on the empty database and start the API (LOAD_API) first.
"""
import asyncio, hashlib, json, os, random, sys, time, uuid
from datetime import datetime, timedelta
P = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getenv("BACKEND_DIR", os.path.join(P, "..", "..", "backend")))
import asyncpg, httpx
from passlib.context import CryptContext

N = int(os.getenv("N_STUDENTS", "2000"))
# Local database only (never production). Example: postgresql://user:pass@localhost:5432/qf_load
DSN = os.environ["LOAD_DSN"]
API = os.getenv("LOAD_API", "http://127.0.0.1:8000")
PAPER = os.getenv("LOAD_PAPER", os.path.join(P, "..", "pdf-format", "sample_jee_main.pdf"))

def fake_url(data_url):
    if not data_url or not str(data_url).startswith("data:"): return data_url
    return f"https://res.cloudinary.com/democloud/image/upload/f_auto,q_auto/v1/quizforge/{hashlib.md5(data_url.encode()).hexdigest()[:16]}.png"

async def main():
    random.seed(7)
    pw = CryptContext(schemes=["bcrypt"]).hash("Load@1234")
    db = await asyncpg.connect(DSN)
    now = datetime.utcnow()
    admin_id = str(uuid.uuid4())
    await db.execute("insert into users (id,email,name,hashed_password,role,is_active,daily_goal,created_at,updated_at) values ($1,'admin@loadtest.in','Load Admin',$2,'admin',true,10,$3,$3)", admin_id, pw, now)
    students = [(str(uuid.uuid4()), f"s{i:05d}@loadtest.in", f"Student {i:05d}", pw, "student", True, 10, now, now) for i in range(1, N + 1)]
    await db.copy_records_to_table("users", records=students, columns=["id","email","name","hashed_password","role","is_active","daily_goal","created_at","updated_at"])
    print("users", N)

    # build the JEE paper payload (images → Cloudinary-style URLs, as on the live site)
    from services.pdf_importer_service import analyze_pdf
    res = await analyze_pdf(open(PAPER, "rb").read(), os.path.basename(PAPER), default_section="General")
    qs = []
    for i, q in enumerate(res.questions):
        qs.append({"order_index": i, "section": q.section, "subject": q.subject, "chapter": None, "text": q.text or "",
                   "question_image": fake_url(q.question_image), "diagram": fake_url(q.diagram), "question_type": q.question_type,
                   "correct_answer": q.correct_answer, "raw_answer": q.raw_answer, "positive_marks": 4, "negative_marks": 1,
                   "content_type": "image" if q.question_image and not q.text else "text",
                   "options": [{"order_index": j, "text": o.text or "", "image": fake_url(o.image), "content_type": "image" if o.image else "text"} for j, o in enumerate(q.options)]})
    # A real JEE Main paper has 75 questions; repeat the sample's questions up to LOAD_QUESTIONS
    want = int(os.getenv("LOAD_QUESTIONS", "75"))
    if qs and len(qs) < want:
        qs = [dict(qs[i % len(qs)], order_index=i) for i in range(want)]
    json.dump(qs, open(os.path.join(P, "paper_payload.json"), "w"))
    c = httpx.Client(base_url=API, timeout=120)
    A = {"Authorization": "Bearer " + c.post("/auth/login", json={"email": "admin@loadtest.in", "password": "Load@1234"}).json()["access_token"]}
    quiz_ids = []
    for title in ["Past Test 1", "Past Test 2", "Past Test 3", "JEE Main LIVE Load Test"]:
        r = c.post("/quizzes/", headers=A, json={"title": title, "total_duration_minutes": 180, "time_per_q_sec": 144, "questions": qs})
        r.raise_for_status(); qid = r.json()["id"]; c.post(f"/quizzes/{qid}/publish", headers=A).raise_for_status(); quiz_ids.append(qid)
    print("quizzes", quiz_ids)

    # past tests: one session each, every student submitted, ranks computed once
    stu = [(s[0], s[2]) for s in students]
    skill = {sid: random.betavariate(2.2, 2.8) for sid, _ in stu}
    for k, qid in enumerate(quiz_ids[:3]):
        day = now - timedelta(days=21 - 7 * k)
        await db.execute("update quizzes set availability_start=$2, availability_end=$3 where id=$1", qid, day - timedelta(hours=1), day + timedelta(hours=4))
        sess = str(uuid.uuid4())
        await db.execute("insert into quiz_sessions (id,quiz_id,status,started_at,created_at,max_students) values ($1,$2,'active',$3,$3,100000)", sess, qid, day)
        qrows = await db.fetch("select id, question_type, correct_answer, raw_answer from questions where quiz_id=$1 order by order_index", qid)
        attempts, answers, board = [], [], []
        for sid, name in stu:
            aid = str(uuid.uuid4()); p = min(0.95, skill[sid] + 0.05 * k)
            score = cor = inc = sk = 0
            for q in qrows:
                r_ = random.random()
                if r_ < 0.12:
                    answers.append((str(uuid.uuid4()), aid, q["id"], None, None, False, False, 0.0, random.randint(5, 60), day)); sk += 1; continue
                ok = random.random() < p
                if q["question_type"] == "numerical":
                    txt = (q["raw_answer"] or "0").split(" or ")[0] if ok else "7"
                    answers.append((str(uuid.uuid4()), aid, q["id"], None, txt, False, ok, 4.0 if ok else -1.0, random.randint(30, 300), day))
                else:
                    ca = q["correct_answer"] if q["correct_answer"] is not None else 0
                    sel = ca if ok else (ca + random.randint(1, 3)) % 4
                    answers.append((str(uuid.uuid4()), aid, q["id"], sel, None, False, ok, 4.0 if ok else -1.0, random.randint(20, 300), day))
                if ok: score += 4; cor += 1
                else: score -= 1; inc += 1
            tt = random.randint(5400, 10800)
            attempts.append([aid, sess, sid, float(score), 300.0, cor / max(1, cor + inc), cor, inc, sk, 0, "submitted", day, day + timedelta(seconds=tt), tt])
            board.append([str(uuid.uuid4()), sess, sid, name, float(score), 300.0, cor / max(1, cor + inc), 0, tt, day + timedelta(seconds=tt), day])
        order = sorted(range(len(attempts)), key=lambda i: (-attempts[i][3], attempts[i][13]))
        for rank, i in enumerate(order, 1):
            attempts[i].append(rank); board[i][7] = rank
        await db.copy_records_to_table("attempts", records=[tuple(a) for a in attempts], columns=["id","session_id","student_id","score","total_marks","accuracy","correct_count","incorrect_count","skipped_count","marked_count","status","started_at","submitted_at","time_taken_sec","rank"])
        await db.copy_records_to_table("answers", records=answers, columns=["id","attempt_id","question_id","selected_option","response_text","marked_for_review","is_correct","marks_awarded","time_taken_sec","answered_at"])
        await db.copy_records_to_table("leaderboard", records=[tuple(b) for b in board], columns=["id","session_id","student_id","student_name","score","total_marks","accuracy","rank","time_taken_sec","submitted_at","updated_at"])
        print(f"past test {k+1}: {len(attempts)} attempts, {len(answers)} answers")
    await db.execute("update quizzes set availability_start=$2, availability_end=null where id=$1", quiz_ids[3], now - timedelta(hours=1))
    json.dump({"live_quiz": quiz_ids[3], "students": N}, open(os.path.join(P, "seed_out.json"), "w"))
    await db.close()

asyncio.run(main())
