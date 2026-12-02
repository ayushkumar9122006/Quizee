import { useEffect, useState } from 'react'
import { getDeleteInfo } from '../../services/quizService.js'

/**
 * Confirmation before permanently deleting a test. Shows how many students'
 * results will be erased and asks the admin to type the test name.
 */
export default function DeleteQuizModal({ quiz, onConfirm, onClose }) {
  const [info, setInfo] = useState(null)
  const [loadErr, setLoadErr] = useState(null)
  const [typed, setTyped] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)

  useEffect(() => {
    getDeleteInfo(quiz.id).then(setInfo).catch(e => setLoadErr(e?.response?.data?.detail || 'Could not load details.'))
  }, [quiz.id])

  const title = (info?.title ?? quiz.title ?? '').trim()
  const matches = typed.trim() === title && title !== ''

  const submit = async () => {
    if (!matches || busy) return
    setBusy(true)
    setErr(null)
    try {
      await onConfirm()
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Delete failed. Please try again.')
      setBusy(false)
    }
  }

  return (
    <div role="dialog" aria-modal="true" style={{ position: 'fixed', inset: 0, background: 'rgba(10,10,25,.6)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 600, padding: 16 }}>
      <div style={{ background: '#fff', borderRadius: 18, padding: '1.5rem', maxWidth: 440, width: '100%', boxShadow: '0 20px 60px rgba(0,0,0,.3)' }}>
        <h3 style={{ margin: '0 0 6px', fontSize: 18, fontWeight: 800, color: '#991b1b' }}>Delete this test permanently?</h3>
        <p style={{ margin: '0 0 12px', fontSize: 13.5, color: '#374151', fontWeight: 700 }}>{quiz.title}</p>

        {!info && !loadErr && <p style={{ fontSize: 13, color: '#6b7280' }}>Checking what will be deleted…</p>}
        {loadErr && <p style={{ fontSize: 13, color: '#dc2626' }}>⚠ {loadErr}</p>}
        {info && (
          <ul style={{ margin: '0 0 14px', paddingLeft: 18, fontSize: 13.5, color: '#374151', lineHeight: 1.7 }}>
            <li><strong style={{ color: info.students ? '#b91c1c' : '#374151' }}>{info.students} student{info.students === 1 ? '' : 's'}' results</strong> ({info.attempts} attempt{info.attempts === 1 ? '' : 's'}) — gone from their history, progress and mistake notebook</li>
            <li>{info.questions} question{info.questions === 1 ? '' : 's'}, ranks and practice data</li>
            <li>{info.images} image{info.images === 1 ? '' : 's'} on Cloudinary</li>
          </ul>
        )}
        <p style={{ margin: '0 0 6px', fontSize: 12.5, color: '#6b7280' }}>This cannot be undone. Type the test name to confirm:</p>
        <input
          value={typed}
          onChange={e => setTyped(e.target.value)}
          placeholder={title}
          autoFocus
          disabled={!info}
          style={{ width: '100%', boxSizing: 'border-box', padding: '9px 12px', borderRadius: 9, border: `1.5px solid ${matches ? '#ef4444' : '#d1d5db'}`, fontSize: 14, marginBottom: 12 }}
        />
        {err && <p style={{ margin: '0 0 10px', fontSize: 13, color: '#dc2626' }}>⚠ {err}</p>}
        <div style={{ display: 'flex', gap: 10 }}>
          <button className="btn-sec" style={{ flex: 1 }} onClick={onClose} disabled={busy}>Cancel</button>
          <button
            style={{ flex: 1, padding: '10px', borderRadius: 10, border: 'none', fontSize: 14, fontWeight: 700, color: '#fff', background: matches && !busy ? '#dc2626' : '#fca5a5', cursor: matches && !busy ? 'pointer' : 'not-allowed' }}
            onClick={submit}
            disabled={!matches || busy}
          >
            {busy ? 'Deleting…' : 'Delete forever'}
          </button>
        </div>
      </div>
    </div>
  )
}
