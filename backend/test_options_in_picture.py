"""
Questions whose options (A)–(D) are inside the question picture (a table pasted from an
official paper): the importer adds plain A–D choices, keeps the picture, maps the key and
does not flag "needs review". Numerical questions get no options. Run: python test_options_in_picture.py
"""
import asyncio
import pymupdf
from services.pdf_importer_service import analyze_pdf


def picture() -> bytes:
    d = pymupdf.open()
    p = d.new_page(width=400, height=160)
    p.insert_text((10, 30), "A ball is dropped from 20 m. Time to reach the ground is:", fontsize=11)
    p.insert_text((10, 80), "(A) 1 s     (B) 2 s     (C) 3 s     (D) 4 s", fontsize=11)
    return p.get_pixmap(dpi=100).tobytes("png")


def make_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 50
    for line in ["PHYSICS", "SECTION 1 (Maximum Marks: 12)",
                 "Each question has FOUR options. ONLY ONE of these four options is the correct answer."]:
        page.insert_text((72, y), line, fontsize=10); y += 18
    page.insert_text((60, y + 10), "Q1.", fontsize=10, fontname="hebo")
    page.insert_image(pymupdf.Rect(100, y, 500, y + 160), stream=picture()); y += 175
    page.insert_text((100, y), "Answer: B", fontsize=10); y += 16
    page.insert_text((100, y), "Chapter: Kinematics", fontsize=10); y += 30
    page.insert_text((72, y), "SECTION 3 (Maximum Marks: 24)", fontsize=10); y += 16
    page.insert_text((72, y), "The answer to each question is a NUMERICAL VALUE.", fontsize=10); y += 24
    page.insert_text((60, y + 10), "Q2.", fontsize=10, fontname="hebo")
    page.insert_image(pymupdf.Rect(100, y, 500, y + 160), stream=picture()); y += 175
    page.insert_text((100, y), "Answer: 2", fontsize=10)
    return doc.tobytes()


async def main():
    r = await analyze_pdf(file_bytes=make_pdf(), filename="pic.pdf")
    qs = {q.question_number: q for q in r.questions}
    q1, q2 = qs[1], qs[2]
    assert [o.label for o in q1.options] == ["A", "B", "C", "D"], q1.options
    assert q1.correct_answer == 1 and not q1.needs_review, (q1.correct_answer, q1.review_notes)
    assert q1.diagram or q1.question_image
    assert q1.chapter == "Kinematics"
    assert q2.question_type == "numerical" and not q2.options and q2.raw_answer == "2", (q2.question_type, q2.options)
    print("test_options_in_picture PASSED")


asyncio.run(main())
