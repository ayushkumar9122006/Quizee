# QuiZee: how to make a question-paper PDF that imports perfectly

Follow these rules and every question comes in with the right type, options, answer key,
section and marks, with nothing left to fix on the review screen. A sample paper for each test
type is in this folder (`sample_jee_main.pdf`, `sample_jee_advanced.pdf`,
`sample_part_syllabus.pdf`, `sample_formula.pdf`). Copy their layout.

Make the paper in **Word, Google Docs or LaTeX** and use **File → Download / Save as → PDF**.
Never scan or photograph a printed paper (scans have no text to read).

---

## 1. Rules for every paper

| # | Rule | Example |
|---|------|---------|
| 1 | **Subject heading** alone on its own line, in capitals | `PHYSICS` · `CHEMISTRY` · `MATHEMATICS` |
| 2 | **Section heading** on its own line, starting with `SECTION` + letter or number | `PHYSICS - SECTION A: MULTIPLE CHOICE QUESTIONS (SINGLE CORRECT)` or `SECTION 2 (Maximum Marks: 12)` |
| 3 | Say the **question type** in the section heading *or* in a line just below it (see the words in section 2) | `• ONE OR MORE THAN ONE of these four options is (are) correct.` |
| 4 | **Question number** at the start of the line, written `Q1.` and in **bold**. The text can start on the same line | **Q1.** A ball is thrown up… |
| 5 | Number questions **1, 2, 3 … through the whole paper**. Don't restart at 1 for each subject | Physics Q1–Q25, Chemistry Q26–Q50 … |
| 6 | **Options** each on their own line, starting `(A)` `(B)` `(C)` `(D)`, all at the same left edge | `(A) 10 m/s` |
| 7 | **Answer line** right after the options (or after the question, for numerical) | `Answer: B` |
| 7a | Optional **chapter line** right under the answer. The chapter is set from it; questions without it get a chapter from the AI | `Chapter: Kinematics` |
| 8 | Write **maths with the equation editor** (Word Equation, MathType, Google Docs equation, LaTeX). It is kept as a sharp image, exactly as typed | |
| 9 | Insert **diagrams as pictures** inside the question (between the question text and the options) | |
| 10 | Keep **page headers and footers short** (page number, test name). Never start them with `Q` + a number | |

### Answer line formats

| Question type | Write | Notes |
|---|---|---|
| Single correct | `Answer: B` | `Answer: (B)` and `Ans. B` also work |
| One or more correct | `Answer: A, C` | A single letter is fine in a "one or more correct" section: `Answer: B` |
| Numerical / integer | `Answer: 2.5` | Up to 2 decimals. Students within ±0.01 are marked correct |
| Numerical with a range | `Answer: 2.30 to 2.50` | Any value in the range is correct (official JEE Advanced keys) |
| Two accepted values | `Answer: 41.5 or 42` | |
| Matching list | `Answer: B` | The option with the correct matches |

Answers must be **under each question**. An answer-key table at the end of the paper is not
read; if your paper has one, add the keys on the review screen after importing.

### Chapter line (optional, recommended)

Put `Chapter: <name>` on its own line under the answer line. It sets the question's chapter for
students' weak-chapter analysis, and it always wins over the AI. Questions without it are tagged by
the AI on the review screen.

- Use the chapter names from the JEE syllabus list (the "Chapter" menu on the review screen), for
  example `Chapter: Laws of Motion`, `Chapter: Chemical Kinetics`, `Chapter: Definite Integration`.
- Common NCERT / coaching names also work: `Motion in a Plane` → Kinematics, `Units & Dimensions` →
  Units and Measurements, `GOC` → General Organic Chemistry, `Parabola` → Conic Sections,
  `Thermodynamics` under Chemistry → Chemical Thermodynamics. Small spelling slips are fine.
- A name that is not in the syllabus list is left empty and the card says "please pick it".
- `Chapter - Kinematics` and `Chapter name: Kinematics` also work.

### Solution (optional)

Put a line `Solution` (alone on its line) under the answer / chapter line and write the worked
solution below it, up to the next question. It is saved as a picture (maths stays exact) and students
see it under the question after they submit (and in the downloaded response sheet). `Sol.` /
`Explanation` headings also work. The `Answer: (B) …` line may be the last line of the solution
(only the letter at the start is read as the key; for numerical questions the first number).
Section banners may use a dot: `Physics · Section B (Numerical)`. A running page header such as
`JEE MAIN MOCK TEST 2 · Detailed Solutions   Physics` and page numbers are left out automatically.
This is the recommended way: one PDF with questions + solutions, imported with **Bulk Import PDF**.
The chapter can also be a tag on the question's own line: `Q1.  Chapter: Units and Measurements`
(statement on the next line); it is saved as the confirmed chapter and never shown in the question.

For a test that is already uploaded, use **Add solutions from PDF** on the test card: a solution PDF in
this same layout (`Q1.` … with a `Solution` heading) is cut question by question; a PDF with only
`Q1.` + solution (no heading) also works. You can keep the same PDF as the downloadable Solution PDF.

---

## 2. Words that set the question type

Put one of these in the **section heading** or in the **instruction lines right under it**.
Every question in that section gets that type.

