/**
 * Subscribers — admin view of every student's tag (Free / JEE Main / JEE Main + Advanced), where it
 * came from (free trial, paid, given by the admin), payments, this month's total, and "Change plan":
 * put any student on any tag for N days.
 */
import { useEffect, useState } from 'react'
import { getSubscribers, setPlan } from '../../services/billingService.js'

// where the tag came from
const STATUS = {
  trial: ['Free trial', '#3730a3', '#eef2ff'],
  paid: ['Paid', '#047857', '#ecfdf5'],
  given: ['Given by admin', '#92400e', '#fffbeb'],
  expired: ['Expired', '#b91c1c', '#fef2f2'],
  off: ['—', '#64748b', '#f8fafc'],
}
// the tag itself
export const TAGS = [
  { id: 'free', name: 'Free', help: 'Only the tests marked "Free test".', col: '#475569', bg: '#f1f5f9' },
  { id: 'main', name: 'JEE Main', help: 'JEE Main, part syllabus and formula tests.', col: '#1d4ed8', bg: '#eff6ff' },
  { id: 'advanced', name: 'JEE Main + Advanced', help: 'Every test, including JEE Advanced.', col: '#6d28d9', bg: '#f5f3ff' },
]
const TAG = Object.fromEntries(TAGS.map(t => [t.id, t]))

const day = d => (d ? new Date(d).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '—')

