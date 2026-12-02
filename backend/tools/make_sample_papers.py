"""
Sample question papers in the format QuiZee's PDF importer reads best — one per test category.

    python tools/make_sample_papers.py            → writes docs/pdf-format/sample_*.pdf

The same builders are used by test_pdf_formats.py, which imports every sample and checks
each question's type, options, answer key and section. See docs/pdf-format/PDF_FORMAT_GUIDE.
"""
import os
import pymupdf

LEFT, TOP, LINE, WIDTH = 50, 60, 17, 495


class Paper:
    def __init__(self, title):
        self.doc = pymupdf.open()
        self.page = None
        self.y = 0
        self._new_page()
        self.text(title, bold=True, size=15)
        self.gap(6)

    def _new_page(self):
        self.page = self.doc.new_page(width=595, height=842)
        self.y = TOP

    def _room(self, h):
        if self.y + h > 800:
            self._new_page()

    def gap(self, h=8):
        self.y += h

    def text(self, t, bold=False, size=11, x=LEFT):
        self._room(LINE)
        self.page.insert_text((x, self.y), t, fontsize=size, fontname="hebo" if bold else "helv")
        self.y += LINE + (size - 11)

    def para(self, t, x=LEFT, size=11):
        """Wrapped plain text."""
        words, line = t.split(), ""
        for w in words:
            if pymupdf.get_text_length(line + " " + w, fontname="helv", fontsize=size) > WIDTH - (x - LEFT):
                self.text(line.strip(), x=x, size=size)
                line = ""
            line += " " + w
        if line.strip():
            self.text(line.strip(), x=x, size=size)

    def subject(self, name):
        self.gap(6)
        self.text(name.upper(), bold=True, size=13)

    def section(self, heading, *instructions):
        self.gap(4)
        self.text(heading, bold=True)
        for ins in instructions:
            self.para("• " + ins, size=10)
        self.gap(4)

    def question(self, num, statement, options=None, answer=None, figure=False):
        """Q number in bold, statement, options (A)–(D) each on its own line, then 'Answer: …'."""
        self._room(LINE * (3 + len(options or [])))
        self.page.insert_text((LEFT, self.y), f"Q{num}.", fontsize=11, fontname="hebo")
        first = True
        words, line = statement.split(), ""
        for w in words:
            if pymupdf.get_text_length(line + " " + w, fontname="helv", fontsize=11) > WIDTH - 36:
                self.page.insert_text((LEFT + 36, self.y), line.strip(), fontsize=11, fontname="helv")
                self.y += LINE
                self._room(LINE)
                line = ""
            line += " " + w
        self.page.insert_text((LEFT + 36, self.y), line.strip(), fontsize=11, fontname="helv")
        self.y += LINE
        if figure:   # a simple diagram: becomes the question's figure
            self._room(80)
            r = pymupdf.Rect(LEFT + 60, self.y, LEFT + 220, self.y + 60)
            self.page.draw_rect(r, color=(0, 0, 0), width=1)
            self.page.draw_line(r.tl, r.br, color=(0, 0, 0), width=1)
            self.page.insert_text((r.x1 + 6, r.y0 + 34), "Fig. 1", fontsize=9, fontname="helv")
            self.y += 72
        for i, o in enumerate(options or []):
            self.text(f"({'ABCD'[i]}) {o}", x=LEFT + 36)
        if answer is not None:
            self.text(f"Answer: {answer}", x=LEFT + 36)
        self.gap(6)

    def paragraph(self, header, passage):
        self.text(header, bold=True)
        self.para(passage)
        self.gap(4)

    def save(self, path):
        self.doc.save(path, garbage=3, deflate=True)
        return path

    def bytes(self):
        return self.doc.tobytes()


MCQ_RULE = "Each question has FOUR options. ONLY ONE of these four options is the correct answer."
MULTI_RULE = "Each question has FOUR options. ONE OR MORE THAN ONE of these four options is (are) the correct answer(s)."
NUM_RULE = "The answer to each question is a NUMERICAL VALUE. Enter the value (up to 2 decimal places)."
INT_RULE = "The answer to each question is a NON-NEGATIVE INTEGER."
MATCH_RULE = "Each question has two lists, List-I and List-II, and FOUR options. ONLY ONE option is correct."


def jee_main():
    p = Paper("JEE MAIN MOCK TEST 1  (180 minutes, 300 marks)")
    n = 1
    for subj in ("Physics", "Chemistry", "Mathematics"):
        p.subject(subj)
        p.section(f"{subj.upper()} - SECTION A: MULTIPLE CHOICE QUESTIONS (SINGLE CORRECT)", MCQ_RULE, "Marks: +4 correct, -1 wrong.")
        p.question(n, f"A sample {subj.lower()} question with a single correct option. Which option is correct?",
                   ["first option", "second option", "third option", "fourth option"], "B"); n += 1
        p.question(n, "Given below are two statements. Statement I: the first claim. Statement II: the second claim. Choose the correct answer.",
                   ["Both statements are true", "Both statements are false", "Statement I is true but Statement II is false",
                    "Statement I is false but Statement II is true"], "A", figure=(subj == "Physics")); n += 1
        p.question(n, "Assertion (A): an example assertion. Reason (R): an example reason. Choose the correct option.",
                   ["Both A and R are true and R is the correct explanation of A", "Both A and R are true but R is not the correct explanation of A",
                    "A is true but R is false", "A is false but R is true"], "C"); n += 1
        p.section(f"{subj.upper()} - SECTION B: NUMERICAL VALUE QUESTIONS", NUM_RULE, "Marks: +4 correct, -1 wrong.")
        p.question(n, "The answer to this question is a whole number. Find its value.", None, "25"); n += 1
        p.question(n, "The answer to this question has decimals. Find its value.", None, "2.5"); n += 1
    return p


