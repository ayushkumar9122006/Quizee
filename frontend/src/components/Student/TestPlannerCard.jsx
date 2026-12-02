/** Test planner at the top of the student home: the schedules uploaded for this student's plan. */
import { useEffect, useState } from 'react'
import { CalendarDays, FileText } from 'lucide-react'
import { listTestPlans, openTestPlanFile } from '../../services/adminService.js'

export default function TestPlannerCard() {
  const [plans, setPlans] = useState([])
  const [open, setOpen] = useState(false)
  useEffect(() => { listTestPlans().then(setPlans).catch(() => setPlans([])) }, [])
  if (!plans.length) return null
  const latest = plans[0]
  const shown = open ? plans : [latest]
  return (
    <div style={{ marginBottom: 18, padding: '12px 16px', borderRadius: 14, background: '#f0f9ff', border: '1.5px solid #bae6fd' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#075985', fontWeight: 800, fontSize: 14.5, marginBottom: 6 }}>
        <CalendarDays size={18} aria-hidden /> Test planner
      </div>
      {shown.map(p => (
        <div key={p.id} style={{ display: 'flex', gap: 10, alignItems: 'flex-start', flexWrap: 'wrap', padding: '6px 0', borderTop: p === shown[0] ? 'none' : '1px solid #e0f2fe' }}>
          <div style={{ flex: 1, minWidth: 180 }}>
            <div style={{ fontWeight: 700, color: '#0c4a6e', fontSize: 13.5 }}>{p.title}</div>
            {p.note && <div style={{ fontSize: 12.5, color: '#0369a1', whiteSpace: 'pre-line' }}>{p.note}</div>}
          </div>
          {p.has_file && (
            <button className="btn-sec" style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12.5, padding: '6px 11px' }}
              onClick={() => openTestPlanFile(p).catch(() => alert('Could not open the plan. Please try again.'))}>
              <FileText size={14} aria-hidden /> View plan
            </button>
          )}
        </div>
      ))}
      {plans.length > 1 && (
        <button type="button" onClick={() => setOpen(o => !o)} style={{ background: 'none', border: 'none', color: '#0369a1', fontWeight: 700, fontSize: 12.5, cursor: 'pointer', padding: '4px 0 0' }}>
          {open ? 'Show only the latest' : `Show all ${plans.length} plans`}
        </button>
      )}
    </div>
  )
}
