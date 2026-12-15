"""
Progress analytics — turns every submitted test into a long-term picture of a
JEE student's preparation.

Three views are built from the same per-attempt summaries:

  • attempt report   — one test: rank, NTA-style percentile, subject-wise rank vs
                       topper/average, and where marks were lost (by chapter).
  • student progress — all tests of one student: score/percentile curve, whether
                       they are improving, chapters they get wrong test after test,
                       and a rule-based study plan.
  • batch insights   — all students: chapters the whole batch keeps getting wrong,
                       per-test averages, and a student list with trend labels.

Answer classification (per question in an attempt):
  correct  — is_correct
  partial  — not fully correct but positive marks (multi-correct partial credit)
  wrong    — attempted, zero / negative marks
  skipped  — not attempted (no option, no response text)
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import datetime
from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.all_models import (
    Answer, Attempt, AttemptStatus, Question, Quiz, QuizSession, User,
)
from services.jee_syllabus import SUBJECTS, infer_subject
from types import SimpleNamespace
from crud.session import has_answer_key
from services.jee_percentile import estimate_percentile, scale_to_300, marks_for_percentile, SOURCE_NOTE

# Progress is shown per test category: a 25-question formula test must not be mixed with full papers,
# and the out-of-300 target / JEE Main percentile estimate only make sense for full JEE Main papers.
PROGRESS_CATEGORIES = [
    ("jee_main", "JEE Main (full syllabus)"),
    ("part_syllabus", "Part syllabus"),
    ("formula", "Formula"),
    ("jee_advanced", "JEE Advanced"),
]
FULL_PAPER_CATEGORY = "jee_main"

DONE = [AttemptStatus.submitted.value, AttemptStatus.auto_submitted.value]
UNTAGGED = "Untagged"
OTHER_SUBJECT = "Other"

# Trend thresholds (percentage points per test)
TREND_EPS = 1.5
RECENT_WINDOW = 3

# Time strategy thresholds (seconds on a single question)
SLOW_SEC = 240      # "spent over 4 minutes and still got it wrong"
RUSHED_SEC = 20     # "rushed in under 20 seconds and got it wrong"

# Difficulty from how the batch did (share of test-takers who got it right)
EASY_P, HARD_P = 0.70, 0.30
MIN_RATED_COHORT = 5
EASY_MIN_TAKERS = 10       # "easy questions dropped" needs at least this many students on the question
RELIABLE_BATCH = 30        # percentile / difficulty from fewer students is shown as "rough"


# ── small helpers ─────────────────────────────────────────────────────────────

def _r(x: float, nd: int = 1) -> float:
    return round(float(x), nd)


def _pct(num: float, den: float, nd: int = 1) -> float:
    return _r(100.0 * num / den, nd) if den else 0.0


def _max_marks(q: dict) -> float:
    pm = q.get("positive_marks")
    return float(pm if pm is not None else (q.get("marks") or 1.0))


def _is_attempted(selected_option, response_text) -> bool:
    if selected_option is not None:
        return True
    if response_text is None:
        return False
    t = str(response_text).strip()
    if t == "":
        return False
    if t.startswith("["):
        try:
            return len(json.loads(t)) > 0
        except Exception:
            return True
    return True


def _classify(ans: Optional[dict]) -> str:
    if not ans or not _is_attempted(ans["selected_option"], ans["response_text"]):
        return "skipped"
    if ans["is_correct"]:
        return "correct"
    if (ans["marks_awarded"] or 0) > 0:
        return "partial"
    return "wrong"


def _blank_bucket() -> dict:
    return {
        "questions": 0, "attempted": 0, "correct": 0, "partial": 0, "wrong": 0, "skipped": 0,
        "score": 0.0, "max": 0.0, "negative": 0.0, "time_sec": 0,
    }


def _add(bucket: dict, kind: str, marks: float, max_m: float, t: int) -> None:
    bucket["questions"] += 1
    bucket[kind] += 1
    if kind != "skipped":
        bucket["attempted"] += 1
    bucket["score"] += marks
    bucket["max"] += max_m
    if marks < 0:
        bucket["negative"] += -marks
    bucket["time_sec"] += int(t or 0)


def _finish(bucket: dict) -> dict:
    b = dict(bucket)
    b["score"] = _r(b["score"], 2)
    b["max"] = _r(b["max"], 2)
    b["negative"] = _r(b["negative"], 2)
    b["score_pct"] = _pct(b["score"], b["max"])
    b["accuracy"] = _pct(b["correct"], b["attempted"])
    b["mistake_pct"] = _pct(b["wrong"], b["attempted"])
    b["skip_pct"] = _pct(b["skipped"], b["questions"])
    b["marks_lost"] = _r(b["max"] - b["score"], 2)
    b["avg_time_sec"] = _r(b["time_sec"] / b["questions"], 1) if b["questions"] else 0.0
    return b


def _slope(values: list[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    xs = list(range(n))
    mx, my = sum(xs) / n, sum(values) / n
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, values)) / den if den else 0.0


def _trend(values: list[float]) -> dict:
    """Label a series as improving / declining / steady."""
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return {"label": "not_enough_data", "slope": 0.0, "last_vs_prev": None, "tests": len(vals)}
    window = vals[-6:]  # recent form matters more than first-ever test
    s = _slope(window)
    prev = vals[-1 - RECENT_WINDOW:-1] or vals[:-1]
    last_vs_prev = vals[-1] - sum(prev) / len(prev)
    if s > TREND_EPS or (len(vals) == 2 and last_vs_prev > 3):
        label = "improving"
    elif s < -TREND_EPS or (len(vals) == 2 and last_vs_prev < -3):
        label = "declining"
    else:
        label = "steady"
    return {"label": label, "slope": _r(s, 2), "last_vs_prev": _r(last_vs_prev, 1), "tests": len(vals)}


# ── data loading ──────────────────────────────────────────────────────────────

async def _load(
    db: AsyncSession,
    quiz_ids: Optional[Iterable[str]] = None,
    attempt_ids: Optional[Iterable[str]] = None,
    student_id: Optional[str] = None,
) -> dict:
    """
    Load everything needed for analytics in a handful of flat queries.
    quiz_ids=None means all quizzes that have at least one submitted attempt.
    attempt_ids / student_id narrow it to those attempts (their answers only).
    """
    att_q = (
        select(
            Attempt.id, Attempt.student_id, Attempt.session_id, Attempt.score, Attempt.total_marks,
            Attempt.time_taken_sec, Attempt.submitted_at, Attempt.started_at, Attempt.status,
            QuizSession.quiz_id,
        )
        .join(QuizSession, Attempt.session_id == QuizSession.id)
        .where(Attempt.status.in_(DONE))
    )
    if quiz_ids is not None:
        quiz_ids = list(set(quiz_ids))
        if not quiz_ids:
            return {"quizzes": {}, "questions": {}, "attempts": [], "answers": {}, "users": {}}
        att_q = att_q.where(QuizSession.quiz_id.in_(quiz_ids))
    if attempt_ids is not None:
        attempt_ids = list(set(attempt_ids))
        if not attempt_ids:
            return {"quizzes": {}, "questions": {}, "attempts": [], "answers": {}, "users": {}}
        att_q = att_q.where(Attempt.id.in_(attempt_ids))
    if student_id is not None:
        att_q = att_q.where(Attempt.student_id == student_id)
    attempts = [dict(r._mapping) for r in (await db.execute(att_q)).all()]
    qids = sorted({a["quiz_id"] for a in attempts})

    quizzes = {}
    questions: dict[str, list[dict]] = defaultdict(list)
    if qids:
        for r in (await db.execute(
            select(Quiz.id, Quiz.title, Quiz.subject, Quiz.created_at, Quiz.availability_start).where(Quiz.id.in_(qids))
        )).all():
            quizzes[r.id] = dict(r._mapping)
        for r in (await db.execute(
            select(
                Question.id, Question.quiz_id, Question.order_index, Question.section, Question.subject,
                Question.chapter, Question.chapter_source, Question.question_type, Question.marks,
                Question.correct_answer, Question.raw_answer,
                Question.positive_marks, Question.negative_marks, Question.created_at,
            ).where(Question.quiz_id.in_(qids)).order_by(Question.quiz_id, Question.order_index)
        )).all():
            q = dict(r._mapping)
            q["subject_key"] = q["subject"] or infer_subject(q["section"], quizzes.get(q["quiz_id"], {}).get("subject")) or OTHER_SUBJECT
            q["chapter_key"] = q["chapter"] or UNTAGGED
            q["has_key"] = has_answer_key(SimpleNamespace(**q))
            questions[q["quiz_id"]].append(q)

    answers: dict[str, dict[str, dict]] = defaultdict(dict)
    att_ids = [a["id"] for a in attempts]
    for i in range(0, len(att_ids), 2000):
        chunk = att_ids[i:i + 2000]
        for r in (await db.execute(
            select(
                Answer.attempt_id, Answer.question_id, Answer.selected_option, Answer.response_text,
                Answer.is_correct, Answer.marks_awarded, Answer.time_taken_sec, Answer.error_reason,
            ).where(Answer.attempt_id.in_(chunk))
        )).all():
            answers[r.attempt_id][r.question_id] = dict(r._mapping)

    student_ids = sorted({a["student_id"] for a in attempts})
    users = {}
    if student_ids:
        for r in (await db.execute(
            select(User.id, User.name, User.email).where(User.id.in_(student_ids))
        )).all():
            users[r.id] = dict(r._mapping)

    return {"quizzes": quizzes, "questions": questions, "attempts": attempts, "answers": answers, "users": users}


# ── per-attempt summary ───────────────────────────────────────────────────────

def _summarize(att: dict, qs: list[dict], ans_map: dict[str, dict]) -> dict:
    submitted = att["submitted_at"] or att["started_at"]
    total = _blank_bucket()
    subjects: dict[str, dict] = defaultdict(_blank_bucket)
    chapters: dict[tuple[str, str], dict] = defaultdict(_blank_bucket)
    qtypes: dict[str, dict] = defaultdict(_blank_bucket)
    per_question = []
    for q in qs:
        # Questions appended to a quiz after this attempt was submitted don't count against it
        if submitted and q["created_at"] and q["created_at"] > submitted and q["id"] not in ans_map:
            continue
        if not q["has_key"]:
            continue  # ungraded until the admin sets an answer key
        a = ans_map.get(q["id"])
        kind = _classify(a)
        marks = float(a["marks_awarded"] or 0) if a else 0.0
        mm = _max_marks(q)
        t = int(a["time_taken_sec"] or 0) if a else 0
        _add(total, kind, marks, mm, t)
        _add(subjects[q["subject_key"]], kind, marks, mm, t)
        _add(chapters[(q["subject_key"], q["chapter_key"])], kind, marks, mm, t)
        _add(qtypes[q["question_type"] or "single_correct"], kind, marks, mm, t)
        per_question.append({
            "question_id": q["id"], "kind": kind, "marks": marks, "max": mm, "time": t,
            "subject": q["subject_key"], "chapter": q["chapter_key"], "number": (q["order_index"] or 0) + 1,
            "question_type": q["question_type"] or "single_correct",
            "reason": (a.get("error_reason") if a and kind != "correct" else None),
            "neg": float(q.get("negative_marks") or 0.0),
        })

    tot = _finish(total)
    score = float(att["score"] or 0)
    max_total = float(att["total_marks"] or 0) or tot["max"]
    return {
        "attempt_id": att["id"],
        "student_id": att["student_id"],
        "quiz_id": att["quiz_id"],
        "session_id": att["session_id"],
        "date": submitted,
        "score": _r(score, 2),
        "total_marks": _r(max_total, 2),
        "score_pct": _pct(score, max_total),
        "time_taken_sec": int(att["time_taken_sec"] or 0),
        "auto_submitted": att["status"] == AttemptStatus.auto_submitted.value,
        "totals": tot,
        "subjects": {k: _finish(v) for k, v in subjects.items()},
        "chapters": {k: _finish(v) for k, v in chapters.items()},
        "question_types": {k: _finish(v) for k, v in qtypes.items()},
        "per_question": per_question,
    }


def _rank_and_percentile(values: list[tuple[str, float, int]], target_id: str) -> tuple[Optional[int], Optional[float], int]:
    """values: [(id, score, time)] → (rank, NTA percentile, N). Ties broken by less time."""
    n = len(values)
    me = next((v for v in values if v[0] == target_id), None)
    if not me:
        return None, None, n
    rank = 1 + sum(1 for v in values if v[1] > me[1] or (v[1] == me[1] and v[2] < me[2]))
    percentile = _r(100.0 * sum(1 for v in values if v[1] <= me[1]) / n, 2) if n else None
    return rank, percentile, n


class Cohorts:
    """All submitted attempts grouped per quiz, each with its summary."""

    def __init__(self, data: dict):
        self.data = data
        self.by_quiz: dict[str, list[dict]] = defaultdict(list)
        self.by_attempt: dict[str, dict] = {}
        self._difficulty_cache: dict[str, dict] = {}
        for att in data["attempts"]:
            s = _summarize(att, data["questions"].get(att["quiz_id"], []), data["answers"].get(att["id"], {}))
            self.by_quiz[att["quiz_id"]].append(s)
            self.by_attempt[att["id"]] = s

    def quiz_title(self, quiz_id: str) -> str:
        return (self.data["quizzes"].get(quiz_id) or {}).get("title") or "Test"

    def standing(self, s: dict) -> dict:
        """Overall + subject-wise rank, percentile, topper and average for one summary."""
        cohort = self.by_quiz[s["quiz_id"]]
        rank, perc, n = _rank_and_percentile(
            [(c["attempt_id"], c["score"], c["time_taken_sec"]) for c in cohort], s["attempt_id"]
        )
        scores = [c["score"] for c in cohort]
        subj = {}
        for name, mine in s["subjects"].items():
            vals = [(c["attempt_id"], c["subjects"].get(name, {}).get("score", 0.0), c["subjects"].get(name, {}).get("time_sec", 0)) for c in cohort]
            r, p, _ = _rank_and_percentile(vals, s["attempt_id"])
            sv = [v[1] for v in vals]
            subj[name] = {
                **mine,
                "rank": r,
                "percentile": p,
                "topper_score": _r(max(sv), 2) if sv else 0.0,
                "average_score": _r(sum(sv) / len(sv), 2) if sv else 0.0,
            }
        return {
            "rank": rank,
            "percentile": perc,
            "participants": n,
            "topper_score": _r(max(scores), 2) if scores else 0.0,
            "average_score": _r(sum(scores) / len(scores), 2) if scores else 0.0,
            "subjects": subj,
        }

    def question_difficulty(self, quiz_id: str) -> dict[str, dict]:
        """Per question: share of the batch that got it right → easy / medium / hard (None if batch too small)."""
        if quiz_id in self._difficulty_cache:
            return self._difficulty_cache[quiz_id]
        cohort = self.by_quiz[quiz_id]
        seen: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for c in cohort:
            for pq in c["per_question"]:
                seen[pq["question_id"]][1] += 1
                if pq["kind"] == "correct":
                    seen[pq["question_id"]][0] += 1
        out = {}
        for qid, (ok, n) in seen.items():
            p = ok / n if n else 0.0
            level = None
            if n >= MIN_RATED_COHORT:
                level = "easy" if p >= EASY_P else "hard" if p < HARD_P else "medium"
            out[qid] = {"p": round(p, 3), "level": level, "n": n}
        self._difficulty_cache[quiz_id] = out
        return out

    def topper(self, quiz_id: str) -> Optional[dict]:
        cohort = self.by_quiz[quiz_id]
        return min(cohort, key=lambda c: (-c["score"], c["time_taken_sec"])) if cohort else None

    def chapter_batch_accuracy(self, quiz_id: str) -> dict[tuple[str, str], float]:
        agg: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
        for c in self.by_quiz[quiz_id]:
            for k, b in c["chapters"].items():
                agg[k][0] += b["correct"]
                agg[k][1] += b["attempted"]
        return {k: _pct(v[0], v[1]) for k, v in agg.items()}


def _time_strategy(cohorts: "Cohorts", s: dict) -> dict:
    """Slow-and-wrong, rushed-and-wrong, and time per subject vs the topper and batch."""
    slow, rushed, slow_right = [], [], []
    for pq in s["per_question"]:
        if pq["kind"] in ("wrong", "partial") and pq["time"] > SLOW_SEC:
            slow.append(pq)
        elif pq["kind"] in ("wrong", "partial") and 0 < pq["time"] < RUSHED_SEC:
            rushed.append(pq)
        elif pq["kind"] == "correct" and pq["time"] > SLOW_SEC:
            slow_right.append(pq)

    def item(pq):
        return {
            "number": pq["number"], "question_id": pq["question_id"], "subject": pq["subject"],
            "chapter": pq["chapter"], "time_sec": pq["time"], "kind": pq["kind"],
            "marks_lost": _r(pq["max"] - pq["marks"], 2),
        }

    top = cohorts.topper(s["quiz_id"])
    cohort = cohorts.by_quiz[s["quiz_id"]]
    subjects = []
    for name in _subject_order(s["subjects"].keys()):
        mine = s["subjects"][name]
        t = top["subjects"].get(name, {}) if top else {}
        batch_times = [c["subjects"].get(name, {}).get("time_sec", 0) for c in cohort]
        subjects.append({
            "subject": name,
            "my_time_sec": mine["time_sec"],
            "my_score_pct": mine["score_pct"],
            "topper_time_sec": t.get("time_sec", 0),
            "topper_score_pct": t.get("score_pct", 0.0),
            "batch_avg_time_sec": _r(sum(batch_times) / len(batch_times), 0) if batch_times else 0,
            "questions": mine["questions"],
        })
    return {
        "slow_threshold_sec": SLOW_SEC,
        "rushed_threshold_sec": RUSHED_SEC,
        "slow_wrong": [item(p) for p in sorted(slow, key=lambda p: -p["time"])],
        "rushed_wrong": [item(p) for p in sorted(rushed, key=lambda p: p["time"])],
        "slow_correct": len(slow_right),
        "time_on_slow_wrong_sec": sum(p["time"] for p in slow),
        "marks_lost_slow_wrong": _r(sum(p["max"] - p["marks"] for p in slow), 2),
        "marks_lost_rushed_wrong": _r(sum(p["max"] - p["marks"] for p in rushed), 2),
        "subjects": subjects,
        "topper_total_time_sec": top["time_taken_sec"] if top else 0,
        "my_total_time_sec": s["time_taken_sec"],
    }


def _difficulty_breakdown(cohorts: "Cohorts", s: dict) -> dict:
    diff = cohorts.question_difficulty(s["quiz_id"])
    buckets = {lvl: _blank_bucket() for lvl in ("easy", "medium", "hard", "unrated")}
    easy_misses = []
    for pq in s["per_question"]:
        d = diff.get(pq["question_id"], {})
        lvl = d.get("level") or "unrated"
        _add(buckets[lvl], pq["kind"], pq["marks"], pq["max"], pq["time"])
        if lvl == "easy" and pq["kind"] != "correct":
            easy_misses.append({
                "number": pq["number"], "question_id": pq["question_id"], "subject": pq["subject"],
                "chapter": pq["chapter"], "kind": pq["kind"], "batch_correct_pct": _r(100 * d["p"], 0),
                "marks_lost": _r(pq["max"] - pq["marks"], 2),
            })
    levels = {k: _finish(v) for k, v in buckets.items()}
    easy_ps = [100 * diff[m["question_id"]]["p"] for m in easy_misses]
    return {
        "levels": levels,
        "rated": any(v["questions"] for k, v in levels.items() if k != "unrated"),
        "easy_marks_lost": levels["easy"]["marks_lost"],
        "easy_misses": sorted(easy_misses, key=lambda m: -m["batch_correct_pct"]),
        "easy_misses_avg_batch_pct": _r(sum(easy_ps) / len(easy_ps), 0) if easy_ps else None,
        "thresholds": {"easy_at_least_pct": int(EASY_P * 100), "hard_below_pct": int(HARD_P * 100), "min_cohort": MIN_RATED_COHORT},
    }


def _target_view(target: Optional[float], score: float, total: float, subjects: dict) -> Optional[dict]:
    """Gap to the student's goal (out of 300), overall and per subject (each subject out of 100)."""
    s300 = scale_to_300(score, total)
    est = estimate_percentile(s300) if s300 is not None else None
    if not target:
        return {"target_marks": None, "score_300": s300, "estimated_percentile": est, "note": SOURCE_NOTE}
    per_subject_target = target / 3.0
    subj = []
    for name in _subject_order(subjects.keys()):
        if name == OTHER_SUBJECT:
            continue
        b = subjects[name]
        out_of_100 = _r(100.0 * b["score"] / b["max"], 1) if b["max"] else 0.0
        subj.append({
            "subject": name,
            "score_100": out_of_100,
            "target_100": _r(per_subject_target, 1),
            "gap": _r(per_subject_target - out_of_100, 1),
        })
    return {
        "target_marks": target,
        "target_percentile": estimate_percentile(target),
        "score_300": s300,
        "estimated_percentile": est,
        "gap": _r(target - (s300 or 0), 1),
        "subjects": subj,
        "biggest_gap_subject": max(subj, key=lambda x: x["gap"])["subject"] if subj else None,
        "note": SOURCE_NOTE,
    }


