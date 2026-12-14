/**
 * Phase 8 — "Why my score is stuck".
 *
 *   ReasonChips    one-tap "why did I get it wrong / leave it" (tap again to clear)
 *   WhyWrongPanel  result page card: "x of y tagged" + button to Question Review (chips are under each question)
 *   LeaksCard      "Your top 3 leaks" on My Progress
 *   ReasonSummary  tagged reasons across the chosen tests
 *   NotStudiedPanel chapters marked "Chapter not studied yet", updated after every test
 *   RangePicker    All · Last 5 · Last 10 · Last 20
 */
import { useState } from 'react'
import { Droplets, HelpCircle, Eye, UserCheck, BookX, CircleCheck, TrendingUp, TrendingDown, Minus, Lightbulb } from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import { Panel, SubjectDot, fmtDate, shortTitle } from './ui.jsx'

// The same 9 reasons for a wrong / partly right answer and for a skipped question (server checks the same list).
// "guess" is an old reason: no longer offered, but a question already tagged with it still shows it.
export const REASONS = [
  { key: 'not_studied', label: 'Chapter not studied yet', wrong: true, skipped: true },
  { key: 'formula', label: 'Formula not remembered', wrong: true, skipped: true },
  { key: 'time', label: 'Lack of time', wrong: true, skipped: true },
  { key: 'unsure', label: 'Not confident to solve', wrong: true, skipped: true },
  { key: 'fear', label: 'Fear of the question', wrong: true, skipped: true },
  { key: 'concept', label: 'Could not recall the concept (lack of revision)', wrong: true, skipped: true },
  { key: 'calculation', label: 'Calculation mistake', wrong: true, skipped: true },
  { key: 'not_understood', label: 'Did not understand the question', wrong: true, skipped: true },
  { key: 'misread', label: 'Misread the question', wrong: true, skipped: true },
  { key: 'guess', label: 'Guessed', old: true },
]

/** Question heading for the chips: wrong vs not attempted */
export function reasonPrompt(kind) {
  return kind === 'skipped' ? 'Why did you leave it?' : 'Why did you get it wrong?'
}
const LABEL = Object.fromEntries(REASONS.map(r => [r.key, r.label]))

export function ReasonChips({ value = null, onPick, compact = false, kind = 'wrong' }) {
  // an old reason already on this question stays visible so it can be cleared
  const list = REASONS.filter(r => (kind === 'skipped' ? r.skipped : r.wrong) || r.key === value)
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
              style={{
                padding: compact ? '4px 10px' : '6px 12px', borderRadius: 20, fontSize: compact ? 11.5 : 12.5, fontWeight: 700,
                cursor: saving !== null ? 'wait' : 'pointer', border: '1.5px solid', minHeight: 30,
                borderColor: on ? '#6366f1' : '#e2e8f0', background: on ? '#eef2ff' : '#fff', color: on ? '#4338ca' : '#475569',
                opacity: saving !== null && saving !== r.key ? 0.6 : 1,
              }}
            >
              {on ? '✓ ' : ''}{r.label}
            </button>
          )
        })}
      </div>
      {err && <div role="alert" style={{ fontSize: 12, color: '#b91c1c', marginTop: 4 }}>{err}</div>}
    </div>
  )
}

/**
 * Short card on the result page: how many wrong / skipped questions still need a reason,
 * and a button that opens Question-by-Question Review (the chips sit under each question there,
 * so the student sees the question while choosing).
 * items:  [{ question_id, kind (wrong | partial | skipped), ... }]
 * reasons: { [question_id]: reason }  (owned by the result page, shared with question review)
 */
