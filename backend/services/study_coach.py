"""
What a student should do before the next test, built from their own answers (rules + counts, no AI).

  attempt_strategy — is attempting worth it for each subject × question type at THIS student's accuracy
                     (expected marks per attempt vs the paper's marking), blanks left on questions with no
                     negative marks, time spent on questions finally skipped, safe marks left in finished
                     chapters, and which subject gives marks fastest (paper order)
  mistake_loop     — did last test's mistakes repeat? Every wrong answer from a studied chapter stays
                     "open" until it is re-solved in the Mistake Notebook AND the chapter is not wrong again
                     in the next 2 tests it appears in; repeat rate per test
  next_steps       — at most 3 things: one repeat mistake, one studied chapter that leaks marks, one rule
  suggest_reason   — a likely "why" tag for an untagged wrong / skipped question (the student confirms it)

All inputs are the full per-attempt summaries of progress_service with the syllabus scope applied
(services/syllabus_service.py); questions outside the syllabus never count as mistakes here.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.all_models import MistakeItem, MistakeReview

UNTAGGED = "Untagged"
RECENT_TESTS = 10          # attempt strategy looks at the latest 10 tests
MIN_ATTEMPTS = 5           # fewer attempts of a type → no verdict yet
SINK_SEC = 60              # a skipped question that took this long counts as time spent for nothing
SLOW_SEC = 240             # wrong after more than 4 minutes
RUSHED_SEC = 20
EASY_MIN_TAKERS = 10       # "easy / medium" from fewer students than this is not used
CLEAN_CHECKS = 2           # a mistake's chapter must be clean in this many later tests to close it

QTYPE = {"single_correct": "single-correct", "multi_correct": "one-or-more-correct", "numerical": "numerical",
         "match_column": "match-the-column", "assertion_reason": "assertion-reason"}


def _r(x: float, nd: int = 1) -> float:
    return round(float(x), nd)


def _qtype(t: str) -> str:
    return QTYPE.get(t, (t or "single_correct").replace("_", " "))


def _pl(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _tagged(pq: dict) -> bool:
    return bool(pq.get("chapter")) and pq["chapter"] != UNTAGGED


# ── notebook evidence ────────────────────────────────────────────────────────

async def solved_in_notebook(db: AsyncSession, student_id: str) -> set[str]:
    """Question ids the student has re-solved correctly in the Mistake Notebook (or mastered)."""
    rows = (await db.execute(
        select(MistakeReview.question_id).where(MistakeReview.student_id == student_id, MistakeReview.result == "correct")
    )).scalars().all()
    mastered = (await db.execute(
        select(MistakeItem.question_id).where(MistakeItem.student_id == student_id,
                                              or_(MistakeItem.status == "mastered", MistakeItem.last_result == "correct"))
    )).scalars().all()
    return set(rows) | set(mastered)


# ── D: attempt strategy ──────────────────────────────────────────────────────

def attempt_strategy(mine: list[dict], cohorts=None, scope=None) -> dict:
    """mine: the student's summaries, oldest first, scope applied (out-of-syllabus questions are left out)."""
    recent = mine[-RECENT_TESTS:]
    n_tests = len(recent)
    out = {"tests": n_tests, "types": [], "free_blanks": None, "time_sinks": None, "safe_marks": None,
           "paper_order": None, "rules": []}
    if not n_tests:
        return out

    # expected marks per attempt, per subject × question type
    g: dict = defaultdict(lambda: {"attempted": 0, "correct": 0, "partial": 0, "wrong": 0, "net": 0.0, "pos": 0.0, "neg": 0.0, "n": 0})
    for s in recent:
        for pq in s["per_question"]:
            if pq.get("scope", "in") == "out" or pq["kind"] == "skipped":
                continue
            a = g[(pq["subject"], pq["question_type"])]
            a["attempted"] += 1
            a[pq["kind"]] += 1
            a["net"] += pq["marks"]
            a["pos"] += pq["max"]
            a["neg"] += pq.get("neg", 0.0)
            a["n"] += 1
    types = []
    for (subj, qt), a in g.items():
        pos, neg = a["pos"] / a["n"], a["neg"] / a["n"]
        acc = 100.0 * a["correct"] / a["attempted"] if a["attempted"] else 0.0
        ev = a["net"] / a["attempted"] if a["attempted"] else 0.0
        be = 100.0 * neg / (pos + neg) if (pos + neg) else 0.0
        if neg <= 0:
            verdict, text = "always", f"No negative marks: never leave a {_qtype(qt)} question blank."
        elif a["attempted"] < MIN_ATTEMPTS:
            verdict, text = "too_few", f"Only {_pl(a['attempted'], 'attempt')} so far: not enough to judge."
        elif acc >= be + 20:
            verdict, text = "attempt", f"Worth attempting: +{_r(ev)} marks per attempt at your {round(acc)}% accuracy."
        elif ev > 0:
            verdict, text = "careful", (f"Only +{_r(ev)} per attempt ({round(acc)}% right; {round(be)}% is break-even). "
                                        "Attempt when you can rule out at least two options.")
        else:
            verdict, text = "skip", (f"You lose {_r(-ev)} marks per attempt ({round(acc)}% right, break-even is {round(be)}%). "
                                     "Attempt only when you are sure of the method.")
        types.append({"subject": subj, "question_type": qt, "label": _qtype(qt), "attempted": a["attempted"],
                      "accuracy": _r(acc), "marks_per_attempt": _r(ev, 2), "break_even_accuracy": _r(be),
                      "plus": _r(pos, 2), "minus": _r(neg, 2), "verdict": verdict, "text": text})
    order = {"skip": 0, "careful": 1, "always": 2, "attempt": 3, "too_few": 4}
    types.sort(key=lambda t: (order[t["verdict"]], t["marks_per_attempt"], t["subject"]))
    out["types"] = types

    # blanks on questions with no negative marking (inside the syllabus)
    blanks = [pq for s in recent for pq in s["per_question"]
              if pq["kind"] == "skipped" and pq.get("scope", "in") != "out" and pq.get("neg", 0.0) <= 0]
    if blanks:
        out["free_blanks"] = {"questions": len(blanks), "per_test": _r(len(blanks) / n_tests),
                              "marks": _r(sum(p["max"] for p in blanks), 1),
                              "types": sorted({_qtype(p["question_type"]) for p in blanks})}

    # time spent on questions finally skipped, and on long wrong ones
    sink_skip = [pq for s in recent for pq in s["per_question"] if pq["kind"] == "skipped" and pq["time"] >= SINK_SEC]
    sink_wrong = [pq for s in recent for pq in s["per_question"] if pq["kind"] in ("wrong", "partial") and pq["time"] > SLOW_SEC]
    sec = sum(p["time"] for p in sink_skip) + sum(p["time"] for p in sink_wrong)
    if sec:
        by_ch: dict = defaultdict(int)
        for p in sink_skip + sink_wrong:
            if _tagged(p):
                by_ch[(p["subject"], p["chapter"])] += p["time"]
        out["time_sinks"] = {
            "minutes_per_test": _r(sec / 60 / n_tests), "skipped_after_trying": len(sink_skip), "slow_wrong": len(sink_wrong),
            "chapters": [{"subject": k[0], "chapter": k[1], "minutes": _r(v / 60)} for k, v in
                         sorted(by_ch.items(), key=lambda kv: -kv[1])[:4]],
        }

    # safe marks left: skipped questions from chapters marked Done that most of the batch solved
    if cohorts is not None and scope is not None and scope.is_set:
        last3 = recent[-3:]
        safe = []
        for s in last3:
            diff = cohorts.question_difficulty(s["quiz_id"])
            for pq in s["per_question"]:
                if pq["kind"] != "skipped" or not _tagged(pq):
                    continue
                d = diff.get(pq["question_id"]) or {}
                if (d.get("n") or 0) < EASY_MIN_TAKERS or d.get("level") not in ("easy", "medium"):
                    continue
                if scope.status_at(pq["subject"], pq["chapter"], s.get("date")) == "done":
                    safe.append(pq)
        if safe:
            out["safe_marks"] = {"questions": len(safe), "marks_per_test": _r(sum(p["max"] for p in safe) / len(last3)),
                                 "tests": len(last3),
                                 "chapters": sorted({p["chapter"] for p in safe})[:5]}

    # paper order: marks per 10 minutes in each subject (inside the syllabus), latest 5 tests
    last5 = recent[-5:]
    if len(last5) >= 2:
        sub: dict = defaultdict(lambda: {"score": 0.0, "sec": 0})
        for s in last5:
            for pq in s["per_question"]:
                if pq.get("scope", "in") == "out":
                    continue
                sub[pq["subject"]]["score"] += pq["marks"]
                sub[pq["subject"]]["sec"] += pq["time"]
        rows = [{"subject": k, "marks_per_10_min": _r(10 * 60 * v["score"] / v["sec"], 1)}
                for k, v in sub.items() if v["sec"] >= 300 and k != "Other"]
        if len(rows) >= 2:
            rows.sort(key=lambda r: -r["marks_per_10_min"])
            out["paper_order"] = {"subjects": rows, "tests": len(last5)}

    out["rules"] = _rules(out)
    return out


