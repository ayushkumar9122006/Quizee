// Subject order on the test screen. JEE Main (NTA computer-based test) shows Mathematics,
// then Physics, then Chemistry. JEE Advanced keeps the order of its own paper.
const RANK = { mathematics: 0, physics: 1, chemistry: 2 }

export function subjectKey(q) {
  const s = `${q.subject || ''} ${q.section || ''}`.toLowerCase()
  if (/\bmath/.test(s)) return 'mathematics'
  if (/\bphys/.test(s)) return 'physics'
  if (/\bchem/.test(s)) return 'chemistry'
  return null
}

/** Questions in exam order for this test category (stable: order inside a subject is kept). */
export function examOrder(questions = [], category = 'jee_main') {
  if (category === 'jee_advanced') return questions
  const rank = q => { const k = subjectKey(q); return k ? RANK[k] : 3 }
  return questions.map((q, i) => [q, i]).sort((a, b) => rank(a[0]) - rank(b[0]) || a[1] - b[1]).map(x => x[0])
}
