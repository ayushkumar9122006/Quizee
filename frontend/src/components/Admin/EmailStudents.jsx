/**
 * Notice board → "Email students": write an email (or send a notice) to every student, a plan tag
 * or chosen people. Emails go out in the background; the list below shows live counts.
 * Backend: routers/broadcast.py (Brevo, daily limit, unsubscribe link in every email).
 */
import { useEffect, useRef, useState } from 'react'
import { Mail, Send, Eye, Users, Search, X, CheckCircle2, AlertTriangle, Loader2 } from 'lucide-react'
import {
  getEmailSummary, searchPeople, previewEmail, sendEmail, getEmailHistory, getEmailRun,
} from '../../services/emailService.js'

const AUDIENCES = [
  { key: 'all', label: 'All students' },
  { key: 'free', label: 'Free trial' },
  { key: 'main', label: 'JEE Main' },
  { key: 'advanced', label: 'JEE Main + Advanced' },
  { key: 'expired', label: 'Plan ended' },
  { key: 'selected', label: 'Choose people' },
]
const TAG_NAMES = { free: 'Free', none: 'Free', main: 'JEE Main', advanced: 'Main + Adv', expired: 'Ended' }

function fmt(d) {
  if (!d) return ''
  try {
    return new Date(d.endsWith?.('Z') ? d : d + 'Z').toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
  } catch { return '' }
}

const errText = e => e?.response?.data?.detail || e?.message || 'Something went wrong'

