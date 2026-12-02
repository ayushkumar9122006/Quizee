import { useCallback, useEffect, useState } from 'react'
import { buyPass, getBillingStatus } from '../../services/billingService.js'

/** Student's trial / pass status with a Subscribe button. Renders nothing while payments are off. */
export function useBilling() {
  const [status, setStatus] = useState(null)
  const reload = useCallback(() => getBillingStatus().then(setStatus).catch(() => {}), [])
  useEffect(() => { reload() }, [reload])
  return [status, reload, setStatus]
}

export function SubscribeButton({ status, onDone, label, style }) {
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  const price = Math.round((status?.price_paise || 10000) / 100)
  const go = async () => {
    setBusy(true); setMsg(null)
    try {
      const s = await buyPass()
      if (s) { onDone?.(s); setMsg({ ok: true, text: `Payment successful. Access until ${new Date(s.access_until).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}. A receipt is on its way to your email.` }) }
    } catch (e) {
      setMsg({ ok: false, text: e.message || 'Payment failed. Please try again.' })
    }
    setBusy(false)
  }
  return (
    <span style={{ display: 'inline-flex', flexDirection: 'column', gap: 6, alignItems: 'flex-start' }}>
      <button type="button" className="btn-pri" style={{ fontWeight: 800, whiteSpace: 'nowrap', ...style }} disabled={busy} onClick={go}>
        {busy ? 'Opening payment…' : (label || `Subscribe · ₹${price} for ${status?.pass_days || 30} days`)}
      </button>
      {msg && <span style={{ fontSize: 12.5, color: msg.ok ? '#047857' : '#b91c1c', fontWeight: 600 }}>{msg.text}</span>}
    </span>
  )
}

export default function AccessBanner({ status, onChange }) {
  if (!status?.enabled || status.status === 'free') return null
  const left = status.days_left
  const until = status.access_until ? new Date(status.access_until).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) : ''
  const expired = status.status === 'expired'
  const soon = !expired && left <= 2
  if (status.status === 'active' && left > 5) {
    return <div style={{ marginBottom: 14, fontSize: 12.5, color: '#047857', fontWeight: 700 }}>✓ Pass active · {left} days left (until {until})</div>
  }
  const tone = expired ? ['#fef2f2', '#fecaca', '#991b1b'] : soon ? ['#fffbeb', '#fde68a', '#92400e'] : ['#eef2ff', '#c7d2fe', '#3730a3']
  return (
    <div style={{ marginBottom: 18, padding: '12px 16px', borderRadius: 14, background: tone[0], border: `1.5px solid ${tone[1]}`, display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
      <div style={{ flex: 1, minWidth: 200, color: tone[2] }}>
        <div style={{ fontWeight: 800, fontSize: 14.5 }}>
          {expired ? 'Your access has ended' : status.status === 'trial' ? `Free trial: ${left} day${left === 1 ? '' : 's'} left` : `Pass: ${left} day${left === 1 ? '' : 's'} left`}
        </div>
        <div style={{ fontSize: 12.5 }}>
          {expired ? 'Your results and progress are saved. Subscribe to start new tests.' : `Full access until ${until}. Then ₹${Math.round(status.price_paise / 100)} for ${status.pass_days} days, no auto-renewal.`}
        </div>
      </div>
      <SubscribeButton status={status} onDone={onChange} label={expired ? undefined : 'Subscribe now'} />
    </div>
  )
}
