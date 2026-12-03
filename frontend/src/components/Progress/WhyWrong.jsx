/**
 * Phase 8 — "Why my score is stuck".
 *
 *   ReasonChips    one-tap "why did I get it wrong / leave it" (tap again to clear)
 *   WhyWrongPanel  every wrong, partly right and skipped question of one test, with chips (result page)
 *   LeaksCard      "Your top 3 leaks" on My Progress
 *   ReasonSummary  tagged reasons across the chosen tests
 *   RangePicker    All · Last 5 · Last 10 · Last 20
 */
import { useState } from 'react'
import { Droplets, HelpCircle, Eye, UserCheck } from 'lucide-react'
import { Panel, SubjectDot } from './ui.jsx'

// wrong: fits a wrong / partly right answer; skipped: fits a question left blank (server checks the same)
export const REASONS = [
  { key: 'concept', label: 'Concept not clear', short: 'Concept', wrong: true, skipped: true },
  { key: 'formula', label: 'Formula slip', short: 'Formula', wrong: true, skipped: true },
  { key: 'calculation', label: 'Calculation mistake', short: 'Calculation', wrong: true },
  { key: 'misread', label: 'Misread the question', short: 'Misread', wrong: true },
  { key: 'guess', label: 'Guessed', short: 'Guessed', wrong: true },
  { key: 'time', label: 'Time pressure', short: 'Time', wrong: true, skipped: true },
  { key: 'unsure', label: 'Not sure, left it', short: 'Not sure', skipped: true },
]

/** Question heading for the chips: wrong vs not attempted */
export function reasonPrompt(kind) {
  return kind === 'skipped' ? 'Why did you leave it?' : 'Why did you get it wrong?'
}
const LABEL = Object.fromEntries(REASONS.map(r => [r.key, r.label]))

export function ReasonChips({ value = null, onPick, compact = false, kind = 'wrong' }) {
  const list = REASONS.filter(r => (kind === 'skipped' ? r.skipped : r.wrong))
  const [saving, setSaving] = useState(null)
  const [err, setErr] = useState(null)
  const pick = async (key) => {
    const next = value === key ? null : key
    setSaving(key); setErr(null)
    try { await onPick(next) } catch (e) { setErr(e?.response?.data?.detail || 'Could not save. Try again.') } finally { setSaving(null) }
  }
  return (
    <div>
      <div role="group" aria-label={reasonPrompt(kind)} style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
        {list.map(r => {
          const on = value === r.key
          return (
            <button
              key={r.key}
              type="button"
              aria-pressed={on}
              disabled={saving !== null}
              onClick={() => pick(r.key)}
              title={r.label}
              style={{
                padding: compact ? '4px 10px' : '6px 12px', borderRadius: 20, fontSize: compact ? 11.5 : 12.5, fontWeight: 700,
                cursor: saving !== null ? 'wait' : 'pointer', border: '1.5px solid', minHeight: 30,
                borderColor: on ? '#6366f1' : '#e2e8f0', background: on ? '#eef2ff' : '#fff', color: on ? '#4338ca' : '#475569',
                opacity: saving !== null && saving !== r.key ? 0.6 : 1,
              }}
            >
              {on ? '✓ ' : ''}{r.short}
            </button>
          )
        })}
      </div>
      {err && <div role="alert" style={{ fontSize: 12, color: '#b91c1c', marginTop: 4 }}>{err}</div>}
    </div>
  )
}

/**
 * items:  [{ question_id, number, subject, chapter, kind (wrong | partial | skipped), marks_lost, reason }]
 * reasons: { [question_id]: reason }  (owned by the result page, shared with question review)
 */
