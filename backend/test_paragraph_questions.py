"""JEE Advanced paragraph questions: each question of a paragraph gets the paragraph; nothing leaks into the question before."""
import asyncio, base64, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pymupdf
from services.pdf_layout_parser import parse_layout
from services.pdf_importer_service import analyze_pdf

P1 = "A block of mass 2 kg slides on a rough incline of angle 30 degrees with friction coefficient 0.2."
P2 = "An ideal gas undergoes an isothermal expansion from volume V to 2V at temperature 300 K."


def make_pdf(with_drawing=False, header1="PARAGRAPH I", header2="PARAGRAPH II"):
    doc = pymupdf.open()
    page = doc.new_page()
    y = 50
    def line(t, x=50, size=11):
        nonlocal y
        if t.startswith("Q") and t[1:3].isdigit():   # "Q15." printed apart from its text, as in typeset papers
            head, rest = t.split(" ", 1)
            page.insert_text((x, y), head, fontsize=size)
            page.insert_text((x + 34, y), rest, fontsize=size)
        else:
            page.insert_text((x, y), t, fontsize=size)
        y += 18
    line("PHYSICS")
    line("SECTION 3 (Maximum Marks: 12)")
    line("Q13. Which quantity is a vector?")
    line("(A) Mass"); line("(B) Speed"); line("(C) Velocity"); line("(D) Energy")
    line("Answer: C")
    line("Q14. The SI unit of force is")
    line("(A) Joule"); line("(B) Newton"); line("(C) Watt"); line("(D) Pascal")
    line("Answer: B")
    line("SECTION 4 (Maximum Marks: 12)")
    line(header1)
    line(P1)
    if with_drawing:   # a small figure inside the paragraph → shown as an image
        page.draw_rect(pymupdf.Rect(60, y - 4, 200, y + 30)); y += 40
    line("Q15. The acceleration of the block (in m/s2) is")
    line("Answer: 3.27")
    line("Q16. The friction force (in N) is")
    line("Answer: 3.39")
    line(header2)
    line(P2)
    line("Q17. The work done by the gas (in J per mol) is")
    line("Answer: 1728")
    line("Q18. The change in internal energy (in J) is")
    line("Answer: 0")
    return doc


def main():
    # 1. plain text paragraphs
    lay = parse_layout(make_pdf())["questions"]
    for n in (15, 16):
        assert lay[n]["text"].startswith("PARAGRAPH I") and P1 in lay[n]["text"], lay[n]["text"]
        assert P2 not in lay[n]["text"]
    for n in (17, 18):
        assert lay[n]["text"].startswith("PARAGRAPH II") and P2 in lay[n]["text"], lay[n]["text"]
    for n in (13, 14):
        assert "PARAGRAPH" not in lay[n]["text"] and P1 not in lay[n]["raw_text"]
        assert all(P1 not in (o["text"] or "") for o in lay[n]["options"])
    # Q16's text has no "PARAGRAPH II" tail
    assert "PARAGRAPH II" not in lay[16]["raw_text"] and P2 not in lay[16]["raw_text"]
    assert lay[15]["paragraph"] == "PARAGRAPH I" and lay[13]["paragraph"] is None

    # 2. paragraph with a figure → paragraph + question as one image for both questions
    lay2 = parse_layout(make_pdf(with_drawing=True))["questions"]
    for n in (15, 16):
        img = lay2[n]["statement_image"]
        assert img and lay2[n]["text"] == "", n
        pix = pymupdf.Pixmap(base64.b64decode(img.split(",", 1)[1]))
        assert pix.height > 150, pix.height   # paragraph + figure + question, not the question line alone

    # 3. full importer: questions carry the paragraph, numericals stay numerical
    res = asyncio.run(analyze_pdf(make_pdf().tobytes(), "adv.pdf"))
    by = {q.question_number: q for q in res.questions}
    assert P1 in by[15].text and P1 in by[16].text, by[16].text
    assert P2 in by[17].text and P2 in by[18].text
    assert P1 not in by[14].text
    assert by[15].question_type == "numerical" and by[13].question_type == "single_correct", (by[15].question_type, by[13].question_type)
    # 4. header names its questions: "Paragraph for Questions 15 and 16" (the other style too)
    lay4 = parse_layout(make_pdf(header1="Paragraph for Questions 15 and 16",
                                 header2="Question Stem for Question Nos. 17 and 18"))["questions"]
    assert P1 in lay4[15]["text"] and P1 in lay4[16]["text"] and P1 not in lay4[17]["text"]
    assert P2 in lay4[17]["text"] and P2 in lay4[18]["text"] and P2 not in lay4[16]["raw_text"]
    print("test_paragraph_questions PASSED")


main()
