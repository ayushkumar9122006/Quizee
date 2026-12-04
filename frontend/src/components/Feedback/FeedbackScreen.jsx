import { useCallback, useEffect, useState } from 'react'
import { MessageSquare, Send, Star, CheckCircle2 } from 'lucide-react'
import { sendFeedback, getMyFeedback } from '../../services/feedbackService.js'
import { getPublishedQuizzes } from '../../services/quizService.js'

/** Student "Requests & Feedback": send a request or feedback, see your messages with status and reply. */
export const KIND_OPTIONS = [
  { id: 'test_request', label: 'Request a test', hint: 'Which test, chapter or topic would you like? For example "Full test on Rotation" or "More JEE Advanced papers".' },
  { id: 'test_feedback', label: 'Feedback on a test', hint: 'What was good or wrong in this test? A wrong answer key, an unclear question, too hard or too easy…' },
  { id: 'app_feedback', label: 'Feedback on QuiZee', hint: 'What do you like, and what would make QuiZee better for you?' },
  { id: 'bug', label: 'Something is not working', hint: 'What happened, on which screen, and on which phone or browser?' },
  { id: 'other', label: 'Other', hint: 'Write your message.' },
]
export const STATUS_STYLE = {
  new: ['Sent', '#475569', '#f1f5f9'],
  seen: ['Seen', '#3730a3', '#eef2ff'],
  planned: ['Planned', '#92400e', '#fffbeb'],
  done: ['Done', '#047857', '#ecfdf5'],
}
export const fmtDateTime = d => (d ? new Date(d).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : '')
const RATED = new Set(['test_feedback', 'app_feedback'])

export function StatusBadge({ status, admin = false }) {
  const [label0, color, bg] = STATUS_STYLE[status] || STATUS_STYLE.new
  const label = admin && status === 'new' ? 'New' : label0
  return <span style={{ fontSize: 11.5, fontWeight: 800, color, background: bg, padding: '3px 9px', borderRadius: 999, whiteSpace: 'nowrap' }}>{label}</span>
}

export function Stars({ value, onChange, size = 22 }) {
  return (
    <span role={onChange ? 'radiogroup' : undefined} aria-label="Rating" style={{ display: 'inline-flex', gap: 2 }}>
      {[1, 2, 3, 4, 5].map(n => {
        const on = (value || 0) >= n
        const icon = <Star size={size} fill={on ? '#f59e0b' : 'none'} color={on ? '#f59e0b' : '#cbd5e1'} aria-hidden />
        return onChange ? (
          <button key={n} type="button" role="radio" aria-checked={value === n} aria-label={`${n} star${n > 1 ? 's' : ''}`}
            onClick={() => onChange(value === n ? null : n)}
            style={{ background: 'none', border: 'none', padding: 4, cursor: 'pointer', lineHeight: 0 }}>{icon}</button>
        ) : <span key={n} style={{ lineHeight: 0 }}>{icon}</span>
      })}
    </span>
  )
}

