import { useEffect, useState } from 'react'
import { getMyProgress, getStudentProgress } from '../../services/progressService.js'
import ProgressDashboard from './ProgressDashboard.jsx'
import { Loading, ErrorBox } from './ui.jsx'

/** Loads progress (own, or a given student's for admins) and renders the dashboard. */
export default function MyProgress({ studentId = null, onBack, title, onPractice, onNotebook, onSyllabus }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [last, setLast] = useState(null)   // null = all tests, else 5 / 10 / 20
  const [busy, setBusy] = useState(false)
  const [category, setCategory] = useState(null)   // null = server picks (JEE Main first)

  const load = async (quiet = false, n = last, cat = category) => {
    setError(null)
    if (!quiet) setData(null)
    try {
      setData(studentId ? await getStudentProgress(studentId, n, cat) : await getMyProgress(n, cat))
    } catch (e) {
      setError(e?.response?.data?.detail || 'Could not load progress.')
    }
  }
  useEffect(() => { setLast(null); setCategory(null); load(false, null, null) }, [studentId]) // eslint-disable-line react-hooks/exhaustive-deps

  const changeLast = async (n) => {
    if (n === last) return
    setLast(n); setBusy(true)
    try { await load(true, n) } finally { setBusy(false) }
  }
  // Each test type has its own progress (a 25-question formula test is not mixed with full papers)
  const changeCategory = async (cat) => {
    if (cat === (category || data?.category)) return
    setCategory(cat); setLast(null); setBusy(true)
    try { await load(true, null, cat) } finally { setBusy(false) }
  }

  if (error) return <div style={{ maxWidth: 'var(--page-max)', margin: '2rem auto', padding: '0 1.5rem' }}><button className="btn-ghost" onClick={onBack}>← Back</button><div style={{ marginTop: 12 }}><ErrorBox text={error} onRetry={load} /></div></div>
  if (!data) return <Loading text="Analysing all tests…" />
  return (
    <ProgressDashboard
      data={data}
      onBack={onBack}
      adminView={Boolean(studentId)}
      onReload={() => load(true)}
      last={last}
      onLast={changeLast}
      onCategory={changeCategory}
      busy={busy}
      onPractice={studentId ? null : onPractice}
      onNotebook={studentId ? null : onNotebook}
      onSyllabus={studentId ? null : onSyllabus}
      title={title || (studentId ? `${data.student?.name || 'Student'}: Progress` : 'My Progress')}
    />
  )
}