def _rules(st: dict) -> list[dict]:
    """Attempt rules, most useful first."""
    rules = []
    fb = st.get("free_blanks")
    if fb and fb["per_test"] >= 1:
        rules.append({"kind": "free_blanks", "title": "Never leave a no-negative question blank",
                      "detail": f"You left about {fb['per_test']:g} {'/'.join(fb['types'])} question{'s' if fb['per_test'] != 1 else ''} "
                                f"blank per test. A wrong answer there costs nothing, so always write your best answer."})
    bad = next((t for t in st["types"] if t["verdict"] == "skip" and t["attempted"] >= 8), None)
    if bad:
        rules.append({"kind": "negative_type", "title": f"{bad['subject']} {bad['label']}: attempt only when sure",
                      "detail": bad["text"]})
    ts = st.get("time_sinks")
    if ts and ts["minutes_per_test"] >= 10:
        rules.append({"kind": "time_sink", "title": "Stop spending time on questions you then skip",
                      "detail": f"About {ts['minutes_per_test']:g} min per test go into questions you finally skip or still get wrong. "
                                "Give a question 2–3 minutes, then mark it and move on."})
    sm = st.get("safe_marks")
    if sm and sm["marks_per_test"] >= 4:
        rules.append({"kind": "safe_marks", "title": "Pick up the safe marks first",
                      "detail": f"You left about {sm['marks_per_test']:g} marks per test on questions most of the batch solved, "
                                f"from chapters you have finished ({', '.join(sm['chapters'][:3])}). Do one full pass for these before the hard ones."})
    po = st.get("paper_order")
    if po:
        a, b = po["subjects"][0], po["subjects"][-1]
        if a["marks_per_10_min"] - b["marks_per_10_min"] >= 2:
            rules.append({"kind": "paper_order", "title": f"Start with {a['subject']}",
                          "detail": f"It gives you {a['marks_per_10_min']:g} marks per 10 minutes, {b['subject']} gives {b['marks_per_10_min']:g}. "
                                    "Bank the fast marks first, then spend the rest of the time on the slower subject."})
    good = next((t for t in st["types"] if t["verdict"] == "careful" and t["attempted"] >= 8), None)
    if good and not bad:
        rules.append({"kind": "careful_type", "title": f"{good['subject']} {good['label']}: rule out two options first", "detail": good["text"]})
    return rules