def _subject_order(names: Iterable[str]) -> list[str]:
    order = {s: i for i, s in enumerate(SUBJECTS + [OTHER_SUBJECT])}
    return sorted(names, key=lambda n: (order.get(n, 99), n))


# ── attempt report ────────────────────────────────────────────────────────────

async def _target_of(db: AsyncSession, student_id: str) -> Optional[float]:
    return (await db.execute(select(User.target_marks).where(User.id == student_id))).scalar_one_or_none()


async def attempt_report(db: AsyncSession, attempt_id: str) -> Optional[dict]:
    row = (await db.execute(
        select(QuizSession.quiz_id, Quiz.category).join(Attempt, Attempt.session_id == QuizSession.id)
        .join(Quiz, Quiz.id == QuizSession.quiz_id).where(Attempt.id == attempt_id)
    )).first()
    if not row:
        return None
    from services.stats_store import load_cohorts
    from services import study_coach as sc
    from services import syllabus_service as sy
    owner, when = (await db.execute(
        select(Attempt.student_id, func.coalesce(Attempt.submitted_at, Attempt.started_at)).where(Attempt.id == attempt_id)
    )).one()
    category = row.category or FULL_PAPER_CATEGORY
    # the student's previous test of the same type, for "did last test's mistakes repeat?"
    prev = (await db.execute(
        select(Attempt.id, QuizSession.quiz_id)
        .join(QuizSession, Attempt.session_id == QuizSession.id).join(Quiz, Quiz.id == QuizSession.quiz_id)
        .where(Attempt.student_id == owner, Attempt.status.in_(DONE), Attempt.id != attempt_id,
               func.coalesce(Quiz.category, FULL_PAPER_CATEGORY) == category,
               func.coalesce(Attempt.submitted_at, Attempt.started_at) < when)
        .order_by(func.coalesce(Attempt.submitted_at, Attempt.started_at).desc()).limit(1)
    )).first()
    cohorts = await load_cohorts(db, [row.quiz_id] + ([prev.quiz_id] if prev else []), student_id=owner)
    s = cohorts.by_attempt.get(attempt_id)
    if not s:
        return None
    scope = await sy.load_scope(db, owner)
    prev_s = cohorts.by_attempt.get(prev.id) if prev else None
    sy.apply_scope([s] + ([prev_s] if prev_s else []), scope)
    s_in = sy.in_view(s)
    st = cohorts.standing(s)
    batch_acc = cohorts.chapter_batch_accuracy(s["quiz_id"])

    out_ch = {(pq["subject"], pq["chapter"]) for pq in s["per_question"] if pq.get("scope") == "out"}
    in_ch = {(pq["subject"], pq["chapter"]) for pq in s["per_question"] if pq.get("scope") != "out"}
    chapters = []
    for (subj, ch), b in s["chapters"].items():
        chapters.append({
            "subject": subj, "chapter": ch, **b,
            "batch_accuracy": batch_acc.get((subj, ch), 0.0),
            "outside_syllabus": (subj, ch) in out_ch and (subj, ch) not in in_ch,
        })
    chapters.sort(key=lambda c: (-c["marks_lost"], c["subject"], c["chapter"]))

    t = s["totals"]
    negative = t["negative"]
    wrong_lost = sum(max(p["max"] - max(p["marks"], 0), 0) for p in s["per_question"] if p["kind"] in ("wrong", "partial"))
    skipped_lost = sum(p["max"] for p in s["per_question"] if p["kind"] == "skipped")

    return {
        "attempt_id": s["attempt_id"],
        "student_id": s["student_id"],
        "quiz_id": s["quiz_id"],
        "quiz_title": cohorts.quiz_title(s["quiz_id"]),
        "date": s["date"],
        "score": s["score"],
        "total_marks": s["total_marks"],
        "score_pct": s["score_pct"],
        "time_taken_sec": s["time_taken_sec"],
        "rank": st["rank"],
        "percentile": st["percentile"],
        "participants": st["participants"],
        "topper_score": st["topper_score"],
        "average_score": st["average_score"],
        "counts": {k: t[k] for k in ("questions", "attempted", "correct", "partial", "wrong", "skipped")},
        "accuracy": t["accuracy"],
        "mistakes": {
            "negative_marks": _r(negative, 2),
            "marks_lost_to_wrong": _r(wrong_lost, 2),
            "marks_left_in_skipped": _r(skipped_lost, 2),
        },
        "subjects": [{"subject": k, **st["subjects"][k]} for k in _subject_order(st["subjects"].keys())],
        "chapters": chapters,
        "question_types": [{"question_type": k, **v} for k, v in s["question_types"].items()],
        "untagged_questions": sum(c["questions"] for c in chapters if c["chapter"] == UNTAGGED),
        "time_strategy": _time_strategy(cohorts, s),
        "difficulty": _difficulty_breakdown(cohorts, s_in),
        "percentile_reliable": (st["participants"] or 0) >= RELIABLE_BATCH,
        "reliable_from": RELIABLE_BATCH,
        "syllabus": {**sy.split(s), "is_set": scope.is_set, "ask_chapters": _ask_chapters(s, scope)},
        "repeat_check": sc.repeat_check(prev_s, s, lambda x: cohorts.quiz_title(x["quiz_id"])),
        "category": row.category or FULL_PAPER_CATEGORY,
        "target": (_target_view(await _target_of(db, s["student_id"]), s["score"], s["total_marks"], s["subjects"])
                   if (row.category or FULL_PAPER_CATEGORY) == FULL_PAPER_CATEGORY else None),
    }


