"""
Every sample paper in tools/make_sample_papers.py (the format in docs/pdf-format) must import perfectly:
right type, answer key, options, section and full statement for every question, nothing to review.
Also checks numerical answer ranges are scored correctly.
"""
import asyncio, os, sys
from types import SimpleNamespace
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "tools"))
from make_sample_papers import BUILDERS
from services.pdf_importer_service import analyze_pdf
from crud.session import evaluate_answer

# per paper: question number → (type, key, number of options, section starts with)
EXPECT = {
    "jee_main": {**{q: t for s, subj in enumerate(("Physics", "Chemistry", "Mathematics")) for q, t in {
        5 * s + 1: ("single_correct", "B", 4, f"{subj} – Section A"),
        5 * s + 2: ("single_correct", "A", 4, f"{subj} – Section A"),
        5 * s + 3: ("assertion_reason", "C", 4, f"{subj} – Section A"),
        5 * s + 4: ("numerical", "25", 0, f"{subj} – Section B"),
        5 * s + 5: ("numerical", "2.5", 0, f"{subj} – Section B"),
    }.items()}},
    "jee_advanced": {**{q: t for s, subj in enumerate(("Physics", "Chemistry", "Mathematics")) for q, t in {
        8 * s + 1: ("single_correct", "D", 4, f"{subj} – Section 1"),
        8 * s + 2: ("multi_correct", "A, C", 4, f"{subj} – Section 2"),
        8 * s + 3: ("multi_correct", "B", 4, f"{subj} – Section 2"),
        8 * s + 4: ("numerical", "4", 0, f"{subj} – Section 3"),
        8 * s + 5: ("numerical", "2.30 to 2.50", 0, f"{subj} – Section 3"),
        8 * s + 6: ("match_column", "B", 4, f"{subj} – Section 4"),
        8 * s + 7: ("numerical", "3.27", 0, f"{subj} – Section 5"),
        8 * s + 8: ("numerical", "3.46", 0, f"{subj} – Section 5"),
    }.items()}},
    "part_syllabus": {1: ("single_correct", "B", 4, "Physics – Section A"), 2: ("single_correct", "B", 4, "Physics – Section A"),
                      3: ("single_correct", "B", 4, "Physics – Section A"), 4: ("numerical", "25", 0, "Physics – Section B"),
                      5: ("numerical", "5", 0, "Physics – Section B")},
    "formula": {1: ("single_correct", "A", 4, "Physics – Section A"), 2: ("single_correct", "A", 4, "Physics – Section A"),
                3: ("numerical", "2", 0, "Physics – Section B")},
}

for name, build in BUILDERS.items():
    res = asyncio.run(analyze_pdf(build().bytes(), f"{name}.pdf"))
    assert res.needs_review_count == 0, (name, [(q.question_number, q.review_notes) for q in res.questions if q.needs_review])
    got = {q.question_number: q for q in res.questions}
    assert sorted(got) == sorted(EXPECT[name]), (name, sorted(got))
    for n, (qtype, key, nopts, sec) in EXPECT[name].items():
        q = got[n]
        where = f"{name} Q{n}"
        assert q.question_type == qtype, (where, q.question_type)
        assert (q.raw_answer or "") == key, (where, q.raw_answer)
        assert len(q.options) == nopts and all((o.text or o.image) for o in q.options), (where, q.options)
        assert q.section.startswith(sec), (where, q.section)
        assert q.text or q.question_image, (where, "statement missing")
        if q.text:   # the first line (same line as "Q1.") is kept
            assert not q.text[0].islower(), (where, q.text[:40])
    # paragraph questions carry the paragraph
    if name == "jee_advanced":
        assert all("A block of mass 2 kg" in got[n].text for n in (7, 8, 15, 16, 23, 24))
        assert "A block of mass" not in got[6].text and all("A block" not in o.text for o in got[6].options)

# answer styles from the guide
sys.path.insert(0, os.path.join(HERE, "tools"))
from make_sample_papers import Paper
p = Paper("ANSWER STYLES")
p.subject("Physics")
p.section("PHYSICS - SECTION A: MULTIPLE CHOICE QUESTIONS (SINGLE CORRECT)", "ONLY ONE option is correct.")
p.question(1, "Answer written with brackets.", ["a", "b", "c", "d"], "(B)")
p.question(2, "Answer written as Ans.", ["a", "b", "c", "d"], None); p.y -= 6; p.text("Ans. C", x=86); p.gap(6)
p.question(3, "This one says its own type [Multi-correct]", ["a", "b", "c", "d"], "A, D")
p.section("PHYSICS - SECTION B: NUMERICAL VALUE QUESTIONS", "NUMERICAL VALUE.")
p.question(4, "Two accepted values.", None, "41.5 or 42")
p.question(5, "Negative answer.", None, "-3.25")
r = {q.question_number: q for q in asyncio.run(analyze_pdf(p.bytes(), "styles.pdf")).questions}
assert (r[1].correct_answer, r[2].correct_answer) == (1, 2)
assert r[3].question_type == "multi_correct" and r[3].raw_answer == "A, D"
assert r[4].raw_answer == "41.5 or 42" and r[5].raw_answer == "-3.25", (r[4].raw_answer, r[5].raw_answer)

# numerical range keys (official JEE Advanced style) are scored as ranges
q = SimpleNamespace(question_type="numerical", raw_answer="2.30 to 2.50", correct_answer=None, positive_marks=4, negative_marks=0, marks=4)
assert evaluate_answer(q, None, "2.3")["marks"] == 4 and evaluate_answer(q, None, "2.45")["marks"] == 4
assert evaluate_answer(q, None, "2.51")["marks"] == 0 and evaluate_answer(q, None, "2.29")["kind"] == "wrong"
q2 = SimpleNamespace(question_type="numerical", raw_answer="-1.5", correct_answer=None, positive_marks=4, negative_marks=1, marks=4)
assert evaluate_answer(q2, None, "-1.5")["marks"] == 4 and evaluate_answer(q2, None, "1.5")["marks"] == -1
print("test_pdf_formats PASSED")
