/** Requests & feedback: students send, the admin reads, sets a status and replies. */
import api from './api.js'

export async function sendFeedback({ kind, message, quizId = null, rating = null }) {
  const { data } = await api.post('/feedback', { kind, message, quiz_id: quizId || null, rating: rating || null })
  return data
}

export async function getMyFeedback() {
  const { data } = await api.get('/feedback/mine')
  return data
}

export async function getAllFeedback({ status = '', kind = '', page = 1 } = {}) {
  const { data } = await api.get('/feedback', { params: { status, kind, page } })
  return data
}

export async function updateFeedback(id, { status, reply } = {}) {
  const body = {}
  if (status !== undefined) body.status = status
  if (reply !== undefined) body.reply = reply
  const { data } = await api.patch(`/feedback/${id}`, body)
  return data
}

export async function deleteFeedback(id) {
  await api.delete(`/feedback/${id}`)
}