def _ask_chapters(s: dict, scope) -> list[dict]:
    """Chapters of this test the student left completely and has no syllabus status for:
    the result page asks "Haven't studied these yet?" with one tap each."""
    from services.syllabus_service import valid_chapter
    seen: dict = defaultdict(lambda: {"questions": 0, "skipped": 0, "max": 0.0})
    for pq in s["per_question"]:
        c = seen[(pq["subject"], pq["chapter"])]
        c["questions"] += 1
        c["skipped"] += pq["kind"] == "skipped" and pq.get("reason") != "not_studied"
        c["max"] += pq["max"]
    out = []
    for (subj, ch), c in seen.items():
        name = valid_chapter(subj, ch)
        if not name or c["skipped"] != c["questions"] or scope.status_now(subj, name):
            continue
        out.append({"subject": subj, "chapter": name, "questions": c["questions"], "max": _r(c["max"], 2)})
    return sorted(out, key=lambda c: (-c["max"], c["subject"], c["chapter"]))[:8]


# ── student progress ──────────────────────────────────────────────────────────

def _diagnose(c: dict) -> tuple[str, str]:
    if c["skip_pct"] >= 50:
        return "avoiding", "You skip most questions here. Revise the core concepts and practise easy questions until you can attempt them confidently."
    if c["mistake_pct"] >= 50:
        return "concept_gap", "You attempt but get most of them wrong. Re-read the theory (NCERT first), then solve chapter-wise PYQs and check each solution."
    if c["recurring"]:
        return "repeat_errors", "Mistakes keep repeating across tests. Keep an error log for this chapter and re-solve your wrong questions before the next test."
    if c["negative"] >= 4:
        return "guessing", "Negative marks are piling up here. Attempt only when you can eliminate at least two options."
    return "low_accuracy", "Accuracy is below target. Do one timed mixed practice set from this chapter every week."


