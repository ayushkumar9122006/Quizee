/**
 * My Syllabus: the student's own Done / Half done / Not started mark for every chapter.
 * Analytics use it to keep chapters not started yet out of weak chapters and mistakes.
 */
import api from './api.js'

export const SYLLABUS_STATUSES = [
  { key: 'done', label: 'Done', short: 'Done', color: '#047857', bg: '#d1fae5', border: '#6ee7b7' },
  { key: 'half', label: 'Half done', short: 'Half', color: '#92400e', bg: '#fef3c7', border: '#fcd34d' },
  { key: 'not_started', label: 'Not started', short: 'Not started', color: '#475569', bg: '#f1f5f9', border: '#cbd5e1' },
]

export async function getMySyllabus() {
  const { data } = await api.get('/syllabus/me')
  return data
}

/** items: [{ subject, chapter, status: done | half | not_started | unset }]; source: student | suggestion | after_test */
export async function setMySyllabus(items, source = 'student') {
  const { data } = await api.put('/syllabus/me', { items, source })
  return data
}

export async function getStudentSyllabus(studentId) {
  const { data } = await api.get(`/syllabus/students/${studentId}`)
  return data
}