| Type | Words QuiZee looks for |
|---|---|
| Single correct MCQ | `SINGLE CORRECT`, `ONLY ONE … correct`, `MULTIPLE CHOICE QUESTIONS`, `MCQ` |
| One or more correct | `ONE OR MORE THAN ONE`, `MORE THAN ONE`, `MULTIPLE CORRECT`, `MULTI-CORRECT` |
| Numerical value | `NUMERICAL VALUE`, `NUMERICAL`, `INTEGER`, `NON-NEGATIVE INTEGER` |
| Matching list | `List-I` and `List-II`, `MATCHING LIST`, `MATCH THE` |
| Assertion–Reason | the question itself says `Assertion (A): …  Reason (R): …` |

A single question can also say its own type: `[Numerical]`, `[Multi-correct]` at the end of its text.

---

## 3. Paper layout for each test type

### JEE Main (full syllabus), category **JEE Main**

```
JEE MAIN MOCK TEST 1
PHYSICS
PHYSICS - SECTION A: MULTIPLE CHOICE QUESTIONS (SINGLE CORRECT)
Q1. …question…                       ← 20 questions
(A) …  (B) …  (C) …  (D) …           ← each on its own line
Answer: B
Chapter: Kinematics                  ← optional
PHYSICS - SECTION B: NUMERICAL VALUE QUESTIONS
Q21. …question…                      ← 5 questions
Answer: 25
Chapter: Units and Measurements      ← optional
CHEMISTRY  … same, Q26–Q50
MATHEMATICS … same, Q51–Q75
```

| Section | Questions per subject | Marking | Time |
|---|---|---|---|
| A: single correct MCQ | 20 | +4 / −1 | 180 min for 75 questions, 300 marks |
| B: numerical value | 5 | +4 / −1 | |

"Statement I / Statement II" and "Assertion / Reason" questions are written like normal MCQs with
four options.

### JEE Advanced (full syllabus), category **JEE Advanced**

One PDF per paper (Paper 1 and Paper 2 are two tests). For each subject:

```
PHYSICS
SECTION 1 (Maximum Marks: 12)
• This section contains FOUR (04) questions.
• Each question has FOUR options. ONLY ONE of these four options is the correct answer.
Q1. …  (A)…(D)  Answer: D
SECTION 2 (Maximum Marks: 12)
• Each question has FOUR options. ONE OR MORE THAN ONE of these four options is (are) correct.
Q5. …  (A)…(D)  Answer: A, C
SECTION 3 (Maximum Marks: 24)
• The answer to each question is a NON-NEGATIVE INTEGER.       (or: a NUMERICAL VALUE)
Q8. …  Answer: 4            (range: Answer: 2.30 to 2.50)
SECTION 4 (Maximum Marks: 12)
• Each question has two lists, List-I and List-II, and FOUR options. ONLY ONE option is correct.
Q14. Match List-I with List-II …  [List-I and List-II as a table]
(A) P-3, Q-1, R-4, S-2   (B) …   Answer: B
SECTION (paragraph questions)
• … a NUMERICAL VALUE.                      (or ONLY ONE … correct, for MCQ paragraphs)
Paragraph for Questions 16 and 17
…paragraph text (maths and figures are fine)…
Q16. …  Answer: 3.27
Q17. …  Answer: 3.46
```

| Question type | Marking QuiZee uses (editable on the import screen) |
|---|---|
| Single correct | +3 / −1 |
| One or more correct | +4 all correct; +3 / +2 / +1 (one per correct option chosen, no wrong one); −2 any wrong; 0 blank |
| Numerical / integer | +4 / 0 |
| Matching list | +4 / −1 (it was +3 / −1 in 2024; check your paper) |
| Paragraph questions | the marks of their type (numerical or single correct) |

The official scheme changes a little every year. Always compare with the marking printed in your
paper's instructions and change the numbers on the import screen if they differ. Time: 180 min
per paper.

### Part syllabus, category **Part syllabus**

Same layout as JEE Main, for the chapters you are testing (one or more subjects).

| Section | Marking | Time |
|---|---|---|
| A: single correct MCQ | +4 / −1 | about 2.4 min per question (worked out automatically) |
| B: numerical value | +4 / −1 | |

### Formula test, category **Formula**

Short revision tests. Same layout, usually one subject.

| Section | Marking | Time |
|---|---|---|
| A: single correct MCQ | +1 / 0 | about 1 min per question |
| B: numerical value | +1 / 0 | |

---

## 4. Before you upload

- Open the PDF and try to **select a word**. If you can't, it is a scan: export it again from Word / Docs.
- Question numbers are unique and in order, and every question has its `Answer:` line.
- On QuiZee: **Bulk Import PDF** → choose the **category** → check title, time and marking →
  **Extract Questions** → look at the questions under **Needs review** (if any) → **Import**.

## 5. If a question lands in "Needs review"

| Message | What to fix in the paper next time |
|---|---|
| Question statement text is missing | The question number is not `Q12.` at the start of a line |
| Expected ≥ 2 options | Options are not each on their own line starting `(A)` |
| Printed correct answer could not be verified | The `Answer:` line is missing or not right under the question |
| Printed numerical answer could not be verified | The numerical `Answer:` has no number |
| An option came out empty | An option is only a picture or equation that was not exported. Re-export the PDF |