export function WhyWrongPanel({ items, reasons, onSet }) {
  if (!items) return null
  if (!items.length) return null
  const tagged = items.filter(i => reasons[i.question_id]).length
  return (
    <Panel
      title="Why did you lose these marks?"
      icon={<HelpCircle size={18} color="#6366f1" aria-hidden />}
      right={<span style={{ fontSize: 12, color: tagged === items.length ? '#047857' : '#64748b', fontWeight: 700 }}>{tagged} of {items.length} tagged</span>}
    >
      <p style={{ fontSize: 13, color: '#64748b', margin: '0 0 12px', lineHeight: 1.5 }}>
        One tap for each wrong or skipped question. Only you know why; My Progress adds these up across tests to show your repeated mistakes.
      </p>
      <div style={{ display: 'grid', gap: 10 }}>
        {items.map(i => (
          <div key={i.question_id} style={{ padding: '10px 12px', border: '1px solid #eef2f7', borderRadius: 12 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 8, fontSize: 13 }}>
              <span style={{ fontWeight: 900, color: '#0f172a' }}>Q{i.number}</span>
              <SubjectDot subject={i.subject} />
              <span style={{ color: '#475569', fontWeight: 600, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>{i.subject}{i.chapter && i.chapter !== 'Untagged' ? ` · ${i.chapter}` : ''}</span>
              <span style={{ marginLeft: 'auto', fontWeight: 800, color: i.kind === 'partial' ? '#5b21b6' : i.kind === 'skipped' ? '#64748b' : '#b91c1c', whiteSpace: 'nowrap' }}>
                {i.kind === 'partial' ? `Partial · −${i.marks_lost} marks` : i.kind === 'skipped' ? `Not attempted · ${i.marks_lost} marks missed` : `Wrong · −${i.marks_lost} marks`}
              </span>
            </div>
            <ReasonChips compact kind={i.kind} value={reasons[i.question_id] || null} onPick={r => onSet(i.question_id, r)} />
          </div>
        ))}
      </div>
    </Panel>
  )
}

export function RangePicker({ range, value, onChange, busy }) {
  if (!range || !onChange) return null
  const choices = [null, ...(range.choices || [5, 10, 20])]
  return (
    <div role="group" aria-label="Tests to include" style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
      {choices.map(c => {
        const on = (value || null) === c
        const disabled = busy || (c !== null && range.tests_total <= c)   // same as All
        return (
          <button
            key={c ?? 'all'}
            type="button"
            aria-pressed={on}
            disabled={disabled && !on}
            onClick={() => onChange(c)}
            style={{
              padding: '5px 12px', borderRadius: 20, border: '1.5px solid', fontSize: 12, fontWeight: 700, minHeight: 30,
              borderColor: on ? '#6366f1' : '#e2e8f0', background: on ? '#eef2ff' : '#fff', color: on ? '#4338ca' : '#475569',
              cursor: disabled && !on ? 'not-allowed' : 'pointer', opacity: disabled && !on ? 0.45 : 1,
            }}
          >
            {c === null ? `All ${range.tests_total}` : `Last ${c}`}
          </button>
        )
      })}
    </div>
  )
}

export function LeaksCard({ leaks, adminView = false, tests }) {
  if (!leaks?.length) return null
  return (
    <Panel
      title={adminView ? 'Top leaks' : 'Your top leaks'}
      icon={<Droplets size={18} color="#6366f1" aria-hidden />}
      right={<span style={{ fontSize: 12, color: '#94a3b8' }}>Where the most marks went in {tests} test{tests !== 1 ? 's' : ''}</span>}
    >
      <div style={{ display: 'grid', gap: 10 }}>
        {leaks.map((l, idx) => (
          <div key={l.kind + (l.reason || '') + idx} style={{ display: 'grid', gridTemplateColumns: 'auto minmax(0,1fr)', gap: 12, padding: '12px 14px', border: '1px solid #fde68a', background: '#fffbeb', borderRadius: 14 }}>
            <div style={{ width: 30, height: 30, borderRadius: '50%', background: '#f59e0b', color: '#fff', fontWeight: 900, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>{idx + 1}</div>
            <div style={{ minWidth: 0 }}>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, flexWrap: 'wrap' }}>
                <span style={{ fontWeight: 900, color: '#111827', fontSize: 15 }}>{l.title}</span>
                <span style={{ fontWeight: 900, color: '#b45309', fontSize: 15, fontVariantNumeric: 'tabular-nums' }}>−{l.marks_lost} marks</span>
                <span style={{ fontSize: 12, color: '#92400e' }}>(about {l.per_test} per test)</span>
              </div>
              <div style={{ fontSize: 13, color: '#374151', marginTop: 3, lineHeight: 1.45 }}>{l.detail}</div>
              <div style={{ fontSize: 13, color: '#1f2937', marginTop: 6, lineHeight: 1.45 }}><strong>Next test:</strong> {l.action}</div>
              <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 6, display: 'flex', alignItems: 'center', gap: 4 }}>
                {l.source === 'you_marked'
                  ? <><UserCheck size={12} aria-hidden /> {adminView ? 'tagged by the student' : 'from the reasons you tagged'}</>
                  : <><Eye size={12} aria-hidden /> seen in {adminView ? 'their' : 'your'} answers</>}
              </div>
            </div>
          </div>
        ))}
      </div>
      <p style={{ fontSize: 11.5, color: '#94a3b8', margin: '10px 0 0' }}>A question can count in more than one leak, so these do not add up to your total.</p>
    </Panel>
  )
}

