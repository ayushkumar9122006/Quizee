/**
 * Import presets per test category (Phase 3). Each fills in sections, marking per
 * question type and duration as editable defaults on the "Bulk Import PDF" screen.
 * Official schemes change year to year, so every number stays editable.
 */
const SUBJECTS = ['Physics', 'Chemistry', 'Mathematics']

export const PRESETS = {
  jee_main: {
    label: 'JEE Main',
    hint: 'Physics, Chemistry, Maths · Section A (MCQ) + Section B (numerical) · +4 / −1 · 180 min',
    sections: SUBJECTS.flatMap(s => [`${s} – Section A`, `${s} – Section B`]),
    marks: { single_correct: [4, 1], multi_correct: [4, 2], numerical: [4, 1], match_column: [4, 1] },
    duration: { fixed: 180 },
  },
  part_syllabus: {
    label: 'Part syllabus',
    hint: 'Chapter tests · +4 / −1 · about 2.4 min per question',
    sections: ['Physics', 'Chemistry', 'Mathematics'],
    marks: { single_correct: [4, 1], multi_correct: [4, 2], numerical: [4, 1], match_column: [4, 1] },
    duration: { perQuestion: 2.4 },
  },
  // Latest JEE Advanced pattern (2024–25 papers). The official scheme changes a little every
  // year (matching list was +3 / −1 in 2024, numerical +3 or +4), so check the paper's own
  // instructions and edit here.
  jee_advanced: {
    label: 'JEE Advanced',
    hint: 'Single correct +3 / −1 · one or more correct +4, partial +3/+2/+1, −2 · numerical +4 / 0 · matching list +4 / −1 · 180 min · check the paper’s marking',
    sections: SUBJECTS.flatMap(s => [`${s} – Section 1`, `${s} – Section 2`, `${s} – Section 3`, `${s} – Section 4`]),
    marks: { single_correct: [3, 1], multi_correct: [4, 2], numerical: [4, 0], match_column: [4, 1] },
    duration: { fixed: 180 },
  },
  formula: {
    label: 'Formula',
    hint: 'Short revision tests · +1 / 0 · about 1 min per question',
    sections: ['Formula test'],
    marks: { single_correct: [1, 0], multi_correct: [1, 0], numerical: [1, 0], match_column: [1, 0] },
    duration: { perQuestion: 1 },
  },
}

export const MARK_TYPES = [
  ['single_correct', 'Single correct'],
  ['multi_correct', 'Multi-correct (partial)'],
  ['numerical', 'Numerical / integer'],
  ['match_column', 'Matching list'],
]

/** Duration for a question count; null when it can only be worked out after reading the PDF. */
export function presetDuration(category, questionCount = null) {
  const d = (PRESETS[category] || PRESETS.jee_main).duration
  if (d.fixed) return d.fixed
  if (!questionCount) return null
  return Math.max(1, Math.round(questionCount * d.perQuestion))
}

/** Marks for one question type ("match_column", "assertion_reason" use the single-correct marks). */
export function marksFor(marks, type) {
  return marks[type] || marks.single_correct
}

export function presetInstructions(marks) {
  const m = t => { const [p, n] = marksFor(marks, t); return `+${p} for a correct answer, ${n > 0 ? `−${n}` : 'no negative marks'} for a wrong one` }
  return 'Please read each question carefully before answering.\n\n' +
    `• Single Correct MCQ: select exactly ONE option (${m('single_correct')}).\n\n` +
    `• One or more correct options: select ALL correct options (${m('multi_correct')}).\n` +
    '  If you select only correct options but not all of them, you get +1 for each correct option selected.\n' +
    '  Leaving it unanswered gives 0.\n\n' +
    `• Numerical / integer answer: enter only the number, up to 2 decimal places, no units (${m('numerical')}).\n\n` +
    `• Matching list: choose the ONE option with the correct matches (${m('match_column')}).\n\n` +
    '• Check your answers carefully before submitting the test.'
}