def _chapter_view(mine: list[dict]) -> tuple[list[dict], list[dict], list[dict], int, int]:
    """Chapters across one student's tests → (chapters, weak, strong, untagged_questions, total_questions)."""
    # Chapter aggregation across all tests
    agg: dict[tuple[str, str], dict] = defaultdict(_blank_bucket)
    per_test: dict[tuple[str, str], list[dict]] = defaultdict(list)
    per_test_ids: dict[tuple[str, str], list[str]] = defaultdict(list)
    for s in mine:
        for k, b in s["chapters"].items():
            a = agg[k]
            for f in ("questions", "attempted", "correct", "partial", "wrong", "skipped", "time_sec"):
                a[f] += b[f]
            for f in ("score", "max", "negative"):
                a[f] += b[f]
            per_test[k].append(b)
            per_test_ids[k].append(s["attempt_id"])

    chapters = []
    untagged_q = 0
    total_q = 0
    for (subj, ch), a in agg.items():
        total_q += a["questions"]
        if ch == UNTAGGED:
            untagged_q += a["questions"]
            continue
        f = _finish(a)
        tests = per_test[(subj, ch)]
        with_mistakes = sum(1 for b in tests if b["wrong"] > 0)
        recurring = with_mistakes >= 2 and with_mistakes / len(tests) >= 0.5
        recent = tests[-RECENT_WINDOW:]
        earlier = tests[:-RECENT_WINDOW]
        def acc(bs):
            att = sum(b["attempted"] for b in bs)
            return _pct(sum(b["correct"] for b in bs), att) if att else None
        recent_acc, earlier_acc = acc(recent), acc(earlier)
        if earlier_acc is None or recent_acc is None:
            ch_trend = "too_early"
        elif recent_acc - earlier_acc >= 15:
            ch_trend = "improving"
        elif earlier_acc - recent_acc >= 15:
            ch_trend = "worsening"
        else:
            ch_trend = "steady"
        c = {
            "subject": subj, "chapter": ch, **f,
            "tests_appeared": len(tests),
            "tests_with_mistakes": with_mistakes,
            "recurring": recurring,
            "recent_accuracy": recent_acc,
            "trend": ch_trend,
            # one cell per test the chapter appeared in → powers the chapter × test grid
            "history": [
                {"attempt_id": aid, "questions": b["questions"], "correct": b["correct"], "partial": b["partial"],
                 "wrong": b["wrong"], "skipped": b["skipped"], "score": b["score"], "max": b["max"]}
                for aid, b in zip(per_test_ids[(subj, ch)], tests)
            ],
        }
        # weakness: share of marks dropped, weighted by how much evidence we have
        loss_share = (c["marks_lost"] / c["max"]) if c["max"] else 0
        c["weakness_score"] = _r(100 * loss_share * math.sqrt(min(c["questions"], 12) / 12) * (1.25 if recurring else 1.0), 1)
        chapters.append(c)

    chapters.sort(key=lambda c: (-c["weakness_score"], c["subject"], c["chapter"]))
    weak = [
        c for c in chapters
        if c["questions"] >= 2 and (c["mistake_pct"] >= 40 or c["skip_pct"] >= 50 or c["score_pct"] < 50)
    ][:8]
    for c in weak:
        c["diagnosis"], c["advice"] = _diagnose(c)
    strong = sorted(
        (c for c in chapters if c["questions"] >= 3 and c["score_pct"] >= 75),
        key=lambda c: -c["score_pct"],
    )[:6]

    return chapters, weak, strong, untagged_q, total_q


# ── "why my score is stuck": reasons and top leaks ───────────────────────────

RECENT_TAGGED = 3      # "your last 3 tagged tests" vs the ones before


def _n(x: float) -> str:
    """12.0 → '12', 12.5 → '12.5' (for sentences)."""
    return str(int(x)) if float(x).is_integer() else str(x)


def _change(earlier: float, recent: float) -> Optional[str]:
    """better / worse / same for marks lost per test; small moves (< 2 marks or < 20 %) are 'same'."""
    if abs(recent - earlier) < 2:
        return "same"
    if recent <= earlier * 0.8:
        return "better"
    if recent >= earlier * 1.25:
        return "worse"
    return "same"