# ── E: did mistakes repeat? ──────────────────────────────────────────────────

def mistake_loop(mine: list[dict], solved: set[str], title_of=None) -> dict:
    """mine: summaries oldest first, scope applied. Out-of-syllabus and untagged questions are ignored."""
    title_of = title_of or (lambda s: "Test")
    tests = []
    for s in mine:
        wrong: dict = defaultdict(list)
        seen: dict = defaultdict(lambda: {"correct": 0, "wrong": 0, "skipped": 0})
        for pq in s["per_question"]:
            if pq.get("scope", "in") == "out" or not _tagged(pq):
                continue
            k = (pq["subject"], pq["chapter"])
            if pq["kind"] in ("wrong", "partial"):
                wrong[k].append(pq)
                seen[k]["wrong"] += 1
            elif pq["kind"] == "correct":
                seen[k]["correct"] += 1
            else:
                seen[k]["skipped"] += 1
        tests.append({"s": s, "wrong": wrong, "seen": seen})

    def check(prev: dict, cur: dict) -> list[dict]:
        rows = []
        for k, items in prev["wrong"].items():
            c = cur["seen"].get(k)
            if not c:
                st = "not_in_paper"
            elif c["wrong"]:
                st = "repeated"
            elif c["correct"]:
                st = "fixed"
            else:
                st = "skipped"
            rows.append({"subject": k[0], "chapter": k[1], "before_wrong": len(items), "status": st,
                         "now_wrong": c["wrong"] if c else 0, "now_correct": c["correct"] if c else 0})
        order = {"repeated": 0, "skipped": 1, "fixed": 2, "not_in_paper": 3}
        rows.sort(key=lambda r: (order[r["status"]], -r["before_wrong"], r["chapter"]))
        return rows

    series = []
    for i in range(1, len(tests)):
        rows = check(tests[i - 1], tests[i])
        rep = sum(1 for r in rows if r["status"] == "repeated")
        fixed = sum(1 for r in rows if r["status"] == "fixed")
        series.append({"attempt_id": tests[i]["s"]["attempt_id"], "quiz_title": title_of(tests[i]["s"]),
                       "repeated": rep, "fixed": fixed, "checked": rep + fixed,
                       "repeat_rate": _r(100.0 * rep / (rep + fixed)) if rep + fixed else None})

    # every mistake: open until re-solved in the notebook AND clean in the next 2 tests with that chapter
    chapters: dict = defaultdict(lambda: {"mistakes": 0, "open": 0, "repeats": 0, "tests_wrong": 0, "questions": []})
    total = closed = notebook = 0
    for i, t in enumerate(tests):
        for k, items in t["wrong"].items():
            later = [tt["seen"][k] for tt in tests[i + 1:] if k in tt["seen"] and (tt["seen"][k]["wrong"] or tt["seen"][k]["correct"])]
            first = later[:CLEAN_CHECKS]
            if any(x["wrong"] for x in first):
                test_check = "repeated"
            elif len(first) >= CLEAN_CHECKS:
                test_check = "passed"
            else:
                test_check = "pending"
            c = chapters[k]
            c["tests_wrong"] += 1
            for pq in items:
                total += 1
                ok_nb = pq["question_id"] in solved
                notebook += ok_nb
                is_closed = ok_nb and test_check == "passed"
                closed += is_closed
                c["mistakes"] += 1
                if not is_closed:
                    c["open"] += 1
                    if not ok_nb and len(c["questions"]) < 12:
                        c["questions"].append({"question_id": pq["question_id"], "number": pq["number"],
                                               "attempt_id": t["s"]["attempt_id"], "quiz_title": title_of(t["s"])})
            if test_check == "repeated":
                c["repeats"] += 1
    chapter_rows = [{"subject": k[0], "chapter": k[1], **v} for k, v in chapters.items()]
    chapter_rows.sort(key=lambda c: (-c["repeats"], -c["tests_wrong"], -c["open"], c["chapter"]))

    rates = [x["repeat_rate"] for x in series if x["repeat_rate"] is not None]
    trend = None
    if len(rates) >= 4:
        recent, earlier = rates[-3:], rates[:-3]
        r_avg, e_avg = sum(recent) / len(recent), sum(earlier) / len(earlier)
        trend = {"recent": _r(r_avg), "earlier": _r(e_avg),
                 "change": "better" if r_avg <= e_avg - 10 else "worse" if r_avg >= e_avg + 10 else "same"}
    last = None
    if len(tests) >= 2:
        last = {"attempt_id": tests[-1]["s"]["attempt_id"], "previous_title": title_of(tests[-2]["s"]),
                "rows": check(tests[-2], tests[-1])}
    return {
        "total": total, "closed": closed, "open": total - closed, "solved_in_notebook": notebook,
        "series": series, "repeat_rate": rates[-1] if rates else None, "trend": trend,
        "chapters": chapter_rows[:15], "last_check": last,
        "rule": f"A mistake closes when you re-solve it in the Mistake Notebook and its chapter is not wrong again in the next {CLEAN_CHECKS} tests it appears in.",
    }


