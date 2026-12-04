import { useCallback, useEffect, useState } from 'react'
import { Crown, CheckCircle2, Clock, Receipt, ShieldCheck, Sparkles, Download } from 'lucide-react'
import { buyPass, getBillingStatus, getMyPayments, downloadBill } from '../../services/billingService.js'
import { freeTestsText } from './AccessBanner.jsx'

/**
 * Student "Subscription" screen: current access (trial / plan / ended), the two plans with
 * a Buy button each, how it works, and the student's own payments.
 * While payments are off (no Razorpay keys yet) everything is shown, the buttons say
 * "Available soon" and all tests stay free.
 */
const FALLBACK_PLANS = [
  { id: 'main', name: 'JEE Main', price_paise: 9900, days: 30, includes: ['JEE Main full syllabus tests', 'Part syllabus tests', 'Formula tests'] },
  { id: 'advanced', name: 'JEE Main + Advanced', price_paise: 19900, days: 30, includes: ['JEE Main full syllabus tests', 'JEE Advanced full syllabus tests', 'Part syllabus tests', 'Formula tests'] },
]
const EXTRAS = ['All India rank and percentile', 'Mistake Notebook and weak-chapter practice', 'My Progress and "why marks were lost"']

const fmtDate = d => (d ? new Date(d).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '')
const rupees = p => `₹${Math.round((p || 0) / 100)}`