def _reason_summary(mine: list[dict], cohorts=None) -> dict:
    """
    Student-tagged reasons on wrong, partly right and skipped questions across these tests.

    rows      one per reason: questions, marks lost, subjects, top chapters, change over time
    groups    Knowledge gaps / Exam pressure / Silly mistakes (error_reasons.GROUPS): share, per test, change
    per_test  marks lost per group in each test with at least one tag (for the chart), plus tagging coverage
    insights  short facts worked out from the counts (no AI)
    Averages and changes use only tests where the student tagged something, so an untagged test
    does not look like "no mistakes".
    """
    from services.error_reasons import REASONS, REASON_ACTIONS, GROUPS, GROUP_OF, labels
    rows: dict[str, dict] = {}
    tagged = untagged = 0
    per_test = []
    for s in mine:
        t_tagged = t_untagged = 0
        t_groups = {g["key"]: 0.0 for g in GROUPS}
        t_reasons: dict[str, float] = defaultdict(float)
        for pq in s["per_question"]:
            if pq["kind"] not in ("wrong", "partial", "skipped"):
                continue
            r = pq.get("reason")
            if r not in REASONS:
                untagged += 1
                t_untagged += 1
                continue
            tagged += 1
            t_tagged += 1
            lost = pq["max"] - pq["marks"]
            row = rows.setdefault(r, {"reason": r, "label": REASONS[r], "group": GROUP_OF.get(r), "questions": 0,
                                      "wrong": 0, "skipped": 0, "marks_lost": 0.0, "subjects": defaultdict(int),
                                      "subject_marks": defaultdict(float), "chapters": defaultdict(int), "tests": set()})
            row["questions"] += 1
            row["skipped" if pq["kind"] == "skipped" else "wrong"] += 1
            row["marks_lost"] += lost
            row["subjects"][pq["subject"]] += 1
            row["subject_marks"][pq["subject"]] += lost
            if pq.get("chapter") and pq["chapter"] != UNTAGGED:
                row["chapters"][(pq["subject"], pq["chapter"])] += 1
            row["tests"].add(s["attempt_id"])
            t_groups[GROUP_OF.get(r, "pressure")] += lost
            t_reasons[r] += lost
        if t_tagged or t_untagged:
            per_test.append({
                "attempt_id": s["attempt_id"], "date": s["date"],
                "quiz_title": cohorts.quiz_title(s["quiz_id"]) if cohorts else None,
                "tagged": t_tagged, "untagged": t_untagged,
                "groups": {k: _r(v, 1) for k, v in t_groups.items()}, "_reasons": dict(t_reasons),
            })

    tagged_tests = [t for t in per_test if t["tagged"]]
    n_tagged = len(tagged_tests)
    recent = tagged_tests[-RECENT_TAGGED:] if n_tagged > RECENT_TAGGED else []
    earlier = tagged_tests[:-RECENT_TAGGED] if recent else []

    def avg(tests, pick):
        return sum(pick(t) for t in tests) / len(tests) if tests else 0.0

    def change_block(pick):
        if not recent:
            return None
        e, r = avg(earlier, pick), avg(recent, pick)
        return {"earlier_per_test": _r(e, 1), "recent_per_test": _r(r, 1), "earlier_tests": len(earlier),
                "recent_tests": len(recent), "label": _change(e, r)}

    total_lost = sum(r["marks_lost"] for r in rows.values())
    out = sorted(rows.values(), key=lambda x: (-x["marks_lost"], -x["questions"]))
    for row in out:
        key = row["reason"]
        row["per_test"] = _r(row["marks_lost"] / n_tagged, 1) if n_tagged else 0.0
        row["action"] = REASON_ACTIONS.get(key)
        row["share_pct"] = _pct(row["marks_lost"], total_lost)
        row["tests"] = len(row["tests"])
        row["change"] = change_block(lambda t, k=key: t["_reasons"].get(k, 0.0))
        row["marks_lost"] = _r(row["marks_lost"], 1)
        row["subjects"] = dict(row["subjects"])
        row["subject_marks"] = {k: _r(v, 1) for k, v in row["subject_marks"].items()}
        row["top_chapters"] = [{"subject": sj, "chapter": ch, "questions": n}
                               for (sj, ch), n in sorted(row["chapters"].items(), key=lambda kv: (-kv[1], kv[0][1]))[:3]]
        del row["chapters"]

    groups = []
    for g in GROUPS:
        g_rows = [r for r in out if r["group"] == g["key"]]
        lost = sum(r["marks_lost"] for r in g_rows)
        groups.append({
            "key": g["key"], "label": g["label"], "fix": g["fix"],
            "reasons": [r for r in g["reasons"] if r != "guess"],
            "questions": sum(r["questions"] for r in g_rows), "marks_lost": _r(lost, 1),
            "share_pct": _pct(lost, total_lost), "per_test": _r(lost / n_tagged, 1) if n_tagged else 0.0,
            "change": change_block(lambda t, k=g["key"]: t["groups"][k]),
        })

    # facts worked out from the counts
    insights: list[dict] = []
    big = max(groups, key=lambda g: g["marks_lost"]) if total_lost > 0 else None
    if big and big["share_pct"] >= 40:
        insights.append({"kind": "main_group", "group": big["key"],
                         "text": f"{big['label']} cost you the most: {big['share_pct']}% of the marks you tagged "
                                 f"({_n(big['marks_lost'])} marks, about {_n(big['per_test'])} per test). {big['fix']}"})
    for g in groups:
        c = g["change"]
        if c and c["label"] in ("better", "worse") and g["questions"]:
            word = "down" if c["label"] == "better" else "up"
            insights.append({"kind": c["label"], "group": g["key"],
                             "text": f"{g['label']}: {word} from {_n(c['earlier_per_test'])} to {_n(c['recent_per_test'])} marks lost per test "
                                     f"in your last {c['recent_tests']} tagged tests."})
    if len(tagged_tests) >= RECENT_TAGGED:
        last = tagged_tests[-RECENT_TAGGED:]
        for row in out:
            if all(row["reason"] in t["_reasons"] for t in last):
                insights.append({"kind": "repeat", "reason": row["reason"],
                                 "text": f"'{row['label']}' came up in each of your last {RECENT_TAGGED} tagged tests."})
                break
    for row in out:
        if row["questions"] >= 3 and row["subjects"]:
            subj, n = max(row["subjects"].items(), key=lambda kv: kv[1])
            if len(row["subjects"]) > 1 and n / row["questions"] >= 0.6:
                insights.append({"kind": "subject", "reason": row["reason"], "subject": subj,
                                 "text": f"'{row['label']}' is mostly in {subj} ({n} of {row['questions']} questions)."})
                break
    if per_test:
        lt = per_test[-1]
        n_all = lt["tagged"] + lt["untagged"]
        if n_all >= 4 and lt["tagged"] < n_all / 2:
            insights.append({"kind": "coverage", "attempt_id": lt["attempt_id"],
                             "text": f"In your latest test you tagged {lt['tagged']} of {n_all} wrong or skipped questions. "
                                     f"Tag the rest on its result page for a truer picture."})
    for t in per_test:
        del t["_reasons"]
    return {"reasons": labels(), "rows": out, "tagged": tagged, "untagged": untagged, "groups": groups,
            "per_test": per_test, "tagged_tests": n_tagged, "insights": insights}


def _not_studied(cohorts, mine: list[dict]) -> dict:
    """
    Chapters the student marked "Chapter not studied yet", kept up to date test by test (oldest first):
    a test where any question of the chapter is tagged not_studied puts it on the list; a later test where
    the student got a question of that chapter right or partly right, or tagged it with another reason,
    takes it off ("studied now"). Wrong / skipped questions with no tag change nothing.
    """
    state: dict[tuple[str, str], dict] = {}
    for s in mine:
        title = cohorts.quiz_title(s["quiz_id"])
        per_ch: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for pq in s["per_question"]:
            if pq["chapter"] and pq["chapter"] != UNTAGGED:
                per_ch[(pq["subject"], pq["chapter"])].append(pq)
        for key, pqs in per_ch.items():
            marked = [pq for pq in pqs if pq.get("reason") == "not_studied"]
            if marked:
                prev = state.get(key)
                times = (prev["times_marked"] if prev and prev["status"] == "not_studied" else 0) + 1
                state[key] = {
                    "status": "not_studied", "subject": key[0], "chapter": key[1],
                    "questions": len(marked), "marks_lost": _r(sum(pq["max"] - pq["marks"] for pq in marked), 1),
                    "times_marked": times, "quiz_title": title, "attempt_id": s["attempt_id"], "date": s["date"],
                    "first_date": prev["first_date"] if prev and prev["status"] == "not_studied" else s["date"],
                }
                continue
            prev = state.get(key)
            if not prev or prev["status"] != "not_studied":
                continue
            good = [pq for pq in pqs if pq["kind"] in ("correct", "partial")]
            other_tag = any(pq.get("reason") and pq["reason"] != "not_studied" for pq in pqs)
            if good or other_tag:
                state[key] = {
                    "status": "studied", "subject": key[0], "chapter": key[1],
                    "since": prev["first_date"], "date": s["date"], "quiz_title": title, "attempt_id": s["attempt_id"],
                    "correct": len(good),
                }
    order = {n: i for i, n in enumerate(_subject_order({k[0] for k in state}))}
    open_ = sorted((v for v in state.values() if v["status"] == "not_studied"),
                   key=lambda v: (order.get(v["subject"], 99), -v["marks_lost"], v["chapter"]))
    done = sorted((v for v in state.values() if v["status"] == "studied"),
                  key=lambda v: v["date"] or datetime.min, reverse=True)
    return {"chapters": open_, "studied_now": done[:8]}


def _top_leaks(cohorts, mine: list[dict], weak: list[dict], limit: int = 3) -> list[dict]:
    """
    The places that cost the most marks in these tests, each backed by counts.
    Facts ("seen in your answers") and the student's own tags ("you marked")
    are kept apart; a question can count in more than one leak.
    """
    from services.error_reasons import REASONS, REASON_ACTIONS
    n_tests = len(mine)
    if not n_tests:
        return []

    def blank():
        return {"marks_lost": 0.0, "questions": 0, "tests": set(), "time_sec": 0, "subjects": defaultdict(float)}

    groups: dict[str, dict] = defaultdict(blank)
    for s in mine:
        diff = cohorts.question_difficulty(s["quiz_id"])
        for pq in s["per_question"]:
            if pq["kind"] == "correct":
                continue
            lost = pq["max"] - pq["marks"]
            keys = []
            d = diff.get(pq["question_id"], {})
            if d.get("level") == "easy" and (d.get("n") or 0) >= EASY_MIN_TAKERS:
                keys.append("easy")
            if pq["kind"] in ("wrong", "partial"):
                if 0 < pq["time"] < RUSHED_SEC:
                    keys.append("rushed")
                elif pq["time"] > SLOW_SEC:
                    keys.append("slow")
                if pq["marks"] < 0:
                    keys.append("negative")
            r = pq.get("reason")
            if r in REASONS:
                keys.append(f"reason:{r}:{pq['subject']}")
            for k in keys:
                g = groups[k]
                # negative marking counts only the minus part; others the full marks missed
                g["marks_lost"] += -pq["marks"] if k == "negative" else lost
                g["questions"] += 1
                g["tests"].add(s["attempt_id"])
                g["time_sec"] += pq["time"]
                g["subjects"][pq["subject"]] += -pq["marks"] if k == "negative" else lost

    def tests_txt(n):
        return f"{n} test{'s' if n != 1 else ''}"

    def top_subject(g):
        return max(g["subjects"].items(), key=lambda kv: kv[1])[0] if g["subjects"] else None

    cands = []
    for k, g in groups.items():
        if g["questions"] < 2 or g["marks_lost"] <= 0:
            continue
        nq, nt = g["questions"], len(g["tests"])
        base = {"marks_lost": _r(g["marks_lost"], 1), "questions": nq, "tests": nt,
                "per_test": _r(g["marks_lost"] / n_tests, 1), "subject": top_subject(g)}
        if k == "easy":
            cands.append({**base, "kind": "easy", "source": "observed", "title": "Easy questions dropped",
                          "detail": f"{nq} questions that at least {int(EASY_P * 100)}% of the batch got right, in {tests_txt(nt)}.",
                          "action": "Slow down on questions that look easy and re-check before moving on."})
        elif k == "rushed":
            cands.append({**base, "kind": "rushed", "source": "observed", "title": "Rushed answers",
                          "detail": f"{nq} wrong answers given in under {RUSHED_SEC} s, in {tests_txt(nt)}.",
                          "action": "Read the whole question and every option before you choose."})
        elif k == "slow":
            cands.append({**base, "kind": "slow", "source": "observed", "title": "Stuck and still wrong",
                          "detail": f"{nq} questions took over {SLOW_SEC // 60} min and were still wrong ({g['time_sec'] // 60} min in total), in {tests_txt(nt)}.",
                          "action": "If you are stuck after 3 minutes, mark it and move on; come back at the end."})
        elif k == "negative":
            cands.append({**base, "kind": "negative", "source": "observed", "title": "Negative marking",
                          "detail": f"Minus marks on {nq} wrong answers, in {tests_txt(nt)}.",
                          "action": "Attempt only when you can rule out at least two options."})
        elif k.startswith("reason:"):
            _, r, subj = k.split(":", 2)
            cands.append({**base, "kind": "reason", "reason": r, "subject": subj, "source": "you_marked",
                          "title": f"{REASONS[r]} in {subj}",
                          "detail": f"You marked {nq} wrong or skipped questions in {subj} as '{REASONS[r]}', in {tests_txt(nt)}.",
                          "action": REASON_ACTIONS[r]})
    c = next((w for w in weak if w["chapter"] != UNTAGGED), None)
    if c is not None:
        if c.get("marks_lost", 0) > 0:
            cands.append({"kind": "chapter", "source": "observed", "title": f"{c['chapter']} ({c['subject']})",
                          "subject": c["subject"], "chapter": c["chapter"],
                          "marks_lost": _r(c["marks_lost"], 1), "questions": c.get("wrong", 0) + c.get("skipped", 0) + c.get("partial", 0),
                          "tests": c["tests_appeared"], "per_test": _r(c["marks_lost"] / n_tests, 1),
                          "detail": f"Your weakest chapter: {c['mistake_pct']}% wrong, {c['skip_pct']}% skipped in {tests_txt(c['tests_appeared'])}.",
                          "action": c["advice"]})

    # Only the biggest student-tagged reason, so the card is not three tags in a row
    cands.sort(key=lambda x: (-x["marks_lost"], -x["questions"]))
    out, seen_reason = [], False
    for c in cands:
        if c["kind"] == "reason":
            if seen_reason:
                continue
            seen_reason = True
        out.append(c)
        if len(out) == limit:
            break
    return out


