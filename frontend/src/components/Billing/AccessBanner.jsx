import { useCallback, useEffect, useState } from 'react'
import { buyPass, getBillingStatus } from '../../services/billingService.js'

/** Student's trial / pass status with a Subscribe button. Renders nothing while payments are off. */
export function useBilling() {
  const [status, setStatus] = useState(null)
  const reload = useCallback(() => getBillingStatus().then(setStatus).catch(() => {}), [])
  useEffect(() => { reload() }, [reload])
  return [status, reload, setStatus]
}

const DEFAULT_PLANS = [
  { id: 'main', name: 'JEE Main', price_paise: 9900, days: 30 },
  { id: 'advanced', name: 'JEE Main + Advanced', price_paise: 19900, days: 30 },
]

/** One button per plan (or only `only`). */
export function SubscribeButton({ status, onDone, only = null, style }) {
  const [busy, setBusy] = useState(null)
  const [msg, setMsg] = useState(null)
  const list = (status?.plans || DEFAULT_PLANS).filter(p => !only || p.id === only)
  const go = async plan => {
    setBusy(plan); setMsg(null)
    try {
      const s = await buyPass(plan)
      if (s) {
        onDone?.(s)
        const until = plan === 'advanced' ? s.advanced_until : s.access_until
        setMsg({ ok: true, text: `Payment successful. Access until ${new Date(until).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}. A receipt is on its way to your email.` })
      }
    } catch (e) {
      setMsg({ ok: false, text: e.message || 'Payment failed. Please try again.' })
    }
    setBusy(null)
  }
  return (
    <span style={{ display: 'inline-flex', flexDirection: 'column', gap: 6, alignItems: 'flex-start' }}>
      <span style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        {list.map(p => (
          <button key={p.id} type="button" className={p.id === 'advanced' ? 'btn-pri' : 'btn-sec'} style={{ fontWeight: 800, whiteSpace: 'nowrap', ...style }} disabled={!!busy} onClick={() => go(p.id)}>
            {busy === p.id ? 'Opening payment…' : `${p.name} · ₹${Math.round(p.price_paise / 100)}`}
          </button>
        ))}
      </span>
      <span style={{ fontSize: 11.5, color: '#64748b' }}>{list[0]?.days || 30} days · one-time payment · no auto-renewal · <a href="/pricing.html" style={{ color: '#6366f1' }}>what's included</a></span>
      {msg && <span style={{ fontSize: 12.5, color: msg.ok ? '#047857' : '#b91c1c', fontWeight: 600 }}>{msg.text}</span>}
    </span>
  )
}

/** "JEE Main Test 1 and JEE Main Test 2" / "The free tests" */
export function freeTestsText(list) {
  const t = (list || []).filter(Boolean)
  if (!t.length) return 'The free tests'
  return t.length === 1 ? t[0] : `${t.slice(0, -1).join(', ')} and ${t[t.length - 1]}`
}

export default function AccessBanner({ status, onChange }) {
  if (!status?.enabled || status.status === 'free') return null
  const left = status.days_left
  const fmt = d => (d ? new Date(d).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) : '')
  const expired = status.status === 'expired'
  const soon = !expired && left <= 2
  const planName = status.plan === 'advanced' ? 'JEE Main + Advanced' : 'JEE Main'
  if (status.status === 'active' && left > 5) {
    return (
      <div style={{ marginBottom: 14, fontSize: 12.5, color: '#047857', fontWeight: 700, display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <span>✓ {planName} plan · {left} days left (until {fmt(status.access_until)})</span>
        {status.plan === 'main' && <SubscribeButton status={status} onDone={onChange} only="advanced" style={{ fontSize: 12, padding: '5px 10px' }} />}
      </div>
    )
  }
  const tone = expired ? ['#fef2f2', '#fecaca', '#991b1b'] : soon ? ['#fffbeb', '#fde68a', '#92400e'] : ['#eef2ff', '#c7d2fe', '#3730a3']
  return (
    <div style={{ marginBottom: 18, padding: '12px 16px', borderRadius: 14, background: tone[0], border: `1.5px solid ${tone[1]}`, display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
      <div style={{ flex: 1, minWidth: 200, color: tone[2] }}>
        <div style={{ fontWeight: 800, fontSize: 14.5 }}>
          {expired ? 'Your access has ended' : status.status === 'trial' ? `Free trial: ${left} day${left === 1 ? '' : 's'} left` : `${planName} plan: ${left} day${left === 1 ? '' : 's'} left`}
        </div>
        <div style={{ fontSize: 12.5 }}>
          {expired ? 'Your results and progress are saved. Choose a plan to start new tests.' : status.status === 'trial' ? `${freeTestsText(status.free_tests)} open until ${fmt(status.access_until)}. Choose a plan to unlock all tests.` : `Until ${fmt(status.access_until)}.`}
        </div>
      </div>
      <SubscribeButton status={status} onDone={onChange} />
    </div>
  )
}