export function WhyWrongPanel({ items, reasons, onOpen }) {
  if (!items || !items.length) return null
  const tagged = items.filter(i => reasons[i.question_id]).length
  const wrong = items.filter(i => i.kind !== 'skipped').length
  const skipped = items.length - wrong
  const done = tagged === items.length
  return (
    <Panel
      title="Why did you lose these marks?"
      icon={<HelpCircle size={18} color="#6366f1" aria-hidden />}
      right={<span style={{ fontSize: 12, color: done ? '#047857' : '#64748b', fontWeight: 700 }}>{tagged} of {items.length} tagged</span>}
    >
      <p style={{ fontSize: 13, color: '#64748b', margin: '0 0 12px', lineHeight: 1.5 }}>
        {wrong} wrong{skipped ? ` and ${skipped} skipped` : ''}. Look at each question again and tap why. My Progress adds these up across tests to show your repeated mistakes.
      </p>
      <button type="button" className="btn-pri" onClick={onOpen} style={{ minHeight: 44 }}>
        {done ? 'See questions in Question Review' : tagged ? 'Continue tagging in Question Review' : 'Tag reasons question by question'}
      </button>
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
          <div key={l.kind + (l.reason || '') + idx} className="leak-row">
            <div className="leak-num">{idx + 1}</div>
            <div style={{ minWidth: 0 }}>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, flexWrap: 'wrap' }}>
                <span style={{ fontWeight: 700, color: '#0f172a', fontSize: 15, letterSpacing: '-.01em' }}>{l.title}</span>
                <span style={{ fontWeight: 700, color: '#dc2626', fontSize: 13, fontVariantNumeric: 'tabular-nums', background: '#fef2f2', padding: '1px 8px', borderRadius: 999 }}>−{l.marks_lost} marks</span>
                <span style={{ fontSize: 12, color: '#64748b' }}>about {l.per_test} per test</span>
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

const GROUP_COLORS = { knowledge: '#6366f1', pressure: '#f59e0b', careless: '#ef4444' }
const CHANGE = {
  better: { text: 'getting better', color: '#047857', bg: '#ecfdf5', Icon: TrendingDown },
  worse: { text: 'getting worse', color: '#b91c1c', bg: '#fef2f2', Icon: TrendingUp },
  same: { text: 'about the same', color: '#475569', bg: '#f1f5f9', Icon: Minus },
}

function ChangeBadge({ change }) {
  if (!change) return null
  const c = CHANGE[change.label] || CHANGE.same
  const { Icon } = c
  return (
    <span title={`Marks lost per test: ${change.earlier_per_test} in the ${change.earlier_tests} earlier tagged test(s), ${change.recent_per_test} in the last ${change.recent_tests}`}
      style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11.5, fontWeight: 700, color: c.color, background: c.bg, padding: '2px 8px', borderRadius: 999, whiteSpace: 'nowrap' }}>
      <Icon size={12} aria-hidden /> {change.earlier_per_test} → {change.recent_per_test} · {c.text}
    </span>
  )
}