def _student_view(cohorts: Cohorts, student_id: str, target: Optional[float] = None,
                  attempt_ids: Optional[set] = None, full_paper: bool = True,
                  scope=None, solved: Optional[set] = None) -> dict:
    from services import study_coach as sc
    from services import syllabus_service as sy
    scope = scope or sy.EMPTY_SCOPE
    mine = sorted(
        (s for s in cohorts.by_attempt.values()
         if s["student_id"] == student_id and (attempt_ids is None or s["attempt_id"] in attempt_ids)),
        key=lambda s: s["date"] or datetime.min,
    )
    # Questions from chapters the student had not started on the test date (or tagged "not studied")
    # are kept out of weak chapters, leaks, question types and easy-question mistakes.
    sy.apply_scope(mine, scope)
    mine_in = [sy.in_view(s) for s in mine]
    in_by_id = {s["attempt_id"]: s for s in mine_in}

    timeline = []
    for s in mine:
        st = cohorts.standing(s)
        sp = sy.split(s)
        s_in = in_by_id[s["attempt_id"]]
        timeline.append({
            "attempt_id": s["attempt_id"],
            "quiz_id": s["quiz_id"],
            "quiz_title": cohorts.quiz_title(s["quiz_id"]),
            "date": s["date"],
            "score": s["score"],
            "total_marks": s["total_marks"],
            "score_pct": s["score_pct"],
            "accuracy": s["totals"]["accuracy"],
            "negative_marks": s["totals"]["negative"],
            "score_300": scale_to_300(s["score"], s["total_marks"]),
            "estimated_jee_percentile": estimate_percentile(scale_to_300(s["score"], s["total_marks"])) if full_paper else None,
            "rank": st["rank"],
            "participants": st["participants"],
            "percentile": st["percentile"],
            "subjects": {k: {"score_pct": v["score_pct"], "accuracy": v["accuracy"], "rank": st["subjects"][k]["rank"],
                             "syllabus_score_pct": (s_in["subjects"].get(k) or {}).get("score_pct")}
                         for k, v in s["subjects"].items()},
            "percentile_reliable": (st["participants"] or 0) >= RELIABLE_BATCH,
            "syllabus": {"score": sp["on_syllabus"]["score"], "max": sp["on_syllabus"]["max"],
                         "score_pct": sp["on_syllabus"]["score_pct"], "accuracy": sp["on_syllabus"]["accuracy"],
                         "coverage_pct": sp["coverage_pct"], "outside_max": sp["outside"]["max"],
                         "outside_net": sp["outside"]["net"], "outside_questions": sp["outside"]["questions"]},
        })

    # Percentile normalises for paper difficulty, but is meaningless in tiny batches.
    # Use it only for tests with a meaningful cohort; fall back to score % otherwise.
    big = [t for t in timeline if (t["participants"] or 0) >= 5]
    if len(big) >= 2:
        overall_trend = {**_trend([t["percentile"] for t in big]), "metric": "percentile"}
    else:
        overall_trend = {**_trend([t["score_pct"] for t in timeline]), "metric": "score_pct"}

    subj_names = _subject_order({k for t in timeline for k in t["subjects"]})
    subject_trends = []
    for name in subj_names:
        series = [t["subjects"][name]["score_pct"] for t in timeline if name in t["subjects"]]
        syl = [t["subjects"][name]["syllabus_score_pct"] for t in timeline
               if name in t["subjects"] and t["subjects"][name]["syllabus_score_pct"] is not None]
        subject_trends.append({
            "subject": name,
            "series": [{"attempt_id": t["attempt_id"], "score_pct": t["subjects"][name]["score_pct"], "accuracy": t["subjects"][name]["accuracy"],
                        "syllabus_score_pct": t["subjects"][name]["syllabus_score_pct"]} for t in timeline if name in t["subjects"]],
            "average_score_pct": _r(sum(series) / len(series)) if series else 0.0,
            "average_syllabus_score_pct": _r(sum(syl) / len(syl)) if syl else None,
            "trend": _trend(series),
        })

    chapters, weak, strong, untagged_q, total_q = _chapter_view(mine_in)

    # Question-type and habit insights
    qt_agg: dict[str, dict] = defaultdict(_blank_bucket)
    for s in mine_in:
        for k, b in s["question_types"].items():
            a = qt_agg[k]
            for f in ("questions", "attempted", "correct", "partial", "wrong", "skipped", "time_sec"):
                a[f] += b[f]
            for f in ("score", "max", "negative"):
                a[f] += b[f]
    question_types = [{"question_type": k, **_finish(v)} for k, v in qt_agg.items()]

    insights = []
    if timeline:
        avg_neg = sum(t["negative_marks"] for t in timeline) / len(timeline)
        if avg_neg >= 8:
            insights.append({"kind": "negative_marking", "text": f"You lose about {avg_neg:.0f} marks per test to negative marking. Skipping questions you can only guess on could raise your score right away."})
        if overall_trend["label"] == "improving":
            insights.append({"kind": "trend", "text": "Your recent tests are trending upward. Keep the same revision routine."})
        elif overall_trend["label"] == "declining":
            insights.append({"kind": "trend", "text": "Your recent tests are trending down. Review the weak chapters below before the next full syllabus test."})
        # with a syllabus map, compare subjects only on the chapters studied (unstudied chapters are not a weakness)
        avg_key = "average_syllabus_score_pct" if scope.is_set else "average_score_pct"
        st_sorted = sorted((s for s in subject_trends if s["subject"] != OTHER_SUBJECT and s[avg_key] is not None), key=lambda s: s[avg_key])
        if len(st_sorted) >= 2 and st_sorted[-1][avg_key] - st_sorted[0][avg_key] >= 15:
            on = " on the chapters you have studied" if scope.is_set else ""
            insights.append({"kind": "subject_gap", "text": f"{st_sorted[0]['subject']} is your weakest subject{on} (avg {st_sorted[0][avg_key]}% vs {st_sorted[-1][avg_key]}% in {st_sorted[-1]['subject']}). Give it more of your study time."})
        num = qt_agg.get("numerical")
        if num and num["attempted"] >= 4:
            nf = _finish(num)
            if nf["accuracy"] < 50:
                insights.append({"kind": "numerical", "text": f"Numerical-answer accuracy is only {nf['accuracy']}%. Practise calculation-heavy questions without options."})
        if total_q and untagged_q / total_q > 0.3:
            insights.append({"kind": "untagged", "text": "Many questions in your tests have no chapter tag yet, so chapter analysis is incomplete. Ask your admin to tag chapters."})

    study_plan = [
        {
            "priority": i + 1,
            "subject": c["subject"],
            "chapter": c["chapter"],
            "why": f"{c['mistake_pct']}% wrong, {c['skip_pct']}% skipped across {c['tests_appeared']} test{'s' if c['tests_appeared'] != 1 else ''} ({c['marks_lost']} marks lost)",
            "action": c["advice"],
        }
        for i, c in enumerate(weak[:5])
    ]

    # ── Time strategy across tests ─────────────────────────────────────────────
    ts = {"slow_wrong": 0, "rushed_wrong": 0, "marks_lost_slow_wrong": 0.0, "marks_lost_rushed_wrong": 0.0}
    subj_time = defaultdict(lambda: {"mine": 0, "mine_q": 0, "topper": 0, "topper_q": 0})
    diff_agg = {lvl: _blank_bucket() for lvl in ("easy", "medium", "hard", "unrated")}
    easy_lost_by_test = []
    for s in mine:
        t = _time_strategy(cohorts, s)
        ts["slow_wrong"] += len(t["slow_wrong"])
        ts["rushed_wrong"] += len(t["rushed_wrong"])
        ts["marks_lost_slow_wrong"] += t["marks_lost_slow_wrong"]
        ts["marks_lost_rushed_wrong"] += t["marks_lost_rushed_wrong"]
        for x in t["subjects"]:
            st_ = subj_time[x["subject"]]
            st_["mine"] += x["my_time_sec"]
            st_["topper"] += x["topper_time_sec"]
            st_["mine_q"] += x["questions"]
            st_["topper_q"] += x["questions"]
        d = _difficulty_breakdown(cohorts, in_by_id[s["attempt_id"]])
        for lvl, b in d["levels"].items():
            a = diff_agg[lvl]
            for f in ("questions", "attempted", "correct", "partial", "wrong", "skipped", "time_sec"):
                a[f] += b[f]
            for f in ("score", "max", "negative"):
                a[f] += b[f]
        easy_lost_by_test.append({"attempt_id": s["attempt_id"], "easy_marks_lost": d["easy_marks_lost"], "rated": d["rated"]})
    time_strategy = {
        **{k: (_r(v, 1) if isinstance(v, float) else v) for k, v in ts.items()},
        "slow_threshold_sec": SLOW_SEC,
        "rushed_threshold_sec": RUSHED_SEC,
        "subjects": [
            {
                "subject": k,
                "my_sec_per_q": _r(v["mine"] / v["mine_q"], 0) if v["mine_q"] else 0,
                "topper_sec_per_q": _r(v["topper"] / v["topper_q"], 0) if v["topper_q"] else 0,
            }
            for k, v in sorted(subj_time.items(), key=lambda kv: _subject_order([kv[0]])[0])
        ],
    }
    difficulty = {
        "levels": {k: _finish(v) for k, v in diff_agg.items()},
        "by_test": easy_lost_by_test,
        "thresholds": {"easy_at_least_pct": int(EASY_P * 100), "hard_below_pct": int(HARD_P * 100), "min_cohort": MIN_RATED_COHORT},
    }
    easy_lost = difficulty["levels"]["easy"]["marks_lost"]
    if easy_lost > 0 and difficulty["levels"]["easy"]["questions"] >= 3:
        insights.insert(0, {"kind": "easy_mistakes", "text": f"You lost {easy_lost:g} marks on easy questions (ones at least {int(EASY_P * 100)}% of the batch got right). These are the quickest marks to win back: slow down and re-check them."})
    if ts["rushed_wrong"] >= 3:
        insights.append({"kind": "rushed", "text": f"{ts['rushed_wrong']} questions answered in under {RUSHED_SEC} s were wrong (−{_r(ts['marks_lost_rushed_wrong'], 1):g} marks). Read the full question before choosing."})
    if ts["slow_wrong"] >= 3:
        insights.append({"kind": "slow", "text": f"{ts['slow_wrong']} questions took over {SLOW_SEC // 60} min and were still wrong. Skip and come back if you are stuck after 2–3 min."})

    # ── Target tracker ─────────────────────────────────────────────────────────
    target_block = None
    if timeline and full_paper:
        last3 = timeline[-3:]
        avg300 = sum(t["score_300"] or 0 for t in last3) / len(last3)
        subj_avg = {}
        for name in subj_names:
            vals = [t["subjects"][name]["score_pct"] for t in last3 if name in t["subjects"]]
            if vals and name != OTHER_SUBJECT:
                subj_avg[name] = sum(vals) / len(vals)
        target_block = {
            "target_marks": target,
            "target_percentile": estimate_percentile(target) if target else None,
            "last_300": timeline[-1]["score_300"],
            "best_300": max(t["score_300"] or 0 for t in timeline),
            "recent_avg_300": _r(avg300, 1),
            "estimated_percentile_recent": estimate_percentile(avg300),
            "gap": _r(target - avg300, 1) if target else None,
            "subjects": [
                {"subject": k, "recent_avg_100": _r(v, 1), "target_100": _r(target / 3, 1) if target else None,
                 "gap": _r(target / 3 - v, 1) if target else None}
                for k, v in subj_avg.items()
            ],
            "hints": [{"percentile": p, "marks": marks_for_percentile(p)} for p in (90, 95, 98, 99)],
            "note": SOURCE_NOTE,
        }
        if target and target_block["subjects"]:
            worst = max(target_block["subjects"], key=lambda x: x["gap"])
            target_block["biggest_gap_subject"] = worst["subject"]

    best = max(timeline, key=lambda t: t["score_pct"]) if timeline else None

    # ── syllabus split, attempt strategy, mistake loop, next steps ─────────────
    outside: dict = defaultdict(lambda: {"questions": 0, "max": 0.0, "attempted": 0, "net": 0.0, "tests": set()})
    for s in mine:
        for pq in s["per_question"]:
            if pq.get("scope") == "out":
                o = outside[(pq["subject"], pq["chapter"])]
                o["questions"] += 1
                o["max"] += pq["max"]
                o["attempted"] += pq["kind"] != "skipped"
                o["net"] += pq["marks"]
                o["tests"].add(s["attempt_id"])
    syl_vals = [t["syllabus"] for t in timeline]
    syllabus = {
        "is_set": scope.is_set,
        "average_score_pct": _r(sum(v["score_pct"] for v in syl_vals) / len(syl_vals)) if syl_vals else 0.0,
        "average_coverage_pct": _r(sum(v["coverage_pct"] for v in syl_vals) / len(syl_vals)) if syl_vals else 0.0,
        "outside_marks_per_test": _r(sum(v["outside_max"] for v in syl_vals) / len(syl_vals), 1) if syl_vals else 0.0,
        "outside_net": _r(sum(v["outside_net"] for v in syl_vals), 2),
        "outside_chapters": sorted(
            ({"subject": k[0], "chapter": k[1], "questions": v["questions"], "max": _r(v["max"], 2),
              "attempted": v["attempted"], "net": _r(v["net"], 2), "tests": len(v["tests"]),
              "status": scope.status_now(k[0], k[1])} for k, v in outside.items()),
            key=lambda c: -c["max"])[:20],
    }
    strategy = sc.attempt_strategy(mine, cohorts, scope)
    loop = sc.mistake_loop(mine, solved or set(), lambda s: cohorts.quiz_title(s["quiz_id"]))
    small = [t for t in timeline if not t["percentile_reliable"]]
    return {
        "syllabus": syllabus,
        "attempt_strategy": strategy,
        "mistake_loop": loop,
        "next_steps": sc.next_steps(loop, weak, strategy, scope),
        "batch": {"reliable_from": RELIABLE_BATCH, "small_batch_tests": len(small),
                  "max_participants": max((t["participants"] or 0) for t in timeline) if timeline else 0},
        "leaks": _top_leaks(cohorts, mine_in, weak),
        "error_reasons": _reason_summary(mine, cohorts),
        "not_studied": _not_studied(cohorts, mine),
        "time_strategy": time_strategy,
        "difficulty": difficulty,
        "target": target_block,
        "student_id": student_id,
        "tests_taken": len(timeline),
        "summary": {
            "average_score_pct": _r(sum(t["score_pct"] for t in timeline) / len(timeline)) if timeline else 0.0,
            "average_percentile": _r(sum(t["percentile"] or 0 for t in timeline) / len(timeline), 2) if timeline else None,
            "best": {"quiz_title": best["quiz_title"], "score_pct": best["score_pct"], "attempt_id": best["attempt_id"]} if best else None,
            "last": timeline[-1] if timeline else None,
            "trend": overall_trend,
        },
        "timeline": timeline,
        "subject_trends": subject_trends,
        "chapters": chapters,
        "weak_chapters": weak,
        "strong_chapters": strong,
        "question_types": question_types,
        "insights": insights,
        "study_plan": study_plan,
        "untagged_share_pct": _pct(untagged_q, total_q),
    }


