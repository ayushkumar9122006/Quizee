/**
 * Test planner (admin): upload a test schedule (PDF / image and / or a note) for all students
 * or for one plan; students of that plan see it at the top of their home screen.
 */
import { useEffect, useState } from 'react'
import { CalendarDays, FileText, Trash2 } from 'lucide-react'
import { deleteTestPlan, listTestPlans, openTestPlanFile, uploadTestPlan } from '../../services/adminService.js'
import { AUDIENCES, audienceLabel } from '../../services/categories.js'

export default function TestPlannerAdmin({ onBack }) {
  const [plans, setPlans] = useState(null)
  const [title, setTitle] = useState('')
  const [audience, setAudience] = useState('all')
  const [note, setNote] = useState('')
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const load = () => listTestPlans().then(setPlans).catch(() => setPlans([]))
  useEffect(() => { load() }, [])

  const upload = async e => {
    e.preventDefault()
    setBusy(true); setError(null)
    try {
      await uploadTestPlan({ title: title.trim(), audience, note, file })
      setTitle(''); setNote(''); setFile(null); e.target.reset()
      await load()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Upload failed.')
    }
    setBusy(false)
  }

  const remove = async p => {
    if (!window.confirm(`Remove "${p.title}"? Students will no longer see it.`)) return
    await deleteTestPlan(p.id)
    load()
  }

  return (
    <div className="page-wrap" style={{ maxWidth: 'var(--page-max)', margin: '0 auto', padding: '2rem 1.5rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 14, flexWrap: 'wrap' }}>
        <button className="btn-ghost" onClick={onBack}>← Back</button>
        <div style={{ flex: 1, minWidth: 200 }}>
          <h2 style={{ fontSize: 24, fontWeight: 900, margin: 0, color: '#111827', display: 'flex', alignItems: 'center', gap: 8 }}><CalendarDays size={22} aria-hidden /> Test Planner</h2>
          <p style={{ fontSize: 13, color: '#6b7280', margin: '3px 0 0' }}>Upload the test schedule. Students of the chosen plan see it at the top of their home screen.</p>
        </div>
      </div>

      <form onSubmit={upload} style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: 14, padding: '14px 16px', marginBottom: 18, display: 'grid', gap: 10 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
          <label style={{ fontSize: 12.5, fontWeight: 700 }}>Title
            <input className="inp" required value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. December test schedule" style={{ width: '100%', boxSizing: 'border-box', marginTop: 4 }} />
          </label>
          <label style={{ fontSize: 12.5, fontWeight: 700 }}>Who sees it
            <select className="inp" value={audience} onChange={e => setAudience(e.target.value)} style={{ width: '100%', boxSizing: 'border-box', marginTop: 4 }}>
              {AUDIENCES.map(a => <option key={a.id} value={a.id}>{a.label}</option>)}
            </select>
          </label>
        </div>
        <label style={{ fontSize: 12.5, fontWeight: 700 }}>File (PDF or image, up to 10 MB)
          <input type="file" accept="application/pdf,image/png,image/jpeg,image/webp" onChange={e => setFile(e.target.files?.[0] || null)} style={{ display: 'block', marginTop: 4, fontSize: 13 }} />
        </label>
        <label style={{ fontSize: 12.5, fontWeight: 700 }}>Note (optional, shown to students)
          <textarea className="inp" rows={3} value={note} onChange={e => setNote(e.target.value)} placeholder="e.g. Full syllabus test every Sunday at 9 am. Part tests on Wednesdays." style={{ width: '100%', boxSizing: 'border-box', marginTop: 4, fontSize: 13 }} />
        </label>
        {error && <div style={{ color: '#b91c1c', fontSize: 13 }}>⚠ {error}</div>}
        <div><button className="btn-pri" disabled={busy || !title.trim() || (!file && !note.trim())}>{busy ? 'Uploading…' : 'Publish plan'}</button></div>
      </form>

      <h3 style={{ fontSize: 14, fontWeight: 800, color: '#475569', margin: '0 0 8px' }}>Published plans</h3>
      {plans === null && <p style={{ color: '#94a3b8' }}>Loading…</p>}
      {plans && plans.length === 0 && <p style={{ color: '#94a3b8' }}>No plans yet.</p>}
      <div style={{ display: 'grid', gap: 10 }}>
        {(plans || []).map(p => (
          <div key={p.id} style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: 12, padding: '12px 14px', display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
            <div style={{ flex: 1, minWidth: 200 }}>
              <div style={{ fontWeight: 800 }}>{p.title}</div>
              <div style={{ fontSize: 12, color: '#64748b' }}>{audienceLabel(p.audience)} · {new Date(p.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}</div>
              {p.note && <div style={{ fontSize: 12.5, color: '#334155', marginTop: 4, whiteSpace: 'pre-line' }}>{p.note}</div>}
            </div>
            {p.has_file && <button className="btn-sec" style={{ display: 'flex', alignItems: 'center', gap: 5 }} onClick={() => openTestPlanFile(p).catch(() => alert('Could not open the file.'))}><FileText size={14} aria-hidden /> Open</button>}
            <button className="btn-danger" style={{ display: 'flex', alignItems: 'center', gap: 5 }} onClick={() => remove(p)}><Trash2 size={13} aria-hidden /> Remove</button>
          </div>
        ))}
      </div>
    </div>
  )
}
