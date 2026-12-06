"""
Per-question solutions from a solution PDF: cut under each "Solution" heading (or the whole block
when the PDF has no headings), matched by number (or in order when numbers restart per subject),
saved as questions.explanation_image, shown on the result page, removable.
Runs on SQLite in memory: python test_solutions_pdf.py
"""
import asyncio, io, os, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pymupdf
from fastapi import BackgroundTasks, UploadFile
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from models.all_models import Base, User, Quiz, Question
from services.pdf_layout_parser import parse_solutions, parse_layout
from routers.solutions import read_solutions, save_solutions, delete_solutions, SaveSolutions, SolutionItem, match
from routers.solutions import answer_agrees as agrees_fn


def make_pdf(blocks, with_heading=True, banners=None) -> bytes:
    """blocks: [(number, solution text)]; banners: {index: "CHEMISTRY"} printed before that block."""
    doc = pymupdf.open()
    page, y = doc.new_page(width=595, height=842), 60
    for i, (n, sol) in enumerate(blocks):
        if y > 640:
            page, y = doc.new_page(width=595, height=842), 60
        if banners and i in banners:
            page.insert_text((60, y), banners[i], fontsize=13, fontname="hebo"); y += 28
        page.insert_text((50, y), f"Q{n}.", fontsize=11, fontname="hebo")
        page.insert_text((90, y), f"A question number {n} about physics?", fontsize=11); y += 20
        for lab in "ABCD":
            page.insert_text((90, y), f"({lab})  {ord(lab)}", fontsize=11); y += 18
        page.insert_text((90, y), "Answer: B", fontsize=11, fontname="hebo"); y += 22
        if with_heading:
            page.insert_text((90, y), "Solution", fontsize=11, fontname="hebo", color=(0.1, 0.3, 0.6)); y += 18
        for line in sol.split("\n"):
            page.insert_text((95, y), line, fontsize=11); y += 17
        y += 20
    return doc.tobytes()


