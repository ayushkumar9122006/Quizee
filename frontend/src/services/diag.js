/**
 * Tiny event log for checking the tab-switch rule on a real phone.
 * Off by default. Turn on/off by tapping the QuiZee logo 5 times quickly;
 * the test screen then shows a "Log" button with what the phone reported.
 */
const KEY = 'quizee_diag'
const LOG = 'quizee_diag_log'

export function diagOn() {
  try { return localStorage.getItem(KEY) === '1' } catch { return false }
}

export function toggleDiag() {
  try {
    const on = !diagOn()
    localStorage.setItem(KEY, on ? '1' : '0')
    if (!on) localStorage.removeItem(LOG)
    return on
  } catch { return false }
}

export function diag(event, data = {}) {
  if (!diagOn()) return
  try {
    const list = JSON.parse(localStorage.getItem(LOG) || '[]')
    const t = new Date()
    list.push({ t: `${t.toLocaleTimeString('en-IN', { hour12: false })}.${String(t.getMilliseconds()).padStart(3, '0')}`, event, ...data })
    localStorage.setItem(LOG, JSON.stringify(list.slice(-150)))
    window.dispatchEvent(new Event('quizee-diag'))
  } catch {}
}

export function readDiag() {
  try { return JSON.parse(localStorage.getItem(LOG) || '[]') } catch { return [] }
}

export function clearDiag() {
  try { localStorage.removeItem(LOG); window.dispatchEvent(new Event('quizee-diag')) } catch {}
}
