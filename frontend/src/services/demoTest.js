// Built-in demo test for first-time students: runs only in the browser (nothing is sent to the
// server, no rank / history / progress). Same exam screen as a real test.

const Q = (section, text, options, correct, explanation) => ({
  section, subject: section, text, options, correct, explanation,
  question_type: 'single_correct', marks: 4, positive_marks: 4, negative_marks: 1,
})
const N = (section, text, value, explanation) => ({
  section, subject: section, text, options: [], correct: null, raw_answer: String(value), explanation,
  question_type: 'numerical', marks: 4, positive_marks: 4, negative_marks: 0,
})

// JEE Main order: Mathematics, Physics, Chemistry
export const DEMO_QUESTIONS = [
  Q('Mathematics', 'What is the sum of the roots of x² − 5x + 6 = 0?',
    ['−5', '6', '−6', '5'], 3, 'Sum of roots = −b/a = 5 (the roots are 2 and 3).'),
  N('Mathematics', 'Find the value of the integral ∫₀¹ 2x dx. (Type the number.)',
    1, '∫₀¹ 2x dx = [x²]₀¹ = 1.'),
  Q('Physics', 'A ball is thrown straight up with a speed of 20 m/s. Taking g = 10 m/s², what is the greatest height it reaches?',
    ['10 m', '20 m', '40 m', '80 m'], 1, 'h = v² / 2g = 400 / 20 = 20 m.'),
  N('Physics', 'Resistors of 6 Ω and 3 Ω are connected in parallel. What is their equivalent resistance in ohms? (Type the number.)',
    2, '1/R = 1/6 + 1/3 = 1/2, so R = 2 Ω.'),
  Q('Chemistry', 'How many moles are there in 22 g of CO₂? (C = 12, O = 16)',
    ['0.5', '1', '0.25', '2'], 0, 'Molar mass of CO₂ = 44 g/mol, so 22 / 44 = 0.5 mol.'),
  Q('Chemistry', 'Which element has the highest electronegativity?',
    ['Oxygen', 'Nitrogen', 'Fluorine', 'Chlorine'], 2, 'Fluorine is the most electronegative element (3.98 on the Pauling scale).'),
].map((q, i) => ({ ...q, id: `demo-q${i + 1}` }))

export const DEMO_MINUTES = DEMO_QUESTIONS.length   // 1 minute per question

export function makeDemoQuiz() {
  const sec = DEMO_MINUTES * 60
  return {
    id: `demo-${Date.now()}`,
    isDemo: true,
    title: 'Demo Test (practice only)',
    questions: DEMO_QUESTIONS,
    savedAnswers: [],
    savedTabSwitches: 0,
    effectiveDurationSec: sec,
    effectiveDeadline: new Date(Date.now() + sec * 1000).toISOString(),
    timePerQ: 60,
  }
}

// Old demo runs left in the browser (closed mid-way) are removed before a new one starts
export function clearOldDemoRuns() {
  try {
    Object.keys(localStorage).filter(k => k.startsWith('quizee_attempt_') && k.includes('_demo-'))
      .forEach(k => localStorage.removeItem(k))
  } catch {}
}

function isGiven(q, a) {
  if (a === undefined || a === null) return false
  if (q.question_type === 'numerical') return String(a).trim() !== ''
  return true
}

export function gradeDemo(answers = {}) {
  let score = 0, correct = 0, wrong = 0, skipped = 0
  const rows = DEMO_QUESTIONS.map((q, i) => {
    const a = answers[i]
    let status
    if (!isGiven(q, a)) status = 'skipped'
    else if (q.question_type === 'numerical') {
      status = Math.abs(parseFloat(a) - parseFloat(q.raw_answer)) < 0.01 ? 'correct' : 'wrong'
    } else status = a === q.correct ? 'correct' : 'wrong'
    if (status === 'correct') { correct++; score += q.positive_marks }
    else if (status === 'wrong') { wrong++; score -= q.negative_marks }
    else skipped++
    const fmt = v => (q.question_type === 'numerical' ? String(v) : `(${'ABCD'[v]}) ${q.options[v]}`)
    return {
      n: i + 1, section: q.section, text: q.text, status, explanation: q.explanation,
      yours: isGiven(q, a) ? fmt(a) : '—',
      right: q.question_type === 'numerical' ? q.raw_answer : fmt(q.correct),
    }
  })
  const max = DEMO_QUESTIONS.reduce((s, q) => s + q.positive_marks, 0)
  return { score, max, correct, wrong, skipped, rows }
}
