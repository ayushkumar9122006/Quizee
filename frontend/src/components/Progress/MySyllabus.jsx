import { useEffect, useMemo, useState } from 'react'
import { BookOpenCheck, Sparkles, Check } from 'lucide-react'
import { getMySyllabus, setMySyllabus, getStudentSyllabus, SYLLABUS_STATUSES } from '../../services/syllabusService.js'
import { Loading, ErrorBox, SubjectDot } from './ui.jsx'

const STATUS = Object.fromEntries(SYLLABUS_STATUSES.map(s => [s.key, s]))

function CoverageBar({ pct, height = 8 }) {
  return (
    <div style={{ height, borderRadius: height, background: '#eef2f7', overflow: 'hidden' }} aria-hidden>
      <div style={{ width: `${Math.min(100, pct || 0)}%`, height: '100%', background: 'linear-gradient(90deg,#10b981,#6366f1)', borderRadius: height }} />
    </div>
  )
}

/**
 * My Syllabus: Done / Half done / Not started for every JEE chapter.
 * Each tap saves at once (tap the chosen one again to clear it). studentId = admin view, read only.
 */
export default function MySyllabus({ onBack, studentId = null, onSaved }) {
  const readOnly = Boolean(studentId)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [subject, setSubject] = useState('Physics')
  const [onlyUnmarked, setOnlyUnmarked] = useState(false)
  const [saving, setSaving] = useState(null)
  const [msg, setMsg] = useState(null)

  const load = async () => {
    setError(null)
    try { setData(studentId ? await getStudentSyllabus(studentId) : await getMySyllabus()) } catch (e) { setError(e?.response?.data?.detail || 'Could not load the syllabus.') }
  }
  useEffect(() => { load() }, [studentId]) // eslint-disable-line react-hooks/exhaustive-deps

  const save = async (items, source = 'student', key = 'x') => {
    setSaving(key); setMsg(null)
    try {
      const d = await setMySyllabus(items, source)
      setData(d)
      setMsg({ ok: true, text: 'Saved' })
      onSaved?.()
    } catch (e) {
      setMsg({ ok: false, text: e?.response?.data?.detail || 'Could not save. Try again.' })
    } finally { setSaving(null) }
  }

  const subj = useMemo(() => data?.subjects?.find(s => s.subject === subject), [data, subject])
  const suggestions = useMemo(() => (data?.subjects || []).flatMap(s => s.chapters.filter(c => c.suggestion).map(c => ({ subject: s.subject, chapter: c.chapter, status: c.suggestion.status }))), [data])

  if (error) return <div className="page-wrap" style={{ maxWidth: 820, margin: '0 auto', padding: '2rem 1.25rem' }}>{onBack && <button className="btn-ghost" onClick={onBack}>← Back</button>}<div style={{ marginTop: 12 }}><ErrorBox text={error} onRetry={load} /></div></div>
  if (!data) return <Loading text="Loading your syllabus…" />

  const rows = (subj?.chapters || []).filter(c => !onlyUnmarked || !c.status)
  const unmarked = data.counts?.unset || 0

  return (
    <div className="page-wrap" style={{ maxWidth: 820, margin: '0 auto', padding: '2rem 1.25rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 14, flexWrap: 'wrap' }}>
        {onBack && <button className="btn-ghost" onClick={onBack}>← Back</button>}
        <div style={{ flex: 1, minWidth: 200 }}>
          <h2 style={{ fontSize: 24, fontWeight: 900, margin: 0, color: '#111827', display: 'flex', alignItems: 'center', gap: 8 }}><BookOpenCheck size={22} aria-hidden color="#6366f1" />{readOnly ? 'Syllabus map' : 'My Syllabus'}</h2>
          <p style={{ color: '#64748b', fontSize: 13, margin: '4px 0 0', lineHeight: 1.5 }}>
            {readOnly ? 'How far this student has studied each chapter (set by the student).' : 'Mark how far you have studied each chapter. Chapters you have not started are kept out of your weak chapters and mistakes, so unfinished syllabus does not count against you. Update it as you study.'}
          </p>
        </div>
      </div>

      <div className="syl-summary">
        <div>
          <div style={{ fontSize: 12, fontWeight: 800, color: '#64748b', letterSpacing: '.04em' }}>SYLLABUS COVERED</div>
          <div style={{ fontSize: 30, fontWeight: 900, color: '#111827', lineHeight: 1.1 }}>{data.coverage_pct}%</div>
          <div style={{ fontSize: 12, color: '#94a3b8' }}>Done = 1, Half done = ½</div>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignContent: 'center' }}>
          {SYLLABUS_STATUSES.map(s => (
            <span key={s.key} style={{ padding: '5px 11px', borderRadius: 20, background: s.bg, color: s.color, fontWeight: 800, fontSize: 12.5 }}>{s.label}: {data.counts?.[s.key] || 0}</span>
          ))}
          <span style={{ padding: '5px 11px', borderRadius: 20, background: '#fff', border: '1px dashed #cbd5e1', color: '#64748b', fontWeight: 700, fontSize: 12.5 }}>Not marked: {unmarked}</span>
        </div>
      </div>

      {!readOnly && suggestions.length > 0 && (
        <div className="syl-suggest">
          <Sparkles size={18} aria-hidden color="#7c3aed" style={{ flexShrink: 0, marginTop: 2 }} />
          <div style={{ flex: 1 }}>
            <b style={{ color: '#4c1d95' }}>{suggestions.length} suggestion{suggestions.length !== 1 ? 's' : ''} from your tests</b>
            <div style={{ fontSize: 12.5, color: '#6d28d9', marginTop: 2 }}>Shown under the chapters below. Check them, or apply all at once (you can change any later).</div>
          </div>
          <button type="button" className="btn-pri" style={{ fontSize: 13, padding: "8px 14px" }} disabled={saving !== null} onClick={() => save(suggestions, 'suggestion', 'all')}>
            {saving === 'all' ? 'Saving…' : 'Apply all'}
          </button>
        </div>
      )}

      <div role="tablist" aria-label="Subject" className="syl-tabs">
        {(data.subjects || []).map(s => (
          <button key={s.subject} type="button" role="tab" aria-selected={s.subject === subject} className={`syl-tab${s.subject === subject ? ' on' : ''}`} onClick={() => setSubject(s.subject)}>
            <span style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 800 }}><SubjectDot subject={s.subject} size={9} />{s.subject}</span>
            <CoverageBar pct={s.coverage_pct} height={5} />
            <span style={{ fontSize: 11.5, color: '#64748b' }}>{s.coverage_pct}% covered</span>
          </button>
        ))}
      </div>

      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, margin: '4px 0 10px', flexWrap: 'wrap' }}>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13, color: '#475569', cursor: 'pointer' }}>
          <input type="checkbox" checked={onlyUnmarked} onChange={e => setOnlyUnmarked(e.target.checked)} /> Only chapters not marked yet
        </label>
        {msg && <span role="status" style={{ fontSize: 12.5, fontWeight: 700, color: msg.ok ? '#047857' : '#b91c1c' }}>{msg.ok && <Check size={13} aria-hidden style={{ verticalAlign: '-2px' }} />} {msg.text}</span>}
      </div>

      <div style={{ display: 'grid', gap: 8 }}>
        {rows.length === 0 && <p style={{ color: '#94a3b8', fontSize: 14, textAlign: 'center', padding: 20 }}>Every {subject} chapter is marked.</p>}
        {rows.map(c => (
          <div key={c.chapter} className="syl-row">
            <div style={{ minWidth: 0 }}>
              <div style={{ fontWeight: 800, color: '#1e293b', fontSize: 14.5 }}>{c.chapter}</div>
              {c.suggestion && !readOnly && (
                <div style={{ fontSize: 12, color: '#6d28d9', marginTop: 3 }}>
                  Suggested: <b>{STATUS[c.suggestion.status]?.label}</b> · {c.suggestion.why}
                </div>
              )}
            </div>
            <div role="group" aria-label={`${c.chapter} status`} className="syl-seg">
              {SYLLABUS_STATUSES.map(s => {
                const on = c.status === s.key
                const sug = !c.status && c.suggestion?.status === s.key
                return (
                  <button key={s.key} type="button" aria-pressed={on} disabled={readOnly || saving !== null}
                    onClick={() => save([{ subject, chapter: c.chapter, status: on ? 'unset' : s.key }], 'student', c.chapter)}
                    style={{ borderColor: on ? s.border : sug ? '#c4b5fd' : '#e2e8f0', background: on ? s.bg : '#fff', color: on ? s.color : '#475569',
                      borderStyle: sug ? 'dashed' : 'solid', cursor: readOnly ? 'default' : 'pointer' }}>
                    {on && <Check size={13} aria-hidden style={{ verticalAlign: '-2px', marginRight: 3 }} />}{s.short}
                  </button>
                )
              })}
            </div>
          </div>
        ))}
      </div>
      {!readOnly && <p style={{ fontSize: 12, color: '#94a3b8', margin: '16px 0 0', lineHeight: 1.5 }}>Tap a chosen status again to clear it. Each test uses the status a chapter had on the test date (your first mark also counts for tests before it), so update chapters as you finish them.</p>}
    </div>
  )
}
