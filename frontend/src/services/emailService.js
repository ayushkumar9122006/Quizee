import api from './api.js'

/** Admin: email students from the notice board (backend routers/broadcast.py) */
export async function getEmailSummary() {
  return (await api.get('/admin/email/summary')).data
}
export async function searchPeople(q = '') {
  return (await api.get('/admin/email/people', { params: { q } })).data
}
export async function previewEmail(data) {
  return (await api.post('/admin/email/preview', data)).data
}
export async function sendEmail(data) {
  return (await api.post('/admin/email/send', data)).data
}
export async function getEmailHistory() {
  return (await api.get('/admin/email/history')).data
}
export async function getEmailRun(id) {
  return (await api.get(`/admin/email/${id}`)).data
}
/** Anyone with the link from the email (no login) */
export async function unsubscribe(token, subscribe = false) {
  return (await api.post('/email/unsubscribe', { token, subscribe })).data
}