def repeat_check(prev: Optional[dict], cur: dict, title_of=None) -> Optional[dict]:
    """Last test's mistakes against this test (both scope applied) — the result page's "Repeat check"."""
    if prev is None:
        return None
    loop = mistake_loop([prev, cur], set(), title_of)
    lc = loop["last_check"]
    if not lc or not lc["rows"]:
        return {"previous_title": (title_of or (lambda s: "Test"))(prev), "rows": [], "repeated": 0, "fixed": 0}
    rows = lc["rows"]
    return {"previous_title": lc["previous_title"], "rows": rows,
            "repeated": sum(1 for r in rows if r["status"] == "repeated"),
            "fixed": sum(1 for r in rows if r["status"] == "fixed")}


# ── C: before the next test ──────────────────────────────────────────────────

def next_steps(loop: dict, weak: list[dict], strategy: dict, scope=None) -> dict:
    items = []
    used = set()
    rep = next((c for c in loop.get("chapters", []) if c["repeats"] >= 1 and c["open"]), None) or \
        next((c for c in loop.get("chapters", []) if c["tests_wrong"] >= 2 and c["open"]), None)
    if rep:
        nq = len(rep["questions"])
        items.append({
            "kind": "repeat", "subject": rep["subject"], "chapter": rep["chapter"],
            "title": f"Fix a repeat mistake: {rep['chapter']}",
            "detail": (f"Wrong in {_pl(rep['tests_wrong'], 'test')} ({rep['subject']})"
                       + (f", and it came back {_pl(rep['repeats'], 'time')} after that" if rep["repeats"] else "")
                       + (f". Re-solve the {_pl(nq, 'question')} you got wrong." if nq else ". Re-check the solutions once more.")),
            "action": "notebook", "action_label": "Re-solve in notebook", "questions": rep["questions"],
        })
        used.add((rep["subject"], rep["chapter"]))
    leak = next((c for c in weak if (c["subject"], c["chapter"]) not in used and c["chapter"] != UNTAGGED), None)
    if leak:
        st = scope.status_now(leak["subject"], leak["chapter"]) if scope is not None else None
        label = {"done": "marked Done", "half": "marked Half done"}.get(st)
        items.append({
            "kind": "leak", "subject": leak["subject"], "chapter": leak["chapter"],
            "title": f"Revise {leak['chapter']}",
            "detail": (f"{leak['subject']}{', ' + label if label else ''}: −{leak['marks_lost']:g} marks over "
                       f"{_pl(leak['tests_appeared'], 'test')}, {leak['mistake_pct']}% of attempts wrong. {leak.get('advice') or ''}").strip(),
            "action": "practice", "action_label": "Practise this chapter",
        })
    rule = (strategy.get("rules") or [None])[0]
    if rule:
        items.append({"kind": "rule", "title": rule["title"], "detail": rule["detail"], "rule": rule["kind"],
                      "action": None, "action_label": None})
    return {"items": items[:3], "syllabus_set": bool(scope is not None and scope.is_set)}


# ── F: suggested "why" tag ───────────────────────────────────────────────────

def suggest_reason(pq: dict, status_on_test_day: Optional[str], auto_submitted: bool) -> Optional[str]:
    """A likely reason for an untagged wrong / skipped question; None when there is no good guess."""
    if status_on_test_day == "not_started":
        return "not_studied"
    if pq["kind"] == "skipped":
        if pq["time"] == 0 and auto_submitted:
            return "time"
        if pq["time"] >= 120:
            return "unsure"
        return None
    if 0 < pq["time"] < RUSHED_SEC:
        return "misread"
    if pq["time"] > SLOW_SEC:
        return "concept"
    return None