LAST_CHOICES = (5, 10, 20)


async def student_progress(db: AsyncSession, student_id: str, last: Optional[int] = None,
                           category: Optional[str] = None) -> dict:
    """One student's progress for ONE test category (see PROGRESS_CATEGORIES);
    last=5/10/20 limits every panel to their latest N submitted tests of that category.
    category=None picks JEE Main when the student has written one, else the category of their latest test."""
    all_rows = (await db.execute(
        select(Attempt.id, QuizSession.quiz_id, Quiz.category)
        .join(QuizSession, Attempt.session_id == QuizSession.id)
        .join(Quiz, Quiz.id == QuizSession.quiz_id)
        .where(Attempt.student_id == student_id, Attempt.status.in_(DONE))
        .order_by(func.coalesce(Attempt.submitted_at, Attempt.started_at).desc(), Attempt.id.desc())
    )).all()
    cat_of = lambda r: r.category if r.category in dict(PROGRESS_CATEGORIES) else FULL_PAPER_CATEGORY
    counts = defaultdict(int)
    for r in all_rows:
        counts[cat_of(r)] += 1
    if category == "all":            # every test (used by weak-chapter practice)
        rows = list(all_rows)
    else:
        if category not in dict(PROGRESS_CATEGORIES):
            category = FULL_PAPER_CATEGORY if counts[FULL_PAPER_CATEGORY] or not all_rows else cat_of(all_rows[0])
        rows = [r for r in all_rows if cat_of(r) == category]
    total = len(rows)
    attempt_ids = None
    if last and last > 0 and total > last:
        rows = rows[:last]
        attempt_ids = {r.id for r in rows}
    quiz_ids = [r.quiz_id for r in rows]
    from services.stats_store import load_cohorts
    cohorts = await load_cohorts(db, quiz_ids, student_id=student_id)
    from services.study_coach import solved_in_notebook
    from services.syllabus_service import load_scope
    view = _student_view(cohorts, student_id, await _target_of(db, student_id), attempt_ids,
                         full_paper=(category == FULL_PAPER_CATEGORY),
                         scope=await load_scope(db, student_id), solved=await solved_in_notebook(db, student_id))
    view["category"] = category
    view["categories"] = [{"id": k, "label": lbl, "tests": counts[k]} for k, lbl in PROGRESS_CATEGORIES]
    view["range"] = {"last": last if attempt_ids is not None else None, "tests_total": total, "choices": list(LAST_CHOICES)}
    user = (await db.execute(select(User.id, User.name, User.email).where(User.id == student_id))).first()
    view["student"] = {"id": user.id, "name": user.name, "email": user.email} if user else {"id": student_id}
    return view