export default function Subscribers({ onBack }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [status, setStatus] = useState('')
  const [grantFor, setGrantFor] = useState(null)
  const [days, setDays] = useState(7)
  const [note, setNote] = useState('')
  const [grantPlan, setGrantPlan] = useState('main')
  const [busy, setBusy] = useState(false)

  const load = () => getSubscribers({ page, q: q.trim(), status }).then(d => { setData(d); setError(null) })
    .catch(e => setError(e?.response?.data?.detail || 'Could not load subscribers.'))
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t) }, [page, q, status]) // eslint-disable-line react-hooks/exhaustive-deps

  const give = async () => {
    setBusy(true)
    try { await setPlan(grantFor.id, grantPlan, Number(days), note); setGrantFor(null); setNote(''); await load() }
    catch (e) { alert(e?.response?.data?.detail || 'Could not change the plan.') }
    setBusy(false)
  }

  // same plan as now and still running → the days are added after its end
  const sameRunning = Boolean(grantFor) && grantPlan === (grantFor.plan || 'free') && grantFor.status !== 'expired' && Boolean(grantFor.until)

  return (
    <div className="page-wrap" style={{ maxWidth: 'var(--page-max)', margin: '0 auto', padding: '2rem 1.5rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 16, flexWrap: 'wrap' }}>
        <button className="btn-ghost" onClick={onBack}>← Back</button>
        <div style={{ flex: 1, minWidth: 200 }}>
          <h2 style={{ fontSize: 24, fontWeight: 900, margin: 0, color: '#111827' }}>Subscribers</h2>
          <p style={{ fontSize: 13, color: '#6b7280', margin: '3px 0 0' }}>Every student's plan: Free, JEE Main or JEE Main + Advanced. Use "Change plan" to give any plan for some days.</p>
        </div>
      </div>

      {data && !data.enabled && (
        <div style={{ padding: '10px 14px', background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 12, fontSize: 13, color: '#92400e', marginBottom: 14 }}>
          Payments are <b>off</b>: every student has full access. They switch on when PAYMENTS_ENABLED=true and the Razorpay keys are set in Render.
        </div>
      )}
      {error && <div style={{ color: '#b91c1c', marginBottom: 12 }}>⚠ {error}</div>}

      {data && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10, marginBottom: 16 }}>
          {[
            ['This month', `₹${(data.month.amount_paise / 100).toLocaleString('en-IN')}`, `${data.month.payments} payment${data.month.payments === 1 ? '' : 's'}`],
            ['Paid, active', data.counts.paid ?? data.counts.active, 'students'],
            ['Given by admin', data.counts.given ?? 0, 'students'],
            ['Free trial', data.counts.trial ?? 0, 'students'],
            ['Expired', data.counts.expired, 'students'],
            ['Shown', data.total, status ? `filter: ${status}` : 'all students'],
          ].map(([k, v, sub]) => (
            <div key={k} style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: 14, padding: '12px 14px' }}>
              <div style={{ fontSize: 11.5, color: '#64748b', fontWeight: 800, textTransform: 'uppercase' }}>{k}</div>
              <div style={{ fontSize: 22, fontWeight: 900, color: '#111827' }}>{v}</div>
              <div style={{ fontSize: 12, color: '#94a3b8' }}>{sub}</div>
            </div>
          ))}
        </div>
      )}

      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
        <input className="inp-sm" placeholder="Search name or email" value={q} onChange={e => { setQ(e.target.value); setPage(1) }} style={{ minWidth: 200, flex: 1 }} />
        <select className="inp-sm" value={status} onChange={e => { setStatus(e.target.value); setPage(1) }}>
          <option value="">All</option>
          <option value="trial">Free (trial)</option>
          <option value="main">JEE Main</option>
          <option value="advanced">JEE Main + Advanced</option>
          <option value="paid">Paid</option>
          <option value="given">Given by admin</option>
          <option value="expired">Expired</option>
        </select>
      </div>

      <div style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: 14, overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, minWidth: 720 }}>
          <thead>
            <tr style={{ color: '#64748b', fontSize: 11, textAlign: 'left', borderBottom: '1.5px solid #f1f5f9' }}>
              <th style={{ padding: '10px' }}>STUDENT</th><th>PLAN</th><th>FROM</th><th>UNTIL</th><th>PAYMENTS</th><th>PAID</th><th>JOINED</th><th />
            </tr>
          </thead>
          <tbody>
            {(data?.students || []).map(s => {
              const [label, col, bg] = STATUS[s.status] || STATUS.off
              const tag = TAG[s.plan] || TAG.free
              return (
                <tr key={s.id} style={{ borderBottom: '1px solid #f8fafc' }}>
                  <td style={{ padding: '10px' }}><div style={{ fontWeight: 800 }}>{s.name}</div><div style={{ fontSize: 11.5, color: '#94a3b8' }}>{s.email}</div></td>
                  <td><span style={{ padding: '2px 9px', borderRadius: 20, background: tag.bg, color: tag.col, fontWeight: 800, fontSize: 11.5, whiteSpace: 'nowrap' }}>{tag.name}</span></td>
                  <td><span style={{ padding: '2px 9px', borderRadius: 20, background: bg, color: col, fontWeight: 800, fontSize: 11.5, whiteSpace: 'nowrap' }}>{label}</span></td>
                  <td>{day(s.until ?? s.access_until)}</td>
                  <td>{s.payments}</td>
                  <td>₹{(s.paid_total_paise / 100).toLocaleString('en-IN')}</td>
                  <td>{day(s.joined)}</td>
                  <td><button className="btn-sec" style={{ fontSize: 12, padding: '5px 10px', whiteSpace: 'nowrap' }} onClick={() => { setGrantFor(s); setGrantPlan(s.plan && s.plan !== 'free' ? s.plan : 'main') }}>Change plan</button></td>
                </tr>
              )
            })}
          </tbody>
        </table>
        {data && data.students.length === 0 && <p style={{ textAlign: 'center', color: '#94a3b8', padding: '1.5rem' }}>No students match.</p>}
      </div>
      {data && data.pages > 1 && (
        <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 10, marginTop: 12, fontSize: 13 }}>
          <button className="btn-sec" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>← Prev</button>
          <span>Page {data.page} of {data.pages}</span>
          <button className="btn-sec" disabled={page >= data.pages} onClick={() => setPage(p => p + 1)}>Next →</button>
        </div>
      )}

      {grantFor && (
        <div role="dialog" aria-modal="true" style={{ position: 'fixed', inset: 0, background: 'rgba(10,10,25,.55)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 600, padding: 16 }}>
          <div style={{ background: '#fff', borderRadius: 16, padding: '1.4rem', maxWidth: 380, width: '100%' }}>
            <h3 style={{ margin: '0 0 4px', fontSize: 17 }}>Change plan</h3>
            <p style={{ margin: '0 0 12px', fontSize: 13, color: '#6b7280' }}>
              {grantFor.name} · {grantFor.email}<br />Now: <b>{(TAG[grantFor.plan] || TAG.free).name}</b>{grantFor.until ? ` until ${day(grantFor.until)}` : ''}
            </p>
            <div role="radiogroup" aria-label="Plan" style={{ display: 'grid', gap: 6, marginBottom: 10 }}>
              {TAGS.map(t => {
                const on = grantPlan === t.id
                return (
                  <button key={t.id} type="button" role="radio" aria-checked={on} onClick={() => setGrantPlan(t.id)}
                    style={{ textAlign: 'left', padding: '8px 10px', borderRadius: 10, cursor: 'pointer', border: '1.5px solid',
                      borderColor: on ? '#6366f1' : '#e5e7eb', background: on ? '#eef2ff' : '#fff' }}>
                    <div style={{ fontWeight: 800, fontSize: 13.5, color: '#111827' }}>{on ? '✓ ' : ''}{t.name}</div>
                    <div style={{ fontSize: 12, color: '#64748b' }}>{t.help}</div>
                  </button>
                )
              })}
            </div>
            <p style={{ margin: '0 0 10px', fontSize: 12, color: sameRunning ? '#047857' : '#b45309', lineHeight: 1.45 }}>
              {sameRunning
                ? 'Same plan as now: the days are added after the current end date.'
                : grantFor.status === 'expired' || !grantFor.until
                  ? `${TAG[grantPlan].name} starts today.`
                  : `The current plan (${(TAG[grantFor.plan] || TAG.free).name}) ends now; ${TAG[grantPlan].name} starts today.`}
            </p>
            <label style={{ fontSize: 12.5, fontWeight: 700 }}>Days</label>
            <input className="inp-sm" type="number" min="1" max="365" value={days} onChange={e => setDays(e.target.value)} style={{ width: '100%', boxSizing: 'border-box', margin: '4px 0 10px' }} />
            <label style={{ fontSize: 12.5, fontWeight: 700 }}>Note (optional)</label>
            <input className="inp-sm" value={note} onChange={e => setNote(e.target.value)} placeholder="e.g. topper reward, refund" style={{ width: '100%', boxSizing: 'border-box', margin: '4px 0 14px' }} />
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn-sec" style={{ flex: 1 }} onClick={() => setGrantFor(null)} disabled={busy}>Cancel</button>
              <button className="btn-pri" style={{ flex: 1 }} onClick={give} disabled={busy || !(Number(days) >= 1)}>{busy ? 'Saving…' : `Set ${TAG[grantPlan].name} · ${days} days`}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
