import { useCallback, useEffect, useState } from 'react'
import { MessageSquare, Trash2 } from 'lucide-react'
import { getAllFeedback, updateFeedback, deleteFeedback } from '../../services/feedbackService.js'
import { KIND_OPTIONS, STATUS_STYLE, StatusBadge, Stars, fmtDateTime } from './FeedbackScreen.jsx'

/** Admin "Requests & Feedback": every student message, filter by status / type, set status, reply, delete. */
export default function AdminFeedback({ onBack }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [status, setStatus] = useState('new')
  const [kind, setKind] = useState('')
  const [page, setPage] = useState(1)

  const load = useCallback(() => {
    getAllFeedback({ status, kind, page })
      .then(d => { setData(d); setError(null) })
      .catch(e => setError(e?.response?.data?.detail || 'Could not load messages.'))
  }, [status, kind, page])
  useEffect(() => { load() }, [load])

  const replace = f => setData(d => ({ ...d, items: d.items.map(x => (x.id === f.id ? f : x)) }))
  const counts = data?.counts || {}
  const all = Object.values(counts).reduce((a, b) => a + b, 0)
  const pages = data ? Math.max(1, Math.ceil(data.total / data.per_page)) : 1

  const chip = (on, label, onClick) => (
    <button key={label} type="button" aria-pressed={on} onClick={onClick}
      style={{ minHeight: 36, padding: '6px 13px', borderRadius: 999, fontSize: 13, fontWeight: 700, cursor: 'pointer',
        border: `1px solid ${on ? '#6366f1' : '#e2e8f0'}`, background: on ? '#eef2ff' : '#fff', color: on ? '#4338ca' : '#475569' }}>
      {label}
    </button>
  )

  return (
    <div style={{ maxWidth: 'var(--page-max)', margin: '0 auto', padding: '2rem 1.25rem 3rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 6, flexWrap: 'wrap' }}>
        <button className="btn-ghost" onClick={onBack}>← Back</button>
        <h2 style={{ margin: 0, fontSize: 24, fontWeight: 900, color: '#111827', display: 'flex', alignItems: 'center', gap: 8 }}>
          <MessageSquare size={22} color="#6366f1" aria-hidden /> Requests &amp; Feedback
        </h2>
      </div>
      <p style={{ fontSize: 13, color: '#6b7280', margin: '0 0 16px' }}>
        Messages from students. Set a status and reply; the student sees both on their Requests &amp; Feedback page.
      </p>

      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
        {chip(status === '', `All (${all})`, () => { setStatus(''); setPage(1) })}
        {Object.entries(STATUS_STYLE).map(([s, [label]]) =>
          chip(status === s, `${s === 'new' ? 'New' : label} (${counts[s] || 0})`, () => { setStatus(s); setPage(1) }))}
      </div>
      <div style={{ marginBottom: 18 }}>
        <select value={kind} onChange={e => { setKind(e.target.value); setPage(1) }} aria-label="Type"
          style={{ padding: '8px 12px', borderRadius: 10, border: '1px solid #d1d5db', fontSize: 13.5, background: '#fff' }}>
          <option value="">All types</option>
          {KIND_OPTIONS.map(k => <option key={k.id} value={k.id}>{k.label}</option>)}
        </select>
      </div>

      {error && <div role="alert" style={{ padding: '10px 14px', borderRadius: 12, background: '#fef2f2', color: '#991b1b', fontSize: 13.5, marginBottom: 14 }}>{error}</div>}
      {!data ? (
        <div style={{ fontSize: 13.5, color: '#64748b' }}>Loading…</div>
      ) : data.items.length === 0 ? (
        <div style={{ fontSize: 13.5, color: '#64748b' }}>No messages here.</div>
      ) : (
        <div style={{ display: 'grid', gap: 12 }}>
          {data.items.map(f => <Item key={f.id} f={f} onChange={replace} onDeleted={load} />)}
        </div>
      )}

      {pages > 1 && (
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', justifyContent: 'center', marginTop: 18 }}>
          <button className="btn-sec" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>← Newer</button>
          <span style={{ fontSize: 13, color: '#64748b' }}>Page {page} of {pages}</span>
          <button className="btn-sec" disabled={page >= pages} onClick={() => setPage(p => p + 1)}>Older →</button>
        </div>
      )}
    </div>
  )
}

function Item({ f, onChange, onDeleted }) {
  const [reply, setReply] = useState(f.reply || '')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)

  const save = async patch => {
    setBusy(true); setErr(null)
    try { onChange(await updateFeedback(f.id, patch)) } catch (e) { setErr(e?.response?.data?.detail || 'Could not save.') }
    setBusy(false)
  }
  const remove = async () => {
    if (!window.confirm(`Delete this message from ${f.user_name}?`)) return
    setBusy(true)
    try { await deleteFeedback(f.id); onDeleted() } catch { setErr('Could not delete.'); setBusy(false) }
  }

  return (
    <div style={{ padding: '14px 16px', borderRadius: 14, border: `1.5px solid ${f.status === 'new' ? '#c7d2fe' : '#e5e7eb'}`, background: '#fff' }}>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginBottom: 6 }}>
        <span style={{ fontWeight: 800, fontSize: 14, color: '#111827' }}>{f.kind_label}</span>
        {f.quiz_title && <span style={{ fontSize: 13, color: '#475569' }}>· {f.quiz_title}</span>}
        {f.rating && <Stars value={f.rating} size={13} />}
        <span style={{ marginLeft: 'auto' }}><StatusBadge status={f.status} admin /></span>
      </div>
      <div style={{ fontSize: 12.5, color: '#64748b', marginBottom: 8, overflowWrap: 'anywhere' }}>
        {f.user_name} · {f.user_email} · {fmtDateTime(f.created_at)}
      </div>
      <div style={{ fontSize: 14, color: '#334155', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', lineHeight: 1.5, marginBottom: 12 }}>{f.message}</div>

      <textarea value={reply} onChange={e => setReply(e.target.value)} rows={2} maxLength={3000} placeholder="Reply to the student (optional)"
        style={{ width: '100%', boxSizing: 'border-box', padding: '8px 10px', borderRadius: 10, border: '1px solid #d1d5db', fontSize: 13.5, fontFamily: 'inherit', resize: 'vertical' }} />
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', marginTop: 8 }}>
        <button className="btn-pri" disabled={busy || reply.trim() === (f.reply || '')} onClick={() => save({ reply })} style={{ fontSize: 13 }}>
          {f.reply ? 'Update reply' : 'Send reply'}
        </button>
        <select value={f.status} disabled={busy} onChange={e => save({ status: e.target.value })} aria-label="Status"
          style={{ padding: '7px 10px', borderRadius: 10, border: '1px solid #d1d5db', fontSize: 13, background: '#fff' }}>
          {Object.entries(STATUS_STYLE).map(([s, [label]]) => <option key={s} value={s}>{s === 'new' ? 'New' : label}</option>)}
        </select>
        {f.replied_at && <span style={{ fontSize: 12, color: '#94a3b8' }}>Replied {fmtDateTime(f.replied_at)}</span>}
        <button className="btn-ghost" onClick={remove} disabled={busy} title="Delete" aria-label="Delete message"
          style={{ marginLeft: 'auto', color: '#b91c1c', display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 13 }}>
          <Trash2 size={15} aria-hidden /> Delete
        </button>
      </div>
      {err && <div role="alert" style={{ fontSize: 12.5, color: '#b91c1c', marginTop: 6 }}>{err}</div>}
    </div>
  )
}
