/**
 * Progress analytics + chapter tagging API.
 */
import api from './api.js'

let syllabusCache = null

export async function getSyllabus() {
  if (syllabusCache) return syllabusCache
  const { data } = await api.get('/progress/syllabus')
  syllabusCache = data
  return data
}

const progressParams = (last, category) => ({ ...(last ? { last } : {}), ...(category ? { category } : {}) })

/** last: null (all tests) or 5 / 10 / 20 (latest N tests only); category: jee_main | part_syllabus | formula | jee_advanced (null = server picks) */
export async function getMyProgress(last = null, category = null) {
  const { data } = await api.get('/progress/me', { params: progressParams(last, category) })
  return data
}

/** Wrong / partly right answers of one test with the student's "why" tag. */
export async function getAttemptReasons(attemptId) {
  const { data } = await api.get(`/progress/attempts/${attemptId}/reasons`)
  return data
}

/** reason: one of the keys in components/Progress/WhyWrong.jsx REASONS (not 'guess'), or null (clear) */
export async function setAttemptReason(attemptId, questionId, reason) {
  const { data } = await api.put(`/progress/attempts/${attemptId}/reasons`, { question_id: questionId, reason })
  return data
}

export async function getAttemptReport(attemptId) {
  const { data } = await api.get(`/progress/attempts/${attemptId}/report`)
  return data
}

/** Admin student list, 50 per page: { students, page, pages, total, trend_counts } */
export async function getStudentsProgress({ page = 1, q = '', trend = '' } = {}) {
  const { data } = await api.get('/progress/students', { params: { page, q, trend } })
  return data
}

export async function getStudentProgress(studentId, last = null, category = null) {
  const { data } = await api.get(`/progress/students/${studentId}`, { params: progressParams(last, category) })
  return data
}

export async function getBatchInsights() {
  const { data } = await api.get('/progress/batch')
  return data
}

/** items: [{ key, text, subject }] → [{ key, subject, chapter, source, confidence }] */
export async function suggestChapters(items, useAi = true, onProgress = null) {
  const out = []
  // backend caps a request at 60 items; picture questions are read by AI first, so send fewer
  const size = items.some(it => it.image) ? 10 : 40
  for (let i = 0; i < items.length; i += size) {
    const { data } = await api.post('/progress/chapters/suggest', { items: items.slice(i, i + size), use_ai: useAi }, { timeout: 180000 })
    out.push(...data)
    if (onProgress) onProgress(out.length, items.length)
  }
  return out
}

/** Statement picture to send when a question has no text (AI reads it before tagging). */
export function tagImageFor(q) {
  if (questionTextForTagging(q).length >= 8) return null
  for (const v of [q.question_image, q.questionImage, q.image, q.diagram]) {
    if (typeof v === 'string' && (v.startsWith('data:image/') || v.startsWith('http'))) return v
  }
  return null
}

export async function saveQuizChapters(quizId, updates) {
  const { data } = await api.put(`/quizzes/${quizId}/chapters`, { updates })
  return data
}

export async function autoTagQuiz(quizId, overwriteSuggestions = false) {
  const { data } = await api.post(`/quizzes/${quizId}/chapters/auto-tag?overwrite_suggestions=${overwriteSuggestions}`, null, { timeout: 180000 })
  return data
}

export function questionTextForTagging(q) {
  if (q.tag_text) return String(q.tag_text).trim()
  const opts = (q.options || []).map(o => (typeof o === 'string' ? o : (o?.text || ''))).filter(Boolean)
  return [q.text || '', ...opts].join('\n').trim()
}

export const SUBJECT_COLORS = {
  Physics: '#2563eb',
  Chemistry: '#059669',
  Mathematics: '#d97706',
  Other: '#64748b',
}

export function inferSubjectFromSection(section) {
  const s = String(section || '').toLowerCase()
  if (/\bphy/.test(s)) return 'Physics'
  if (/\bchem/.test(s)) return 'Chemistry'
  if (/\bmath/.test(s)) return 'Mathematics'
  return null
}

// ── Target tracker ────────────────────────────────────────────────────────────
export async function getTarget() {
  const { data } = await api.get('/progress/target')
  return data
}

export async function setTarget(targetMarks) {
  const { data } = await api.put('/progress/target', { target_marks: targetMarks || null })
  return data
}

// Set / correct answer keys; the backend re-scores every submitted attempt
export async function saveAnswerKeys(quizId, updates) {
  const { data } = await api.put(`/quizzes/${quizId}/answer-keys`, { updates }, { timeout: 120000 })
  return data
}

// ── Streaks, daily goal, badges, most improved ────────────────────────────────
export async function getStreak() {
  const { data } = await api.get('/progress/streak')
  return data
}

export async function setDailyGoal(dailyGoal) {
  const { data } = await api.put('/progress/daily-goal', { daily_goal: dailyGoal })
  return data
}

export async function getBadges() {
  const { data } = await api.get('/progress/badges')
  return data
}

export async function getMostImproved(limit = 10) {
  const { data } = await api.get(`/progress/leaderboard/improved?limit=${limit}`)
  return data
}

export async function getStudentMotivation(studentId) {
  const { data } = await api.get(`/progress/students/${studentId}/motivation`)
  return data
}