export function ReasonSummary({ data, adminView = false }) {
  if (!data) return null
  const { rows = [], tagged = 0, untagged = 0 } = data
  if (!tagged && !untagged) return null
  const max = Math.max(1, ...rows.map(r => r.marks_lost))
  return (
    <Panel title="Why marks were lost" icon={<HelpCircle size={18} color="#6366f1" aria-hidden />}
      right={<span style={{ fontSize: 12, color: '#94a3b8' }}>{tagged} of {tagged + untagged} wrong or skipped questions tagged</span>}>
      {!tagged ? (
        <p style={{ fontSize: 13, color: '#64748b', margin: 0, lineHeight: 1.5 }}>
          {adminView
            ? 'This student has not tagged any wrong or skipped questions yet.'
            : <>No reasons tagged yet. Open a test result and, under <strong>Why did you lose these marks?</strong>, tap one reason for each wrong or skipped question. Your repeated mistakes will show here.</>}
        </p>
      ) : (
        <>
          <div style={{ display: 'grid', gap: 12 }}>
            {rows.map(r => (
              <div key={r.reason} style={{ fontSize: 13 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', marginBottom: 4 }}>
                  <span style={{ fontWeight: 800, color: '#1e293b' }}>{LABEL[r.reason] || r.label}</span>
                  <span style={{ color: '#475569', fontVariantNumeric: 'tabular-nums' }}>
                    {r.skipped ? (r.wrong ? `${r.wrong} wrong + ${r.skipped} skipped` : `${r.skipped} skipped`) : `${r.questions} Q`} · −{r.marks_lost} marks
                    <span style={{ color: '#94a3b8' }}> · {Object.entries(r.subjects || {}).sort((a, b) => b[1] - a[1]).map(([s, n]) => `${s} ${n}`).join(', ')}</span>
                  </span>
                </div>
                <div style={{ height: 8, background: '#f1f5f9', borderRadius: 6, overflow: 'hidden' }}>
                  <div style={{ width: `${(100 * r.marks_lost) / max}%`, height: '100%', background: '#6366f1', borderRadius: 6 }} />
                </div>
              </div>
            ))}
          </div>
          {untagged > 0 && !adminView && (
            <p style={{ fontSize: 12, color: '#94a3b8', margin: '10px 0 0' }}>{untagged} wrong or skipped question{untagged !== 1 ? 's are' : ' is'} not tagged yet. Tag them on each test's result page for a clearer picture.</p>
          )}
        </>
      )}
    </Panel>
  )
}
