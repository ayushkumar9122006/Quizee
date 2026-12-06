"""
Optional "Chapter: …" line under a question's answer: the importer sets that chapter
(matched to the JEE syllabus, admin-confirmed so AI never replaces it); questions without
the line stay empty for AI; an unknown name gets a review note. The line never leaks into
the statement or the last option. Run: python test_pdf_chapter_line.py
"""
import asyncio
import pymupdf
from services.pdf_importer_service import analyze_pdf
from services.jee_syllabus import match_chapter

LINES = [
    "PHYSICS",
    "PHYSICS - SECTION A: MULTIPLE CHOICE QUESTIONS (SINGLE CORRECT)",
    "Q1. A ball is thrown at 30 degrees with speed 20 m/s. Find its range.",
    "(A) 10 m", "(B) 20 m", "(C) 35.3 m", "(D) 40 m",
    "Answer: C",
    "Chapter: Motion in a Plane",
    "Q2. A block on a rough incline with friction coefficient 0.5 is released. Find the acceleration.",
    "(A) 1 m/s2", "(B) 2 m/s2", "(C) 3 m/s2", "(D) 4 m/s2",
    "Answer: B",
    "Q3. Find the efficiency of a Carnot engine working between 500 K and 300 K.",
    "(A) 20%", "(B) 40%", "(C) 60%", "(D) 80%",
    "Answer: B",
    "Chapter: Solid State Physics Stuff",
    "PHYSICS - SECTION B: NUMERICAL VALUE QUESTIONS",
    "Q4. The dimensional formula of energy is M^a L^b T^c. Find a + b + c.",
    "Answer: 1",
    "Chapter - Units & Dimensions",
]


def make_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 50
    for line in LINES:
        x = 72 if line.startswith(("Q", "PHYSICS", "Answer", "Chapter")) else 90
        page.insert_text((x, y), line, fontsize=10)
        y += 18
    return doc.tobytes()


async def main():
    assert match_chapter("Motion in a Plane", "Physics") == ("Physics", "Kinematics")
    r = await analyze_pdf(file_bytes=make_pdf(), filename="chapters.pdf")
    qs = {q.question_number: q for q in r.questions}
    assert len(qs) == 4, [q.question_number for q in r.questions]
    q1, q2, q3, q4 = qs[1], qs[2], qs[3], qs[4]
    assert q1.chapter == "Kinematics" and q1.chapter_source == "admin" and q1.subject == "Physics", (q1.chapter, q1.chapter_source)
    assert q2.chapter is None and q2.chapter_source is None
    assert q3.chapter is None and any("not in the JEE syllabus" in n for n in q3.review_notes), q3.review_notes
    assert q4.chapter == "Units and Measurements", q4.chapter
    for q in (q1, q2, q3, q4):
        blob = (q.text or "") + " ".join((o.text or "") for o in q.options)
        assert "Chapter" not in blob, (q.question_number, blob)
    assert [o.text for o in q1.options][-1].strip() == "40 m", [o.text for o in q1.options]
    assert q1.raw_answer == "C" or q1.correct_answer == 2

    # owner's format (Dec 2026): "Q1.  [Chapter: Units and Measurements]" tag on the question's own line,
    # statement on the next line, "Answer: (B) …" at the end of the Solution box
    doc = pymupdf.open(); page = doc.new_page(); y = 60
    page.insert_text((72, y), "Physics · Section A (MCQ)", fontsize=12); y += 30
    for n, chap, key in ((1, "Units and Measurements", "B"), (2, "Laws of Motion", "C")):
        page.insert_text((72, y), f"Q{n}.", fontsize=11)
        r = pymupdf.Rect(100, y - 10, 250, y + 3)
        page.draw_rect(r, color=(0.3, 0.4, 0.8), fill=(0.9, 0.93, 1), width=0.6)
        page.insert_text((104, y), f"Chapter: {chap}", fontsize=8); y += 20
        page.insert_text((72, y), f"Statement of question {n} about friction on a block.", fontsize=10); y += 18
        for lab, v in zip("ABCD", ("0.1", "0.5", "0.7", "2.22")):
            page.insert_text((72, y), f"({lab})  {v}", fontsize=10); y += 16
        page.insert_text((72, y), "Solution", fontsize=10); y += 16
        page.insert_text((80, y), "Worked steps of the solution.", fontsize=10); y += 16
        page.insert_text((80, y), f"Answer: ({key}) 2.22", fontsize=10); y += 30
    r2 = await analyze_pdf(file_bytes=doc.tobytes(), filename="tags.pdf")
    t = {q.question_number: q for q in r2.questions}
    assert t[1].chapter == "Units and Measurements" and t[1].chapter_source == "admin", (t[1].chapter, t[1].chapter_source)
    assert t[2].chapter == "Laws of Motion", t[2].chapter
    assert all("Chapter" not in (q.text or "") and q.text.startswith("Statement") for q in t.values()), [q.text for q in t.values()]
    assert t[1].correct_answer == 1 and t[2].correct_answer == 2 and len(t[1].options) == 4
    assert t[1].explanation_image, "solution kept"
    print("test_pdf_chapter_line PASSED")


asyncio.run(main())