export default function FeedbackScreen({ onBack, initialQuiz = null }) {
  const [kind, setKind] = useState(initialQuiz ? 'test_feedback' : 'test_request')
  const [quizId, setQuizId] = useState(initialQuiz?.id || '')
  const [rating, setRating] = useState(null)
  const [message, setMessage] = useState('')
  const [quizzes, setQuizzes] = useState([])
  const [items, setItems] = useState(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)

  const load = useCallback(() => {
    getMyFeedback().then(d => setItems(d.items || [])).catch(() => setItems([]))
  }, [])
  useEffect(() => {
    load()
    getPublishedQuizzes().then(qs => setQuizzes(Array.isArray(qs) ? qs : [])).catch(() => setQuizzes([]))
  }, [load])

  const opt = KIND_OPTIONS.find(k => k.id === kind)
  const needsQuiz = kind === 'test_feedback'
  const canSend = message.trim().length >= 3 && (!needsQuiz || quizId) && !busy

  const submit = async e => {
    e.preventDefault()
    if (!canSend) return
    setBusy(true); setMsg(null)
    try {
      await sendFeedback({ kind, message: message.trim(), quizId: needsQuiz ? quizId : null, rating: RATED.has(kind) ? rating : null })
      setMessage(''); setRating(null)
      setMsg({ ok: true, text: 'Thank you! Your message has been sent. You will see the reply here.' })
      load()
    } catch (err) {
      setMsg({ ok: false, text: err?.response?.data?.detail || 'Could not send. Check your internet and try again.' })
    }
    setBusy(false)
  }

  return (
    <div style={{ maxWidth: 'var(--page-max)', margin: '0 auto', padding: '2rem 1.25rem 3rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 18, flexWrap: 'wrap' }}>
        <button className="btn-ghost" onClick={onBack}>← Back</button>
        <h2 style={{ margin: 0, fontSize: 24, fontWeight: 900, color: '#111827', display: 'flex', alignItems: 'center', gap: 8 }}>
          <MessageSquare size={22} color="#6366f1" aria-hidden /> Requests &amp; Feedback
        </h2>
      </div>

      <form onSubmit={submit} style={{ background: '#fff', border: '1.5px solid #e5e7eb', borderRadius: 18, padding: '18px', marginBottom: 24, display: 'grid', gap: 14 }}>
        <div>
          <div style={{ fontSize: 13, fontWeight: 800, color: '#374151', marginBottom: 8 }}>What is it about?</div>
          <div role="radiogroup" aria-label="Type" style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {KIND_OPTIONS.map(k => {
              const on = k.id === kind
              return (
                <button key={k.id} type="button" role="radio" aria-checked={on} onClick={() => setKind(k.id)}
                  style={{ minHeight: 38, padding: '7px 13px', borderRadius: 999, fontSize: 13, fontWeight: 700, cursor: 'pointer',
                    border: `1.5px solid ${on ? '#6366f1' : '#e2e8f0'}`, background: on ? '#eef2ff' : '#fff', color: on ? '#4338ca' : '#475569' }}>
                  {k.label}
                </button>
              )
            })}
          </div>
        </div>

        {needsQuiz && (
          <label style={{ display: 'grid', gap: 6 }}>
            <span style={{ fontSize: 13, fontWeight: 800, color: '#374151' }}>Which test?</span>
            <select value={quizId} onChange={e => setQuizId(e.target.value)} required
              style={{ padding: '10px 12px', borderRadius: 10, border: '1px solid #d1d5db', fontSize: 14, background: '#fff', maxWidth: '100%' }}>
              <option value="">Choose a test…</option>
              {initialQuiz && !quizzes.some(q => q.id === initialQuiz.id) && <option value={initialQuiz.id}>{initialQuiz.title}</option>}
              {quizzes.map(q => <option key={q.id} value={q.id}>{q.title}</option>)}
            </select>
          </label>
        )}

        {RATED.has(kind) && (
          <div>
            <div style={{ fontSize: 13, fontWeight: 800, color: '#374151', marginBottom: 4 }}>Your rating <span style={{ fontWeight: 600, color: '#94a3b8' }}>(optional)</span></div>
            <Stars value={rating} onChange={setRating} />
          </div>
        )}

        <label style={{ display: 'grid', gap: 6 }}>
          <span style={{ fontSize: 13, fontWeight: 800, color: '#374151' }}>Your message</span>
          <textarea value={message} onChange={e => setMessage(e.target.value)} maxLength={3000} rows={5} placeholder={opt?.hint}
            style={{ padding: '10px 12px', borderRadius: 10, border: '1px solid #d1d5db', fontSize: 14, fontFamily: 'inherit', resize: 'vertical', minHeight: 110 }} />
          <span style={{ fontSize: 11.5, color: '#94a3b8', textAlign: 'right' }}>{message.length} / 3000</span>
        </label>

        {msg && (
          <div role="status" style={{ padding: '10px 14px', borderRadius: 12, fontSize: 13.5, fontWeight: 600,
            background: msg.ok ? '#ecfdf5' : '#fef2f2', color: msg.ok ? '#047857' : '#b91c1c', border: `1px solid ${msg.ok ? '#a7f3d0' : '#fecaca'}` }}>
            {msg.ok && <CheckCircle2 size={15} style={{ verticalAlign: -3, marginRight: 6 }} aria-hidden />}{msg.text}
          </div>
        )}

        <button type="submit" className="btn-pri" disabled={!canSend}
          style={{ minHeight: 46, fontWeight: 800, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
          <Send size={16} aria-hidden /> {busy ? 'Sending…' : 'Send'}
        </button>
      </form>

      <h3 style={{ fontSize: 16, fontWeight: 800, color: '#111827', margin: '0 0 10px' }}>Your messages</h3>
      {items === null ? (
        <div style={{ fontSize: 13.5, color: '#64748b' }}>Loading…</div>
      ) : items.length === 0 ? (
        <div style={{ fontSize: 13.5, color: '#64748b' }}>Nothing sent yet.</div>
      ) : (
        <div style={{ display: 'grid', gap: 10 }}>
          {items.map(f => (
            <div key={f.id} style={{ padding: '12px 14px', borderRadius: 14, border: '1px solid #e5e7eb', background: '#fff' }}>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginBottom: 6 }}>
                <span style={{ fontWeight: 800, fontSize: 13.5, color: '#111827' }}>{f.kind_label}</span>
                {f.quiz_title && <span style={{ fontSize: 13, color: '#475569' }}>· {f.quiz_title}</span>}
                {f.rating && <Stars value={f.rating} size={13} />}
                <span style={{ marginLeft: 'auto', display: 'flex', gap: 8, alignItems: 'center' }}>
                  <span style={{ fontSize: 12, color: '#94a3b8' }}>{fmtDateTime(f.created_at)}</span>
                  <StatusBadge status={f.status} />
                </span>
              </div>
              <div style={{ fontSize: 14, color: '#334155', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', lineHeight: 1.5 }}>{f.message}</div>
              {f.reply && (
                <div style={{ marginTop: 10, padding: '10px 12px', borderRadius: 10, background: '#eef2ff', borderLeft: '3px solid #6366f1' }}>
                  <div style={{ fontSize: 12, fontWeight: 800, color: '#4338ca', marginBottom: 3 }}>Reply from QuiZee · {fmtDateTime(f.replied_at)}</div>
                  <div style={{ fontSize: 14, color: '#1e1b4b', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', lineHeight: 1.5 }}>{f.reply}</div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
