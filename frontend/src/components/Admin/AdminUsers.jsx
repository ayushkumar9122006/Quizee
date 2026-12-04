/**
 * All users (students and admins) with search, paging and delete.
 * Deleting a student removes their attempts, results and payments; other students are re-ranked.
 */
import { useEffect, useState } from 'react'
import { Trash2 } from 'lucide-react'
import { deleteUser, listUsers } from '../../services/adminService.js'

const day = d => (d ? new Date(d).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '—')

export default function AdminUsers({ onBack }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [role, setRole] = useState('')
  const [target, setTarget] = useState(null)
  const [typed, setTyped] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)

  const load = () => listUsers({ page, q: q.trim(), role }).then(d => { setData(d); setError(null) })
    .catch(e => setError(e?.response?.data?.detail || 'Could not load users.'))
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t) }, [page, q, role]) // eslint-disable-line react-hooks/exhaustive-deps

  const confirmDelete = async () => {
    setBusy(true)
    try {
      const r = await deleteUser(target.id)
      setMsg(`Deleted ${r.deleted.name} (${r.deleted.email})${r.deleted.tests_written ? ` and ${r.deleted.tests_written} test result(s)` : ''}.`)
      setTarget(null); setTyped('')
      await load()
    } catch (e) {
      alert(e?.response?.data?.detail || 'Could not delete this user.')
    }
    setBusy(false)
  }

  return (
    <div className="page-wrap" style={{ maxWidth: 'var(--page-max)', margin: '0 auto', padding: '2rem 1.5rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 14, flexWrap: 'wrap' }}>
        <button className="btn-ghost" onClick={onBack}>← Back</button>
        <div style={{ flex: 1, minWidth: 200 }}>
          <h2 style={{ fontSize: 24, fontWeight: 900, margin: 0, color: '#111827' }}>Users</h2>
          <p style={{ fontSize: 13, color: '#6b7280', margin: '3px 0 0' }}>
            {data ? `${data.counts.student} students · ${data.counts.admin} admins` : 'Everyone with an account'}
          </p>
        </div>
      </div>
      {msg && <div style={{ padding: '9px 13px', background: '#ecfdf5', border: '1px solid #a7f3d0', borderRadius: 10, fontSize: 13, color: '#065f46', marginBottom: 12 }}>✓ {msg}</div>}
      {error && <div style={{ color: '#b91c1c', marginBottom: 12 }}>⚠ {error}</div>}

      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
        <input className="inp-sm" placeholder="Search name or email" value={q} onChange={e => { setQ(e.target.value); setPage(1) }} style={{ flex: 1, minWidth: 200 }} />
        <select className="inp-sm" value={role} onChange={e => { setRole(e.target.value); setPage(1) }}>
          <option value="">Everyone</option>
          <option value="student">Students</option>
          <option value="admin">Admins</option>
        </select>
      </div>

      <div style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: 14, overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, minWidth: 640 }}>
          <thead>
            <tr style={{ color: '#64748b', fontSize: 11, textAlign: 'left', borderBottom: '1.5px solid #f1f5f9' }}>
              <th style={{ padding: 10 }}>NAME</th><th>ROLE</th><th>TESTS</th><th>JOINED</th><th />
            </tr>
          </thead>
          <tbody>
            {(data?.users || []).map(u => (
              <tr key={u.id} style={{ borderBottom: '1px solid #f8fafc' }}>
                <td style={{ padding: 10 }}><div style={{ fontWeight: 800 }}>{u.name}{u.is_me ? ' (you)' : ''}</div><div style={{ fontSize: 11.5, color: '#94a3b8' }}>{u.email}</div></td>
                <td><span className={`tag ${u.role === 'admin' ? 'tag-purple' : 'tag-green'}`} style={{ fontSize: 10.5 }}>{u.role}</span></td>
                <td>{u.role === 'admin' ? `${u.tests_created} created` : `${u.tests_written} written`}</td>
                <td>{day(u.joined)}</td>
                <td style={{ textAlign: 'right', paddingRight: 10 }}>
                  {!u.is_me && (
                    <button className="btn-danger" style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }} onClick={() => { setTarget(u); setTyped(''); setMsg(null) }}>
                      <Trash2 size={13} aria-hidden /> Delete
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {data && data.users.length === 0 && <p style={{ textAlign: 'center', color: '#94a3b8', padding: '1.5rem' }}>No users match.</p>}
      </div>
      {data && data.pages > 1 && (
        <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 10, marginTop: 12, fontSize: 13 }}>
          <button className="btn-sec" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>← Prev</button>
          <span>Page {data.page} of {data.pages} · {data.total} users</span>
          <button className="btn-sec" disabled={page >= data.pages} onClick={() => setPage(p => p + 1)}>Next →</button>
        </div>
      )}

      {target && (
        <div role="dialog" aria-modal="true" style={{ position: 'fixed', inset: 0, background: 'rgba(10,10,25,.55)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 600, padding: 16 }}>
          <div style={{ background: '#fff', borderRadius: 16, padding: '1.4rem', maxWidth: 420, width: '100%' }}>
            <h3 style={{ margin: '0 0 6px', fontSize: 17, color: '#991b1b' }}>Delete this user permanently?</h3>
            <p style={{ margin: '0 0 10px', fontSize: 13.5 }}><b>{target.name}</b> · {target.email} ({target.role})</p>
            <p style={{ margin: '0 0 10px', fontSize: 13, color: '#4b5563', lineHeight: 1.55 }}>
              {target.role === 'student'
                ? `Their account, ${target.tests_written} test result(s), progress, mistake notebook and payment records are deleted. Ranks of those tests are recalculated.`
                : 'Admins can be deleted only if they created no tests or notices.'}
              {' '}This cannot be undone. Type their email to confirm:
            </p>
            <input className="inp-sm" value={typed} onChange={e => setTyped(e.target.value)} placeholder={target.email} autoFocus style={{ width: '100%', boxSizing: 'border-box', marginBottom: 12 }} />
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn-sec" style={{ flex: 1 }} onClick={() => setTarget(null)} disabled={busy}>Cancel</button>
              <button style={{ flex: 1, padding: 10, borderRadius: 10, border: 'none', fontWeight: 700, color: '#fff', background: typed.trim().toLowerCase() === target.email.toLowerCase() && !busy ? '#dc2626' : '#fca5a5' }}
                disabled={typed.trim().toLowerCase() !== target.email.toLowerCase() || busy} onClick={confirmDelete}>
                {busy ? 'Deleting…' : 'Delete forever'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
