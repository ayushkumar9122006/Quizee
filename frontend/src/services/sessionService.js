import api from './api.js'

export async function submitAttempt(sessionId, answers, timeTakenSec, auto = false) {
  /**
   * answers: array of { question_id, selected_option (0-based or null), time_taken_sec }
   */
  const { data } = await api.post(
    `/sessions/${sessionId}/submit?auto=${auto}`,
    { answers, time_taken_sec: timeTakenSec }
  )
  return data
}

export async function autosaveAttempt(sessionId, answers, timeTakenSec) {
  const { data } = await api.put(`/sessions/${sessionId}/autosave`, { answers, time_taken_sec: Math.round(timeTakenSec || 0) }, { timeout: 15000 })
  return data
}

export async function getLeaderboard(sessionId) {
  const { data } = await api.get(`/sessions/${sessionId}/leaderboard`)
  return data
}

export async function getAnalytics(sessionId) {
  const { data } = await api.get(`/sessions/${sessionId}/analytics`)
  return data
}

export async function getMyAttempts() {
  const { data } = await api.get('/sessions/attempts/my')
  return data
}

export async function downloadResponseSheetPdf(attemptId, quizTitle = 'quiz') {
  const response = await api.get(`/sessions/attempts/${attemptId}/response-sheet-pdf`, {
    responseType: 'blob',
  })
  const blob = new Blob([response.data], { type: 'application/pdf' })
  const url = window.URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  const safeTitle = (quizTitle || 'quiz').replace(/[^a-zA-Z0-9_\-]/g, '_').slice(0, 30)
  a.download = `response_sheet_${safeTitle}_${(attemptId || '').slice(0, 8)}.pdf`
  document.body.appendChild(a)
  a.click()
  setTimeout(() => {
    window.URL.revokeObjectURL(url)
    if (a.parentNode) {
      a.parentNode.removeChild(a)
    }
  }, 100)
}

/** Save the tab-switch strike count; the server keeps the highest value (max 3). */
export async function saveStrikes(sessionId, count) {
  const { data } = await api.put(`/sessions/${sessionId}/strikes`, { count }, { timeout: 15000 })
  return data
}
