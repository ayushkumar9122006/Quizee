/** Admin users and the test planner. */
import api from './api.js'

export async function listUsers({ page = 1, q = '', role = '' } = {}) {
  const { data } = await api.get('/admin/users', { params: { page, q, role } })
  return data
}

export async function deleteUser(userId) {
  const { data } = await api.delete(`/admin/users/${userId}`)
  return data
}

export async function listTestPlans() {
  const { data } = await api.get('/test-plans')
  return data
}

export async function uploadTestPlan({ title, audience, note, file }) {
  const form = new FormData()
  form.append('title', title)
  form.append('audience', audience)
  form.append('note', note || '')
  if (file) form.append('file', file)
  const { data } = await api.post('/test-plans', form, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000 })
  return data
}

export async function deleteTestPlan(id) {
  await api.delete(`/test-plans/${id}`)
}

/** Opens the plan's file in a new tab (the tab is opened inside the click so phones don't block it). */
export async function openTestPlanFile(plan) {
  const win = window.open('', '_blank')
  try {
    const res = await api.get(`/test-plans/${plan.id}/file`, { responseType: 'blob' })
    const url = window.URL.createObjectURL(new Blob([res.data], { type: plan.file_type || res.data.type }))
    if (win) win.location.href = url
    else window.location.href = url
  } catch (e) {
    if (win) win.close()
    throw e
  }
}