# ── batch (admin) ─────────────────────────────────────────────────────────────

def _student_row(cohorts, sid: str, atts: list[dict]) -> dict:
    """One line of the admin student list (same numbers as the student's own progress page)."""
    atts = sorted(atts, key=lambda s: s["date"] or datetime.min)
    timeline = []
    for s in atts:
        rank, perc, n = cohorts.ranks(s["quiz_id"])[s["attempt_id"]]
        timeline.append({"score_pct": s["score_pct"], "percentile": perc, "rank": rank, "participants": n, "date": s["date"]})
    big = [t for t in timeline if (t["participants"] or 0) >= 5]
    trend = _trend([t["percentile"] for t in big]) if len(big) >= 2 else _trend([t["score_pct"] for t in timeline])
    u = cohorts.data["users"].get(sid, {})
    last = timeline[-1] if timeline else {}
    return {
        "student_id": sid,
        "name": u.get("name") or "Student",
        "email": u.get("email"),
        "tests_taken": len(timeline),
        "average_score_pct": _r(sum(t["score_pct"] for t in timeline) / len(timeline)) if timeline else 0.0,
        "last_score_pct": last.get("score_pct"),
        "last_percentile": last.get("percentile"),
        "last_rank": last.get("rank"),
        "last_date": last.get("date"),
        "trend": trend["label"],
        "top_weak_chapter": None,   # filled in per page (needs this student's chapter data)
        "_weak_done": False,
        "spark": [t["score_pct"] for t in timeline[-8:]],
    }


async def _batch_base(db: AsyncSession) -> dict:
    """Everything on the batch page, from saved rows. Cached for a short while (admins only)."""
    import time as _time
    from services.stats_store import load_cohorts, _BATCH_CACHE, BATCH_CACHE_SEC
    hit = _BATCH_CACHE.get("base")
    if hit and _time.time() - hit[0] < BATCH_CACHE_SEC:
        return hit[1]
    cohorts = await load_cohorts(db, None, need_quiz_stats=True)

    # Per-test averages, chronological by first submission
    tests = []
    for quiz_id, cohort in cohorts.by_quiz.items():
        dates = [c["date"] for c in cohort if c["date"]]
        pcts = [c["score_pct"] for c in cohort]
        subj = defaultdict(list)
        for c in cohort:
            for k, v in c["subjects"].items():
                subj[k].append(v["score_pct"])
        tests.append({
            "quiz_id": quiz_id,
            "quiz_title": cohorts.quiz_title(quiz_id),
            "date": min(dates) if dates else None,
            "participants": len(cohort),
            "average_score_pct": _r(sum(pcts) / len(pcts)) if pcts else 0.0,
            "topper_score_pct": _r(max(pcts)) if pcts else 0.0,
            "subjects": {k: _r(sum(v) / len(v)) for k, v in subj.items()},
        })
    tests.sort(key=lambda t: t["date"] or datetime.min)

    # Chapters across the whole batch: totals from each test's saved numbers ...
    agg: dict[tuple[str, str], dict] = defaultdict(_blank_bucket)
    tests_per_chapter: dict[tuple[str, str], set] = defaultdict(set)
    for quiz_id, qs_ in cohorts._qstats.items():
        for k, b in qs_["chapters"].items():
            a = agg[k]
            for f in ("questions", "attempted", "correct", "partial", "wrong", "skipped", "time_sec", "score", "max", "negative"):
                a[f] += b[f]
            tests_per_chapter[k].add(quiz_id)
    # ... and who is struggling: wrong / attempted per student per chapter, read straight from the saved JSON
    from services.stats_store import chapter_wrong_attempted
    per_student = await chapter_wrong_attempted(db)
    by_student: dict[str, list[dict]] = defaultdict(list)
    for s in cohorts.by_attempt.values():
        by_student[s["student_id"]].append(s)

    chapters = []
    for (subj, ch), a in agg.items():
        if ch == UNTAGGED:
            continue
        f = _finish(a)
        students = per_student[(subj, ch)]
        struggling = [sid for sid, (w, att) in students.items() if att >= 2 and w / att >= 0.5]
        chapters.append({
            "subject": subj, "chapter": ch, **f,
            "students": len(students),
            "students_struggling": len(struggling),
            "struggling_pct": _pct(len(struggling), len(students)),
            "tests": len(tests_per_chapter[(subj, ch)]),
        })
    chapters.sort(key=lambda c: (-(c["mistake_pct"] + c["skip_pct"] / 2), c["subject"], c["chapter"]))

    students = [_student_row(cohorts, sid, atts) for sid, atts in by_student.items()]
    students.sort(key=lambda s: (-(s["average_score_pct"] or 0), s["name"]))

    total_q = sum(a["questions"] for a in agg.values())
    untagged = sum(a["questions"] for (s_, ch), a in agg.items() if ch == UNTAGGED)
    base = {
        "students": students,
        "tests": tests,
        "chapters": chapters,
        "trend_counts": {
            lbl: sum(1 for s in students if s["trend"] == lbl)
            for lbl in ("improving", "steady", "declining", "not_enough_data")
        },
        "untagged_share_pct": _pct(untagged, total_q),
    }
    _BATCH_CACHE["base"] = (_time.time(), base)
    return base


async def _fill_weak_chapters(db: AsyncSession, rows: list[dict]) -> None:
    """Weakest chapter for the students on one page (reads only their saved rows)."""
    todo = [r for r in rows if not r.get("_weak_done")]
    if not todo:
        return
    from services.stats_store import saved_attempts_for
    by_student = await saved_attempts_for(db, [r["student_id"] for r in todo])
    for r in todo:
        _, weak, _, _, _ = _chapter_view(by_student.get(r["student_id"], []))
        r["top_weak_chapter"] = weak[0]["chapter"] if weak else None
        r["_weak_done"] = True


def _public(rows: list[dict]) -> list[dict]:
    return [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]


def _page_students(students: list[dict], page: int, per_page: int, search: str = "", trend: str = "") -> dict:
    q = (search or "").strip().lower()
    rows = [s for s in students
            if (not q or q in (s["name"] or "").lower() or q in (s["email"] or "").lower())
            and (not trend or s["trend"] == trend)]
    per_page = max(1, min(int(per_page or 50), 200))
    pages = max(1, math.ceil(len(rows) / per_page))
    page = max(1, min(int(page or 1), pages))
    return {"students": rows[(page - 1) * per_page: page * per_page], "page": page, "pages": pages, "per_page": per_page, "total": len(rows)}


async def batch_insights(db: AsyncSession, page: int = 1, per_page: int = 50, search: str = "", trend: str = "") -> dict:
    base = await _batch_base(db)
    paged = _page_students(base["students"], page, per_page, search, trend)
    await _fill_weak_chapters(db, paged["students"])
    paged["students"] = _public(paged["students"])
    return {
        **{k: v for k, v in base.items() if k != "students"},
        "student_count": len(base["students"]),
        **paged,
    }


async def students_page(db: AsyncSession, page: int = 1, per_page: int = 50, search: str = "", trend: str = "") -> dict:
    base = await _batch_base(db)
    paged = _page_students(base["students"], page, per_page, search, trend)
    await _fill_weak_chapters(db, paged["students"])
    paged["students"] = _public(paged["students"])
    return {**paged, "trend_counts": base["trend_counts"],
            "student_count": len(base["students"])}