async def main():
    # 1. parser: headings → only the solution part; every block found
    pdf = make_pdf([(i, f"Worked solution {i}\nso the answer is B") for i in range(1, 9)])
    r = parse_solutions(pymupdf.open(stream=pdf, filetype="pdf"))
    assert r["with_heading"] and [s["number"] for s in r["solutions"]] == list(range(1, 9))
    assert all(s["image"] and s["image"].startswith("data:image/") for s in r["solutions"])
    # importer (layout path) also keeps the solution and still reads the answer + 4 options
    lay = parse_layout(pymupdf.open(stream=pdf, filetype="pdf"))["questions"]
    assert len(lay) == 8 and all(q["solution_image"] for q in lay.values())
    assert lay[3]["answer_raw"] == "B" and len(lay[3]["options"]) == 4

    # 2. no "Solution" headings: the whole block is the solution
    r2 = parse_solutions(pymupdf.open(stream=make_pdf([(1, "a"), (2, "b")], with_heading=False), filetype="pdf"))
    assert not r2["with_heading"] and all(s["image"] for s in r2["solutions"])

    # 3b. "Mathematics · Section B (Numerical)" banners, a page header on every page, the "Answer:" line
    #     printed at the END of the solution (owner's FULL SYLLABUS TEST 1 solutions)
    doc = pymupdf.open()
    plan = [("Mathematics", "A (MCQ)", 1, "(B) 176"), ("Mathematics", "A (MCQ)", 2, "(A) A, B only"),
            ("Mathematics", "B (Numerical)", 3, "41.56 (about 42)"), ("Physics", "A (MCQ)", 4, "(C) 0.07")]
    page, y, cur = None, 0, None
    for subj, sec, n, ans in plan:
        if page is None or y > 500:
            page = doc.new_page(width=595, height=842); y = 120
            page.insert_text((60, 40), "FULL TEST · Detailed Solutions", fontsize=9)
            page.insert_text((480, 40), subj, fontsize=9)
            page.insert_text((290, 815), str(len(doc)), fontsize=9)
        if (subj, sec) != cur:
            page.insert_text((60, y), f"{subj} · Section {sec}", fontsize=13, fontname="hebo"); y += 28; cur = (subj, sec)
        page.insert_text((50, y), f"Q{n}.", fontsize=11, fontname="hebo"); page.insert_text((90, y), f"Question {n}?", fontsize=11); y += 20
        page.insert_text((90, y), "Solution", fontsize=11, fontname="hebo"); y += 18
        for k in range(1, 12):
            page.insert_text((95, y), f"step {k} of question {n}", fontsize=11); y += 17
        page.insert_text((90, y), f"Answer: {ans}", fontsize=11, fontname="hebo"); y += 30
    for _ in range(2):                         # 3+ pages so the header counts as a running header
        pg = doc.new_page(width=595, height=842)
        pg.insert_text((60, 40), "FULL TEST · Detailed Solutions", fontsize=9); pg.insert_text((480, 40), "Physics", fontsize=9)
    rs = parse_solutions(pymupdf.open(stream=doc.tobytes(), filetype="pdf"))["solutions"]
    got = [(s["number"], s["subject"], s["kind"], s["answer"]) for s in rs]
    assert got == [(1, "Mathematics", "MCQ", "(B) 176"), (2, "Mathematics", "MCQ", "(A) A, B only"),
                   (3, "Mathematics", "Numerical", "41.56 (about 42)"), (4, "Physics", "MCQ", "(C) 0.07")], got

    class _Q:
        options, positive_marks, negative_marks, marks, correct_answers = ["a", "b", "c", "d"], 4, 1, 4, None
        def __init__(self, t, ca=None, raw=None):
            self.question_type, self.correct_answer, self.raw_answer = t, ca, raw
    assert agrees_fn(_Q("single_correct", 0), "(A) A, B only") is True       # option text is not read as letters
    assert agrees_fn(_Q("single_correct", 1), "(A) A, B only") is False
    assert agrees_fn(_Q("numerical", None, "41.56"), "41.56 (about 42)") is True
    assert agrees_fn(_Q("numerical", None, "-560"), "−560") is True

    # 3c. importer: an answer line "(C) 2.22" is option C (the 2 of the value is not option 2 / B)
    from services.pdf_importer_service import _layout_answer
    four = [{}] * 4
    assert _layout_answer("(C) 2.22", four) == (2, "C")
    assert _layout_answer("(A) 50i + 100j", four) == (0, "A")
    assert _layout_answer("(A), (C)", four) == (None, "A, C") and _layout_answer("A C", four) == (None, "A, C")
    assert _layout_answer("2", four) == (1, "B") and _layout_answer("Option B", four) == (1, "B")
    # importer: the page header of the 3b PDF is not part of the questions; each keeps its solution
    lay2 = parse_layout(pymupdf.open(stream=doc.tobytes(), filetype="pdf"))["questions"]
    assert all(lay2[n]["solution_image"] for n in (1, 2, 3, 4)), "every question keeps its solution"
    assert not any("Detailed Solutions" in (q.get("text") or "") for q in lay2.values())
    assert lay2[3]["section_kind"] == "Numerical" and lay2[4]["subject"] == "Physics"

    # 3. numbers restart for each subject → matched in order
    sols = [{"number": n, "image": "x", "page": 1} for n in (1, 2, 1, 2)]
    assert [i for i, _ in match(sols, 4)] == [0, 1, 2, 3]
    assert [i for i, _ in match([{"number": n} for n in (2, 5, 9)], 6)] == [1, 4]   # 9 is not in the test

    # 3b. test saved with Mathematics first, PDF in Physics → Chemistry → Mathematics order:
    #     matched by subject + type, confirmed by the "Answer:" lines
    from types import SimpleNamespace as NS
    from routers.solutions import best_match, answer_agrees
    def tq(subj, n, ans, numeric=False):
        return NS(subject=subj, section=f"{subj} – Section {'B' if numeric else 'A'}", question_type="numerical" if numeric else "single_correct",
                  raw_answer=str(ans) if numeric else ans, correct_answer=None if numeric else "ABCD".index(ans),
                  positive_marks=4, negative_marks=1, marks=4, tag=f"{subj[:4]}{n}")
    phys = [tq("Physics", 1, "B"), tq("Physics", 2, "C"), tq("Physics", 3, 12, True)]
    chem = [tq("Chemistry", 1, "A"), tq("Chemistry", 2, "D")]
    math = [tq("Mathematics", 1, "C"), tq("Mathematics", 2, 7, True)]
    pdf_order = phys + chem + math
    sols = [{"number": i + 1, "image": "x", "page": 1, "subject": q.subject,
             "kind": "Numerical" if q.question_type == "numerical" else "MCQ",
             "answer": q.raw_answer if q.question_type == "numerical" else "ABCD"[q.correct_answer]} for i, q in enumerate(pdf_order)]
    test = math + phys + chem
    how, pairs = best_match(sols, test)
    assert how == "by subject and type", how
    assert all(test[i].tag == pdf_order[s["number"] - 1].tag for i, s in pairs) and len(pairs) == 7
    assert all(answer_agrees(test[i], s["answer"]) for i, s in pairs)
    # same order as the PDF still works, and a wrong pairing shows up as "answer differs"
    how2, pairs2 = best_match(sols, pdf_order)
    assert all(pdf_order[i].tag == pdf_order[s["number"] - 1].tag for i, s in pairs2)
    # wrong PDF for this test: answers agree only by chance → flagged
    import random
    random.seed(1)
    other = [tq("Physics", i, random.choice("ABCD")) for i in range(40)]
    wrong_sols = [{"number": i + 1, "image": "x", "page": 1, "subject": "Physics", "kind": "MCQ", "answer": random.choice("ABCD")} for i in range(40)]
    _, wp = best_match(wrong_sols, other)
    agree = sum(1 for i, s in wp if answer_agrees(other[i], s["answer"]))
    assert agree < 0.6 * len(wp), agree
    assert answer_agrees(phys[0], "C") is False and answer_agrees(phys[2], "12.00") is True and answer_agrees(phys[0], None) is None

    # 4. endpoints on a test of 6 questions with a PDF of Q1..Q5 + Q7
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        admin = User(name="A", email="a@t", hashed_password="x", role="admin"); db.add(admin); await db.commit()
        qz = Quiz(title="Mock", creator_id=admin.id, status="published"); db.add(qz); await db.commit()
        quiz_id = qz.id
        db.add_all([Question(quiz_id=quiz_id, order_index=i, section="Physics", text=f"q{i+1}", correct_answer=1) for i in range(6)])
        await db.commit()
        pdf = make_pdf([(n, f"Solution text {n}") for n in (1, 2, 3, 4, 5, 7)], banners={3: "CHEMISTRY"})
        up = UploadFile(file=io.BytesIO(pdf), filename="Mock_Solutions.pdf")
        d = await read_solutions(quiz_id, up, db, admin)
        assert d["found"] == 6 and d["matched"] == 5 and d["missing"] == [6] and d["extra"] == [7], d
        assert d["items"][3]["pdf_number"] == 4 and d["items"][5]["image"] is None
        assert d["items"][0]["pdf_answer"] == "B" and d["items"][0]["answer_check"] == "match", d["items"][0]

        items = [SolutionItem(question_id=it["question_id"], image=it["image"]) for it in d["items"] if it["image"]]
        res = await save_solutions(quiz_id, SaveSolutions(items=items), BackgroundTasks(), db, admin)
        assert res["saved"] == 5 and res["with_solution"] == 5, res

        # result page carries the picture; quiz card shows the count
        from crud.quiz import list_quiz_summaries
        card = (await list_quiz_summaries(db, creator_id=admin.id))[0]
        assert card["solution_count"] == 5, card["solution_count"]
        from services.notebook_service import answer_reveal
        q1 = (await db.get(Question, d["items"][0]["question_id"]))
        assert answer_reveal(q1)["explanation_image"].startswith("data:image/")

        # a non-picture is refused; remove one; remove all
        try:
            await save_solutions(quiz_id, SaveSolutions(items=[SolutionItem(question_id=q1.id, image="javascript:alert(1)")]), BackgroundTasks(), db, admin)
            raise AssertionError("should refuse")
        except Exception as e:
            assert getattr(e, "status_code", None) == 400
        res = await save_solutions(quiz_id, SaveSolutions(items=[SolutionItem(question_id=q1.id, image=None)]), BackgroundTasks(), db, admin)
        assert res["removed"] == 1 and res["with_solution"] == 4
        assert (await delete_solutions(quiz_id, BackgroundTasks(), db, admin))["removed"] == 4

        # opened on the wrong test: flagged, and the right test is suggested; the PDF question is shown
        right = Quiz(title="Right test", creator_id=admin.id, status="published")
        wrong = Quiz(title="Wrong test", creator_id=admin.id, status="published")
        db.add_all([right, wrong]); await db.commit()
        right_id, wrong_id = right.id, wrong.id
        keys = [i % 4 for i in range(12)]
        db.add_all([Question(quiz_id=right_id, order_index=i, section="Physics", text=f"r{i}", correct_answer=k) for i, k in enumerate(keys)])
        db.add_all([Question(quiz_id=wrong_id, order_index=i, section="Physics", text=f"w{i}", correct_answer=(k + 1) % 4) for i, k in enumerate(keys)])
        await db.commit()
        doc = pymupdf.open(); page, y = doc.new_page(), 50
        for i, k in enumerate(keys):
            if y > 700:
                page, y = doc.new_page(), 50
            page.insert_text((50, y), f"Q{i+1}.", fontsize=11); page.insert_text((90, y), f"Question {i+1} text", fontsize=11); y += 18
            page.insert_text((90, y), f"Answer: {'ABCD'[k]}", fontsize=11); y += 18
            page.insert_text((90, y), "Solution", fontsize=11); y += 18
            page.insert_text((95, y), f"working {i+1}", fontsize=11); y += 30
        pdf2 = doc.tobytes()
        d2 = await read_solutions(wrong_id, UploadFile(file=io.BytesIO(pdf2), filename="s.pdf"), db, admin)
        assert d2["wrong_test"] and d2["answers_agree"] == 0, (d2["answers_agree"], d2["answers_differ"])
        assert [x["title"] for x in d2["suggestions"]] == ["Right test"] and d2["suggestions"][0]["agree"] == 12, d2["suggestions"]
        assert d2["items"][0]["pdf_question"] and d2["items"][0]["pdf_question"].startswith("data:image/")
        d3 = await read_solutions(right_id, UploadFile(file=io.BytesIO(pdf2), filename="s.pdf"), db, admin)
        assert not d3["wrong_test"] and d3["answers_agree"] == 12 and d3["suggestions"] == []

        # a PDF without "Q1." headers → clear message
        empty = pymupdf.open(); empty.new_page().insert_text((50, 80), "Just some notes"); eb = empty.tobytes()
        try:
            await read_solutions(quiz_id, UploadFile(file=io.BytesIO(eb), filename="x.pdf"), db, admin)
            raise AssertionError("should refuse")
        except Exception as e:
            assert getattr(e, "status_code", None) == 400 and "Q1." in e.detail
    await engine.dispose()

    # 5. the owner's real solution PDF, when it is on this machine
    real = os.environ.get("SOLUTION_PDF_SAMPLE")
    if real and os.path.exists(real):
        rr = parse_solutions(pymupdf.open(real))
        assert [s["number"] for s in rr["solutions"]] == list(range(1, 76)) and all(s["image"] for s in rr["solutions"])
        print("real PDF: 75/75 solutions")
    print("test_solutions_pdf PASSED")


asyncio.run(main())