export function ReasonSummary({ data, adminView = false }) {
  const [open, setOpen] = useState(null)
  if (!data) return null
  const { rows = [], tagged = 0, untagged = 0, groups = [], per_test = [], insights = [], tagged_tests = 0 } = data
  if (!tagged && !untagged) return null
  const max = Math.max(1, ...rows.map(r => r.marks_lost))
  const chart = per_test.filter(t => t.tagged).map(t => ({ name: shortTitle(t.quiz_title || fmtDate(t.date), 12), ...t.groups }))
  const you = adminView ? 'the student' : 'you'
  return (
    <Panel title="Why marks were lost" icon={<HelpCircle size={18} color="#6366f1" aria-hidden />}
      right={<span style={{ fontSize: 12, color: '#94a3b8' }}>{tagged} of {tagged + untagged} wrong or skipped questions tagged{tagged_tests ? ` · ${tagged_tests} test${tagged_tests !== 1 ? 's' : ''}` : ''}</span>}>
      {!tagged ? (
        <p style={{ fontSize: 13, color: '#64748b', margin: 0, lineHeight: 1.5 }}>
          {adminView
            ? 'This student has not tagged any wrong or skipped questions yet.'
            : <>No reasons tagged yet. Open a test result and, under <strong>Why did you lose these marks?</strong>, tap one reason for each wrong or skipped question. Your repeated mistakes will show here.</>}
        </p>
      ) : (
        <>
          {/* three kinds of problem */}
          <div className="reason-groups" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 10, marginBottom: 14 }}>
            {groups.map(g => (
              <div key={g.key} data-testid="reason-group" style={{ border: '1px solid #e5e7eb', borderTop: `3px solid ${GROUP_COLORS[g.key]}`, borderRadius: 12, padding: '10px 12px', background: '#fff' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6, alignItems: 'baseline' }}>
                  <span style={{ fontWeight: 800, fontSize: 13.5, color: '#0f172a' }}>{g.label}</span>
                  <span style={{ fontWeight: 800, fontSize: 13, color: GROUP_COLORS[g.key] }}>{g.share_pct}%</span>
                </div>
                <div style={{ fontSize: 12.5, color: '#475569', margin: '3px 0 6px', fontVariantNumeric: 'tabular-nums' }}>
                  {g.questions} Q · −{g.marks_lost} marks · {g.per_test} per test
                </div>
                <div style={{ height: 6, background: '#f1f5f9', borderRadius: 4, overflow: 'hidden', marginBottom: 6 }}>
                  <div style={{ width: `${g.share_pct}%`, height: '100%', background: GROUP_COLORS[g.key] }} />
                </div>
                <ChangeBadge change={g.questions ? g.change : null} />
                <div style={{ fontSize: 11.5, color: '#64748b', marginTop: 6, lineHeight: 1.4 }}>{g.reasons.map(k => LABEL[k]).join(' · ')}</div>
              </div>
            ))}
          </div>

          {insights.length > 0 && (
            <div style={{ display: 'grid', gap: 6, marginBottom: 14 }}>
              {adminView && <div style={{ fontSize: 11.5, color: '#94a3b8' }}>As the student sees it:</div>}
              {insights.map((ins, i) => (
                <div key={i} style={{ display: 'flex', gap: 8, alignItems: 'flex-start', fontSize: 13, lineHeight: 1.45, color: '#1f2937', padding: '8px 11px', borderRadius: 10,
                  background: ins.kind === 'better' ? '#ecfdf5' : ins.kind === 'worse' ? '#fef2f2' : '#f8fafc' }}>
                  <Lightbulb size={15} color={ins.kind === 'better' ? '#047857' : ins.kind === 'worse' ? '#b91c1c' : '#6366f1'} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden />
                  <span>{ins.text}</span>
                </div>
              ))}
            </div>
          )}

          {chart.length >= 2 && (
            <div style={{ marginBottom: 16 }}>
              <div style={{ fontSize: 12, fontWeight: 800, color: '#475569', marginBottom: 6 }}>Marks lost per test, by kind (tests with tags)</div>
              <div style={{ width: '100%', height: 190 }}>
                <ResponsiveContainer>
                  <BarChart data={chart} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748b' }} interval="preserveStartEnd" />
                    <YAxis tick={{ fontSize: 11, fill: '#64748b' }} allowDecimals={false} />
                    <Tooltip formatter={(v, n) => [`${v} marks`, n]} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    {groups.map(g => <Bar key={g.key} dataKey={g.key} name={g.label} stackId="a" fill={GROUP_COLORS[g.key]} isAnimationActive={false} />)}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div style={{ fontSize: 12, fontWeight: 800, color: '#475569', marginBottom: 8 }}>Each reason (tap for chapters and subjects)</div>
          <div style={{ display: 'grid', gap: 10 }}>
            {rows.map(r => (
              <div key={r.reason} style={{ fontSize: 13 }}>
                <button type="button" onClick={() => setOpen(open === r.reason ? null : r.reason)} aria-expanded={open === r.reason}
                  style={{ all: 'unset', cursor: 'pointer', display: 'block', width: '100%' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', marginBottom: 4 }}>
                    <span style={{ fontWeight: 800, color: '#1e293b', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                      <span aria-hidden style={{ width: 8, height: 8, borderRadius: 2, background: GROUP_COLORS[r.group] || '#94a3b8' }} />
                      {LABEL[r.reason] || r.label}
                    </span>
                    <span style={{ color: '#475569', fontVariantNumeric: 'tabular-nums' }}>
                      {r.skipped ? (r.wrong ? `${r.wrong} wrong + ${r.skipped} skipped` : `${r.skipped} skipped`) : `${r.questions} Q`} · −{r.marks_lost} marks
                      {r.tests ? <span style={{ color: '#94a3b8' }}> · in {r.tests} test{r.tests !== 1 ? 's' : ''}</span> : null}
                    </span>
                  </div>
                  <div style={{ height: 8, background: '#f1f5f9', borderRadius: 6, overflow: 'hidden' }}>
                    <div style={{ width: `${(100 * r.marks_lost) / max}%`, height: '100%', background: GROUP_COLORS[r.group] || '#6366f1', borderRadius: 6 }} />
                  </div>
                </button>
                {open === r.reason && (
                  <div style={{ marginTop: 6, padding: '8px 10px', background: '#f8fafc', borderRadius: 8, fontSize: 12.5, color: '#334155', lineHeight: 1.6 }}>
                    <div><strong>Subjects:</strong> {Object.entries(r.subject_marks || {}).sort((a, b) => b[1] - a[1]).map(([sj, m]) => `${sj} ${r.subjects?.[sj] || 0} Q (−${m})`).join(' · ')}</div>
                    {r.top_chapters?.length > 0 && <div><strong>Chapters:</strong> {r.top_chapters.map(c => `${c.chapter} ${c.questions}`).join(' · ')}</div>}
                    {r.change && <div style={{ marginTop: 4 }}><ChangeBadge change={r.change} /></div>}
                    {r.action && <div style={{ marginTop: 4 }}><strong>Next test:</strong> {r.action}</div>}
                  </div>
                )}
              </div>
            ))}
          </div>
          <p style={{ fontSize: 11.5, color: '#94a3b8', margin: '10px 0 0', lineHeight: 1.45 }}>
            "Per test" and the change use only tests where {you} tagged something; the change compares the last 3 tagged tests with the ones before.
            {untagged > 0 && !adminView ? ` ${untagged} wrong or skipped question${untagged !== 1 ? 's are' : ' is'} not tagged yet; tag them on each test's result page.` : ''}
          </p>
        </>
      )}
    </Panel>
  )
}

/** Chapters the student marked "Chapter not studied yet"; one leaves the list when a later test
 *  has a right answer from it (or another reason is tagged on it). */
export function NotStudiedPanel({ data, adminView = false }) {
  const open = data?.chapters || []
  const done = data?.studied_now || []
  if (!open.length && !done.length) return null
  const bySubject = {}
  open.forEach(c => { (bySubject[c.subject] = bySubject[c.subject] || []).push(c) })
  return (
    <Panel
      title="Chapters not studied yet"
      icon={<BookX size={18} color="#dc2626" aria-hidden />}
      right={<span style={{ fontSize: 12, color: '#94a3b8' }}>{open.length} chapter{open.length !== 1 ? 's' : ''} · updated after every test</span>}
    >
      {open.length === 0 ? (
        <p style={{ fontSize: 13, color: '#065f46', margin: 0 }}>
          {adminView ? 'No chapter is marked as not studied any more.' : 'Nice: every chapter you marked as not studied has been covered in a later test.'}
        </p>
      ) : (
        <div style={{ display: 'grid', gap: 12 }}>
          {Object.entries(bySubject).map(([subject, list]) => (
            <div key={subject}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 800, color: '#475569', textTransform: 'uppercase', letterSpacing: '.04em', marginBottom: 6 }}>
                <SubjectDot subject={subject} /> {subject} · {list.length}
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                {list.map(c => (
                  <span key={c.chapter} data-testid="not-studied-chip"
                    title={`Marked in ${c.quiz_title} (${fmtDate(c.date)})${c.times_marked > 1 ? `, ${c.times_marked} tests in a row` : ''}`}
                    style={{ display: 'inline-flex', flexDirection: 'column', gap: 2, padding: '7px 12px', borderRadius: 12, background: '#fef2f2', border: '1px solid #fecaca' }}>
                    <span style={{ fontSize: 13, fontWeight: 700, color: '#991b1b' }}>{c.chapter}</span>
                    <span style={{ fontSize: 11.5, color: '#7f1d1d' }}>
                      {c.questions} Q · −{c.marks_lost} marks · {shortTitle(c.quiz_title)}{c.times_marked > 1 ? ` · ${c.times_marked} tests` : ''}
                    </span>
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
      {done.length > 0 && (
        <div style={{ marginTop: 14 }}>
          <div style={{ fontSize: 12, fontWeight: 800, color: '#047857', marginBottom: 6 }}>Studied now</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {done.map(c => (
              <span key={c.subject + c.chapter} title={`Right answer in ${c.quiz_title} (${fmtDate(c.date)})`}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 5, padding: '5px 10px', borderRadius: 999, background: '#ecfdf5', border: '1px solid #a7f3d0', fontSize: 12.5, fontWeight: 700, color: '#065f46' }}>
                <CircleCheck size={13} aria-hidden /> {c.chapter}
              </span>
            ))}
          </div>
        </div>
      )}
      <p style={{ fontSize: 11.5, color: '#94a3b8', margin: '10px 0 0', lineHeight: 1.45 }}>
        {adminView
          ? 'From the reason "Chapter not studied yet" the student tags on wrong or skipped questions. A chapter moves to "Studied now" when a later test has a right answer from it.'
          : 'From the reason "Chapter not studied yet" you tag on wrong or skipped questions. A chapter moves to "Studied now" when you get a question from it right in a later test.'}
      </p>
    </Panel>
  )
}