def jee_advanced():
    p = Paper("JEE ADVANCED MOCK - PAPER 1  (180 minutes)")
    n = 1
    for subj in ("Physics", "Chemistry", "Mathematics"):
        p.subject(subj)
        p.section("SECTION 1 (Maximum Marks: 12)", "This section contains FOUR (04) questions.", MCQ_RULE,
                  "Full Marks: +3 if ONLY the correct option is chosen; Zero Marks: 0 if unanswered; Negative Marks: -1 in all other cases.")
        p.question(n, f"A {subj.lower()} question with exactly one correct option.", ["option one", "option two", "option three", "option four"], "D"); n += 1
        p.section("SECTION 2 (Maximum Marks: 12)", "This section contains THREE (03) questions.", MULTI_RULE,
                  "Full Marks: +4 if all correct options are chosen; Partial Marks: +3, +2 or +1 for each correct option chosen when no wrong option is chosen; Negative Marks: -2 in all other cases.")
        p.question(n, "A question with more than one correct option.", ["correct one", "wrong one", "correct two", "wrong two"], "A, C"); n += 1
        p.question(n, "A one-or-more-correct question whose key has only one correct option.", ["wrong", "correct", "wrong", "wrong"], "B"); n += 1
        p.section("SECTION 3 (Maximum Marks: 24)", "This section contains SIX (06) questions.", INT_RULE + " Full Marks: +4; Zero Marks: 0 in all other cases.")
        p.question(n, "An integer answer question.", None, "4"); n += 1
        p.question(n, "A numerical answer question where the official key accepts a range.", None, "2.30 to 2.50"); n += 1
        p.section("SECTION 4 (Maximum Marks: 12)", "This section contains FOUR (04) Matching List Sets.", MATCH_RULE,
                  "Full Marks: +3 if ONLY the correct option is chosen; Negative Marks: -1 in all other cases.")
        p.question(n, "Match each entry in List-I to the correct entry in List-II. List-I: (P) first item (Q) second item (R) third item (S) fourth item. "
                      "List-II: (1) one (2) two (3) three (4) four (5) five.",
                   ["P-3, Q-1, R-4, S-2", "P-2, Q-3, R-1, S-4", "P-1, Q-2, R-3, S-5", "P-4, Q-5, R-2, S-1"], "B"); n += 1
        p.section("SECTION 5 (Maximum Marks: 12)", "This section contains TWO (02) paragraphs. Based on each paragraph, there are TWO (02) questions.",
                  NUM_RULE)
        p.paragraph(f"Paragraph for Questions {n} and {n + 1}",
                    "A block of mass 2 kg slides down a rough incline of angle 30 degrees. The coefficient of friction is 0.2. Take g = 10 m/s2.")
        p.question(n, "The acceleration of the block (in m/s2) is", None, "3.27"); n += 1
        p.question(n, "The friction force on the block (in N) is", None, "3.46"); n += 1
    return p


def part_syllabus():
    p = Paper("PHYSICS PART TEST - KINEMATICS AND LAWS OF MOTION")
    p.subject("Physics")
    p.section("PHYSICS - SECTION A: MULTIPLE CHOICE QUESTIONS (SINGLE CORRECT)", MCQ_RULE)
    for n in range(1, 4):
        p.question(n, f"Kinematics question {n}: a body moves with uniform acceleration. Which statement is correct?",
                   ["it moves with constant velocity", "its velocity changes uniformly", "it is at rest", "its acceleration changes"], "B")
    p.section("PHYSICS - SECTION B: NUMERICAL VALUE QUESTIONS", NUM_RULE)
    p.question(4, "A car accelerates from rest at 2 m/s2 for 5 s. Find the distance covered (in m).", None, "25")
    p.question(5, "A ball is thrown up at 10 m/s. Find the maximum height (in m). Take g = 10 m/s2.", None, "5")
    return p


def formula():
    p = Paper("FORMULA TEST - OPTICS (1 mark each, no negative marking)")
    p.subject("Physics")
    p.section("PHYSICS - SECTION A: MULTIPLE CHOICE QUESTIONS (SINGLE CORRECT)", MCQ_RULE)
    p.question(1, "The lens formula is", ["1/v - 1/u = 1/f", "1/v + 1/u = 1/f", "v - u = f", "v + u = f"], "A")
    p.question(2, "The magnification of a mirror is", ["-v/u", "v/u", "u/v", "-u/v"], "A")
    p.section("PHYSICS - SECTION B: NUMERICAL VALUE QUESTIONS", NUM_RULE)
    p.question(3, "The power (in dioptre) of a lens of focal length 0.5 m is", None, "2")
    return p


BUILDERS = {"jee_main": jee_main, "jee_advanced": jee_advanced, "part_syllabus": part_syllabus, "formula": formula}


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "pdf-format")
    os.makedirs(out, exist_ok=True)
    for name, build in BUILDERS.items():
        print(build().save(os.path.join(out, f"sample_{name}.pdf")))