export default function Subscription({ onBack }) {
  const [status, setStatus] = useState(null)
  const [payments, setPayments] = useState([])
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(null)
  const [msg, setMsg] = useState(null)

  const load = useCallback(() => {
    setError(null)
    getBillingStatus().then(setStatus).catch(() => setError('Could not load your subscription. Check your internet and try again.'))
    getMyPayments().then(setPayments).catch(() => setPayments([]))
  }, [])
  useEffect(() => { load() }, [load])

  const buy = async plan => {
    setBusy(plan); setMsg(null)
    try {
      const s = await buyPass(plan)
      if (s) {
        setStatus(s)
        getMyPayments().then(setPayments).catch(() => {})
        const until = plan === 'advanced' ? s.advanced_until : s.access_until
        setMsg({ ok: true, text: `Payment successful. Access until ${fmtDate(until)}. A receipt is on its way to your email.` })
      }
    } catch (e) {
      setMsg({ ok: false, text: e.message || 'Payment failed. Please try again.' })
    }
    setBusy(null)
  }

  const enabled = Boolean(status?.enabled)
  const plans = status?.plans?.length ? status.plans : FALLBACK_PLANS
  const days = status?.pass_days || 30
  const trialDays = status?.trial_days || 7

  return (
    <div style={{ maxWidth: 'var(--page-max)', margin: '0 auto', padding: '2rem 1.25rem 3rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 18, flexWrap: 'wrap' }}>
        <button className="btn-ghost" onClick={onBack}>← Back</button>
        <h2 style={{ margin: 0, fontSize: 24, fontWeight: 900, color: '#111827', display: 'flex', alignItems: 'center', gap: 8 }}>
          <Crown size={22} color="#6366f1" aria-hidden /> Subscription
        </h2>
      </div>

      {error && (
        <div role="alert" style={{ padding: '12px 14px', borderRadius: 12, background: '#fef2f2', border: '1px solid #fecaca', color: '#991b1b', fontSize: 13.5, marginBottom: 16 }}>
          {error} <button className="btn-ghost" onClick={load} style={{ marginLeft: 8 }}>Retry</button>
        </div>
      )}

      <StatusCard status={status} />

      {msg && (
        <div role="status" style={{ margin: '0 0 16px', padding: '10px 14px', borderRadius: 12, fontSize: 13.5, fontWeight: 600,
          background: msg.ok ? '#ecfdf5' : '#fef2f2', color: msg.ok ? '#047857' : '#b91c1c', border: `1px solid ${msg.ok ? '#a7f3d0' : '#fecaca'}` }}>
          {msg.text}
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: 16, marginBottom: 22 }}>
        {plans.map(p => {
          const best = p.id === 'advanced'
          const left = p.id === 'advanced' ? status?.advanced_days_left : status?.days_left
          const owned = enabled && status?.status === 'active' && left > 0 && (p.id === 'main' || status?.plan === 'advanced')
          return (
            <div key={p.id} style={{ position: 'relative', padding: '20px 18px', borderRadius: 18, background: '#fff',
              border: best ? '2px solid #6366f1' : '1.5px solid #e5e7eb', boxShadow: best ? '0 8px 24px rgba(99,102,241,0.14)' : 'none',
              display: 'flex', flexDirection: 'column', gap: 12 }}>
              {best && (
                <span style={{ position: 'absolute', top: -11, left: 18, background: '#6366f1', color: '#fff', fontSize: 11, fontWeight: 800,
                  padding: '3px 10px', borderRadius: 999, display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <Sparkles size={12} aria-hidden /> Everything
                </span>
              )}
              <div>
                <div style={{ fontSize: 16, fontWeight: 800, color: '#111827' }}>{p.name}</div>
                <div style={{ marginTop: 6, display: 'flex', alignItems: 'baseline', gap: 6 }}>
                  <span style={{ fontSize: 32, fontWeight: 900, color: '#111827' }}>{rupees(p.price_paise)}</span>
                  <span style={{ fontSize: 13, color: '#64748b', fontWeight: 600 }}>for {p.days || days} days</span>
                </div>
              </div>
              <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'grid', gap: 7, flex: 1 }}>
                {[...(p.includes || []), ...EXTRAS].map(f => (
                  <li key={f} style={{ display: 'flex', gap: 8, alignItems: 'flex-start', fontSize: 13.5, color: '#334155' }}>
                    <CheckCircle2 size={16} color="#10b981" style={{ flexShrink: 0, marginTop: 1 }} aria-hidden /> {f}
                  </li>
                ))}
              </ul>
              {owned && <div style={{ fontSize: 12.5, color: '#047857', fontWeight: 700 }}>Active · {left} day{left === 1 ? '' : 's'} left</div>}
              <button type="button" className={best ? 'btn-pri' : 'btn-sec'} disabled={!enabled || !!busy}
                onClick={() => buy(p.id)} style={{ minHeight: 46, fontWeight: 800, width: '100%' }}>
                {!enabled ? 'Available soon' : busy === p.id ? 'Opening payment…' : owned ? `Add ${p.days || days} more days · ${rupees(p.price_paise)}` : `Buy · ${rupees(p.price_paise)}`}
              </button>
            </div>
          )
        })}
      </div>

      <div style={{ padding: '16px 18px', borderRadius: 16, background: '#f8fafc', border: '1px solid #e5e7eb', marginBottom: 22 }}>
        <div style={{ fontWeight: 800, fontSize: 15, color: '#111827', marginBottom: 10, display: 'flex', alignItems: 'center', gap: 7 }}>
          <ShieldCheck size={18} color="#6366f1" aria-hidden /> How it works
        </div>
        <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 6, fontSize: 13.5, color: '#475569', lineHeight: 1.5 }}>
          <li>Every new student gets a <strong>{trialDays}-day free trial</strong> to write the free tests{status?.free_tests?.length ? ` (${freeTestsText(status.free_tests)})` : ''}. All other tests need a plan.</li>
          <li>One-time payment for {days} days. <strong>No auto-renewal</strong>: you are never charged again without choosing to.</li>
          <li>Buying again before your plan ends adds {days} days after your current end date; you don't lose any days.</li>
          <li>When access ends, your results, ranks and progress stay saved. A test you already started can always be finished.</li>
          <li>Pay with UPI, card, net banking or wallet through Razorpay. A receipt is emailed to you.</li>
        </ul>
        <div style={{ marginTop: 10, fontSize: 12.5, color: '#64748b', display: 'flex', gap: 12, flexWrap: 'wrap' }}>
          <a href="/pricing.html" style={{ color: '#6366f1' }}>Pricing</a>
          <a href="/refund.html" style={{ color: '#6366f1' }}>Refund policy</a>
          <a href="/terms.html" style={{ color: '#6366f1' }}>Terms</a>
          <a href="/contact.html" style={{ color: '#6366f1' }}>Contact us</a>
        </div>
      </div>

      <div>
        <div style={{ fontWeight: 800, fontSize: 15, color: '#111827', marginBottom: 10, display: 'flex', alignItems: 'center', gap: 7 }}>
          <Receipt size={18} color="#6366f1" aria-hidden /> Your payments
        </div>
        {payments.length === 0 ? (
          <div style={{ fontSize: 13.5, color: '#64748b' }}>No payments yet.</div>
        ) : (
          <div style={{ display: 'grid', gap: 8 }}>
            {payments.map(p => (
              <div key={p.id} style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', padding: '10px 14px', borderRadius: 12, border: '1px solid #e5e7eb', background: '#fff', fontSize: 13.5 }}>
                <span style={{ fontWeight: 800, color: '#111827' }}>{p.plan_name}</span>
                <span style={{ color: '#64748b' }}>{p.status === 'granted' ? `${p.days} free days` : `${rupees(p.amount_paise)} · ${p.days} days`}</span>
                <span style={{ color: '#64748b' }}>{fmtDate(p.paid_at)}</span>
                {p.access_until && <span style={{ marginLeft: 'auto', color: '#475569', fontWeight: 600 }}>until {fmtDate(p.access_until)}</span>}
                {p.has_bill && (
                  <button type="button" className="btn-sec" onClick={() => downloadBill(p.id).catch(() => alert('Could not download the bill. Please try again.'))}
                    style={{ fontSize: 12, padding: '5px 10px', display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                    <Download size={13} aria-hidden /> Download bill
                  </button>
                )}
                {p.payment_id && <span style={{ width: '100%', fontSize: 11.5, color: '#94a3b8', overflowWrap: 'anywhere' }}>Payment ID {p.payment_id}</span>}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

function StatusCard({ status }) {
  if (!status) return <div style={{ height: 76, borderRadius: 16, background: '#f1f5f9', marginBottom: 18 }} aria-hidden />
  let tone, title, text
  if (!status.enabled) {
    tone = ['#ecfdf5', '#a7f3d0', '#065f46']
    title = 'All tests are free right now'
    text = 'Plans start soon. You will get a free trial first, and this page will show how many days are left.'
  } else if (status.status === 'free') {
    tone = ['#eef2ff', '#c7d2fe', '#3730a3']
    title = 'No plan needed'
    text = 'Your account has full access.'
  } else if (status.status === 'expired') {
    tone = ['#fef2f2', '#fecaca', '#991b1b']
    title = 'Your access has ended'
    text = 'Your results and progress are saved. Choose a plan below to start new tests.'
  } else {
    const left = status.days_left
    const soon = left <= 2
    tone = soon ? ['#fffbeb', '#fde68a', '#92400e'] : ['#eef2ff', '#c7d2fe', '#3730a3']
    const planName = status.plan === 'advanced' ? 'JEE Main + Advanced' : 'JEE Main'
    title = status.status === 'trial'
      ? `Free trial: ${left} day${left === 1 ? '' : 's'} left`
      : `${planName} plan: ${left} day${left === 1 ? '' : 's'} left`
    text = status.status === 'trial'
      ? `${freeTestsText(status.free_tests)} open until ${fmtDate(status.access_until)}. Choose a plan to unlock all tests.`
      : status.plan === 'main'
        ? `JEE Main tests until ${fmtDate(status.access_until)}. JEE Advanced tests need the Main + Advanced plan.`
        : `All tests until ${fmtDate(status.advanced_until)}${status.days_left > status.advanced_days_left ? `; JEE Main tests until ${fmtDate(status.access_until)}` : ''}.`
  }
  return (
    <div style={{ marginBottom: 18, padding: '14px 18px', borderRadius: 16, background: tone[0], border: `1.5px solid ${tone[1]}`, color: tone[2], display: 'flex', gap: 12, alignItems: 'flex-start' }}>
      <Clock size={22} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden />
      <div>
        <div style={{ fontWeight: 800, fontSize: 16 }}>{title}</div>
        <div style={{ fontSize: 13.5, marginTop: 2, lineHeight: 1.5 }}>{text}</div>
      </div>
    </div>
  )
}
