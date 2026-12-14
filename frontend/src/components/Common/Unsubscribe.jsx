/** Page opened from the "Unsubscribe" link in an announcement email (?unsubscribe=<token>); no login needed. */
import { useEffect, useState } from 'react'
import { MailX, MailCheck } from 'lucide-react'
import { unsubscribe } from '../../services/emailService.js'

export default function Unsubscribe({ token, onDone }) {
  const [state, setState] = useState({ status: 'working' })

  const run = subscribe => {
    setState(s => ({ ...s, status: 'working' }))
    unsubscribe(token, subscribe)
      .then(r => setState({ status: r.subscribed ? 'on' : 'off', email: r.email }))
      .catch(e => setState({ status: 'error', error: e?.response?.data?.detail || 'Could not reach QuiZee. Try again in a minute.' }))
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { run(false) }, [token])

  const off = state.status === 'off'
  return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', background: '#f4f6fb', padding: 16 }}>
      <div style={{ background: '#fff', borderRadius: 18, border: '1px solid #e5e7eb', padding: '28px 26px', maxWidth: 420, width: '100%', textAlign: 'center' }}>
        <div style={{ width: 48, height: 48, borderRadius: 14, margin: '0 auto 14px', display: 'flex', alignItems: 'center', justifyContent: 'center', background: off ? '#fef2f2' : '#eef2ff' }}>
          {off ? <MailX size={24} color="#dc2626" aria-hidden /> : <MailCheck size={24} color="#6366f1" aria-hidden />}
        </div>
        {state.status === 'working' && <p style={{ color: '#64748b', margin: 0 }}>One moment…</p>}
        {state.status === 'error' && <p role="alert" style={{ color: '#b91c1c', margin: 0 }}>{state.error}</p>}
        {off && (
          <>
            <h1 style={{ fontSize: 20, margin: '0 0 8px', color: '#0f172a' }}>You are unsubscribed</h1>
            <p style={{ color: '#475569', fontSize: 14, lineHeight: 1.5, margin: '0 0 18px' }}>
              {state.email} will not get QuiZee announcement emails any more. Password reset codes and payment receipts still come.
            </p>
            <button type="button" className="btn-sec" onClick={() => run(true)}>Subscribe again</button>
          </>
        )}
        {state.status === 'on' && (
          <>
            <h1 style={{ fontSize: 20, margin: '0 0 8px', color: '#0f172a' }}>You are subscribed again</h1>
            <p style={{ color: '#475569', fontSize: 14, lineHeight: 1.5, margin: '0 0 18px' }}>{state.email} will get QuiZee announcements, such as new tests.</p>
          </>
        )}
        <div style={{ marginTop: 14 }}>
          <button type="button" className="btn-pri" onClick={onDone}>Open QuiZee</button>
        </div>
      </div>
    </div>
  )
}