export default function EmailStudents({ notice = null, onClearNotice }) {
  const [summary, setSummary] = useState(null)
  const [audience, setAudience] = useState('all')
  const [subject, setSubject] = useState('')
  const [message, setMessage] = useState('')
  const [chosen, setChosen] = useState([])
  const [q, setQ] = useState('')
  const [found, setFound] = useState([])
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [history, setHistory] = useState([])
  const [okMsg, setOkMsg] = useState(null)
  const poll = useRef(null)

  const load = () => {
    getEmailSummary().then(setSummary).catch(() => {})
    getEmailHistory().then(setHistory).catch(() => {})
  }
  useEffect(() => { load(); return () => clearInterval(poll.current) }, [])

  // a notice to send: its title and text fill the form (still editable)
  useEffect(() => {
    if (!notice) return
    setSubject(notice.title || '')
    setMessage(notice.content + (notice.attachment_url ? `\n\nAttachment: ${notice.attachment_name || 'file'} (${notice.attachment_url})` : ''))
    setPreview(null)
  }, [notice])

  // search people for "Choose people"
  useEffect(() => {
    if (audience !== 'selected') return
    const t = setTimeout(() => { searchPeople(q).then(setFound).catch(() => setFound([])) }, 250)
    return () => clearTimeout(t)
  }, [q, audience])

  // keep polling while a run is sending
  useEffect(() => {
    clearInterval(poll.current)
    const running = history.filter(h => h.status === 'sending')
    if (!running.length) return
    poll.current = setInterval(async () => {
      const fresh = await Promise.all(running.map(h => getEmailRun(h.id).catch(() => h)))
      setHistory(hs => hs.map(h => fresh.find(f => f.id === h.id) || h))
      if (fresh.every(f => f.status !== 'sending')) {
        getEmailSummary().then(setSummary).catch(() => {})
        setOkMsg(null)   // the run's line below now shows the result
      }
    }, 2000)
    return () => clearInterval(poll.current)
  }, [history])

  const count = audience === 'selected' ? chosen.length : summary?.audiences?.[audience] ?? 0
  const left = summary ? Math.max(0, summary.daily_limit - summary.sent_today) : null
  const payload = () => ({
    subject: subject.trim(), message: message.trim(), audience,
    user_ids: audience === 'selected' ? chosen.map(p => p.id) : [],
    notice_id: notice?.id || null,
  })

  const doPreview = async () => {
    setError(null)
    try { setPreview(await previewEmail(payload())) } catch (e) { setError(errText(e)) }
  }

  const doSend = async () => {
    setError(null); setOkMsg(null)
    const label = AUDIENCES.find(a => a.key === audience)?.label
    if (!window.confirm(`Send "${subject.trim()}" to ${count} ${audience === 'selected' ? 'chosen people' : `students (${label})`}?`)) return
    setBusy(true)
    try {
      const run = await sendEmail(payload())
      setHistory(hs => [run, ...hs])
      const n = run.recipients - run.opted_out - run.skipped
      setOkMsg(run.status === 'sending' ? `Sending to ${n} ${n === 1 ? 'person' : 'people'}… see "Sent emails" below.` : (run.error || 'Done'))
      setSubject(''); setMessage(''); setPreview(null); setChosen([])
      onClearNotice?.()
      getEmailSummary().then(setSummary).catch(() => {})
    } catch (e) {
      setError(errText(e))
    } finally { setBusy(false) }
  }

  const toggle = p => setChosen(cs => cs.some(c => c.id === p.id) ? cs.filter(c => c.id !== p.id) : [...cs, p])
  const ready = subject.trim().length >= 3 && message.trim().length >= 3 && count > 0

  return (
    <div style={{ display: 'grid', gap: 18 }}>
      <div className="email-card" style={{ background: '#fff', borderRadius: 16, border: '1.5px solid #e2e8f0', padding: '1.25rem 1.4rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap', marginBottom: 14 }}>
          <h3 style={{ margin: 0, fontSize: 17, fontWeight: 800, color: '#111827', display: 'flex', alignItems: 'center', gap: 8 }}>
            <Mail size={18} color="#6366f1" aria-hidden /> Email students
          </h3>
          {summary && (
            <span style={{ fontSize: 12, color: left === 0 ? '#dc2626' : '#64748b' }}>
              {summary.sent_today} of {summary.daily_limit} emails used today{summary.opted_out ? ` · ${summary.opted_out} unsubscribed` : ''}
            </span>
          )}
        </div>

        {notice && (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, padding: '8px 12px', marginBottom: 12, background: '#eef2ff', border: '1px solid #c7d2fe', borderRadius: 10, fontSize: 13, color: '#3730a3' }}>
            <span>Sending the notice <strong>{notice.title}</strong>. You can change the text below.</span>
            <button type="button" onClick={onClearNotice} aria-label="Write a new email instead" style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#3730a3' }}><X size={16} /></button>
          </div>
        )}

        <div style={{ fontSize: 12, fontWeight: 800, color: '#475569', marginBottom: 6 }}>Send to</div>
        <div role="radiogroup" aria-label="Send to" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 14 }}>
          {AUDIENCES.map(a => {
            const n = a.key === 'selected' ? chosen.length : summary?.audiences?.[a.key]
            const on = audience === a.key
            return (
              <button key={a.key} type="button" role="radio" aria-checked={on} onClick={() => { setAudience(a.key); setPreview(null) }}
                style={{ padding: '7px 12px', borderRadius: 999, fontSize: 13, fontWeight: 700, cursor: 'pointer',
                  border: on ? '1.5px solid #6366f1' : '1.5px solid #e2e8f0', background: on ? '#eef2ff' : '#fff', color: on ? '#4338ca' : '#334155' }}>
                {a.label}{n != null ? ` · ${n}` : ''}
              </button>
            )
          })}
        </div>

        {audience === 'selected' && (
          <div style={{ marginBottom: 14, border: '1px solid #e2e8f0', borderRadius: 12, padding: 10 }}>
            {chosen.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
                {chosen.map(p => (
                  <span key={p.id} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '3px 8px', borderRadius: 999, background: '#eef2ff', fontSize: 12.5, color: '#3730a3' }}>
                    {p.name}
                    <button type="button" onClick={() => toggle(p)} aria-label={`Remove ${p.name}`} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0, color: '#6366f1', display: 'flex' }}><X size={13} /></button>
                  </span>
                ))}
              </div>
            )}
            <label style={{ display: 'flex', alignItems: 'center', gap: 6, border: '1px solid #e2e8f0', borderRadius: 8, padding: '6px 10px' }}>
              <Search size={15} color="#94a3b8" aria-hidden />
              <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search name or email" aria-label="Search people"
                style={{ border: 'none', outline: 'none', flex: 1, fontSize: 14, minWidth: 0 }} />
            </label>
            <div style={{ maxHeight: 220, overflowY: 'auto', marginTop: 6 }}>
              {found.map(p => {
                const on = chosen.some(c => c.id === p.id)
                return (
                  <label key={p.id} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 4px', fontSize: 13.5, cursor: 'pointer', borderBottom: '1px solid #f1f5f9' }}>
                    <input type="checkbox" checked={on} onChange={() => toggle(p)} />
                    <span style={{ fontWeight: 700, color: '#0f172a' }}>{p.name}</span>
                    <span style={{ color: '#64748b', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 }}>{p.email}</span>
                    <span style={{ marginLeft: 'auto', fontSize: 11, color: '#64748b', whiteSpace: 'nowrap' }}>
                      {p.role === 'admin' ? 'Admin' : TAG_NAMES[p.tag] || ''}{p.opted_out ? ' · unsubscribed' : ''}
                    </span>
                  </label>
                )
              })}
              {!found.length && <div style={{ fontSize: 13, color: '#94a3b8', padding: 6 }}>No one found.</div>}
            </div>
          </div>
        )}

        <label style={{ display: 'block', fontSize: 12, fontWeight: 800, color: '#475569', marginBottom: 4 }} htmlFor="email-subject">Subject</label>
        <input id="email-subject" value={subject} maxLength={200} onChange={e => { setSubject(e.target.value); setPreview(null) }}
          placeholder="e.g. New test: JEE Main Mock 5 is live"
          style={{ width: '100%', boxSizing: 'border-box', padding: '10px 12px', borderRadius: 10, border: '1.5px solid #e2e8f0', fontSize: 14, marginBottom: 12 }} />
        <label style={{ display: 'block', fontSize: 12, fontWeight: 800, color: '#475569', marginBottom: 4 }} htmlFor="email-message">Message</label>
        <textarea id="email-message" value={message} maxLength={10000} rows={7} onChange={e => { setMessage(e.target.value); setPreview(null) }}
          placeholder={'Write the message. A blank line starts a new paragraph.\nEach email starts with "Hi <first name>," and ends with an "Open QuiZee" button.'}
          style={{ width: '100%', boxSizing: 'border-box', padding: '10px 12px', borderRadius: 10, border: '1.5px solid #e2e8f0', fontSize: 14, lineHeight: 1.5, resize: 'vertical', fontFamily: 'inherit' }} />

        {error && <div role="alert" style={{ marginTop: 10, padding: '9px 12px', borderRadius: 10, background: '#fef2f2', color: '#b91c1c', fontSize: 13 }}>{error}</div>}
        {okMsg && <div role="status" style={{ marginTop: 10, padding: '9px 12px', borderRadius: 10, background: '#ecfdf5', color: '#047857', fontSize: 13 }}>{okMsg}</div>}
        {left != null && count > left && (
          <div style={{ marginTop: 10, fontSize: 12.5, color: '#b45309' }}>
            Only {left} more email{left === 1 ? '' : 's'} can go out today (Brevo free plan); the rest are skipped. Send the rest tomorrow.
          </div>
        )}

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 14 }}>
          <button type="button" className="btn-sec" disabled={!ready} onClick={doPreview} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <Eye size={15} aria-hidden /> Preview
          </button>
          <button type="button" className="btn-pri" disabled={!ready || busy} onClick={doSend} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            {busy ? <Loader2 size={15} className="spin" aria-hidden /> : <Send size={15} aria-hidden />} Send to {count} {count === 1 ? 'person' : 'people'}
          </button>
        </div>

        {preview && (
          <div style={{ marginTop: 14 }}>
            <div style={{ fontSize: 12, color: '#64748b', marginBottom: 6 }}>
              As {preview.sample_name} will see it · {preview.recipients} {preview.recipients === 1 ? 'person' : 'people'}{preview.opted_out ? ` (${preview.opted_out} unsubscribed, left out)` : ''}
            </div>
            <iframe title="Email preview" srcDoc={preview.html} sandbox="" style={{ width: '100%', height: 460, border: '1px solid #e2e8f0', borderRadius: 12, background: '#f8fafc' }} />
          </div>
        )}
      </div>

      <div style={{ background: '#fff', borderRadius: 16, border: '1.5px solid #e2e8f0', padding: '1.1rem 1.4rem' }}>
        <h3 style={{ margin: '0 0 10px', fontSize: 15, fontWeight: 800, color: '#111827', display: 'flex', alignItems: 'center', gap: 8 }}>
          <Users size={16} color="#6366f1" aria-hidden /> Sent emails
        </h3>
        {!history.length && <div style={{ fontSize: 13, color: '#94a3b8' }}>Nothing sent yet.</div>}
        <div style={{ display: 'grid', gap: 8 }}>
          {history.map(h => (
            <div key={h.id} data-testid="email-run" style={{ display: 'flex', gap: 10, alignItems: 'flex-start', padding: '9px 0', borderTop: '1px solid #f1f5f9' }}>
              {h.status === 'sending' ? <Loader2 size={16} color="#6366f1" className="spin" aria-hidden style={{ marginTop: 2 }} />
                : h.status === 'failed' ? <AlertTriangle size={16} color="#dc2626" aria-hidden style={{ marginTop: 2 }} />
                  : <CheckCircle2 size={16} color="#16a34a" aria-hidden style={{ marginTop: 2 }} />}
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ fontWeight: 700, fontSize: 14, color: '#0f172a', overflow: 'hidden', textOverflow: 'ellipsis' }}>{h.subject}</div>
                <div style={{ fontSize: 12.5, color: '#64748b' }}>
                  {fmt(h.created_at)} · {h.audience_label} · {h.status === 'sending' ? 'sending… ' : ''}{h.sent} sent
                  {h.failed ? ` · ${h.failed} failed` : ''}{h.skipped ? ` · ${h.skipped} over today's limit` : ''}{h.opted_out ? ` · ${h.opted_out} unsubscribed` : ''}
                </div>
                {h.error && <div style={{ fontSize: 12.5, color: '#b91c1c' }}>{h.error}</div>}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
