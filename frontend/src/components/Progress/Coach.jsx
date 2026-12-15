/**
 * Study coach blocks shared by My Progress and the result page:
 * syllabus banner / split, "Before your next test", repeat check, mistake loop, attempt strategy.
 * All numbers come from the server (services/study_coach.py, syllabus_service.py).
 */
import { useState } from 'react'
import { BookOpenCheck, Repeat, Target, ListChecks, ArrowRight, CheckCircle2, XCircle, MinusCircle } from 'lucide-react'
import { Panel, SubjectDot, PctBar } from './ui.jsx'
import { setMySyllabus } from '../../services/syllabusService.js'

const n1 = v => (v == null ? '—' : Number.isInteger(v) ? String(v) : String(Math.round(v * 10) / 10))
const pl = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`

/** "Set up My Syllabus" prompt, or the on-syllabus summary once it is set. */
export function SyllabusBanner({ syllabus, onSyllabus, adminView = false }) {
  if (!syllabus) return null
  if (!syllabus.is_set) {
    if (adminView) return <p style={{ fontSize: 12.5, color: '#64748b', margin: '0 0 14px' }}>This student has not set up a syllabus map yet, so every chapter counts as studied.</p>
    return (
      <div className="syl-suggest" style={{ marginBottom: 16 }}>
        <BookOpenCheck size={20} aria-hidden color="#7c3aed" style={{ flexShrink: 0, marginTop: 2 }} />
        <div style={{ flex: 1, minWidth: 200 }}>
          <b style={{ color: '#4c1d95' }}>Haven't finished the syllabus yet? Set up My Syllabus (2 minutes)</b>
          <div style={{ fontSize: 12.5, color: '#6d28d9', marginTop: 3, lineHeight: 1.5 }}>Mark chapters Done / Half done / Not started. Chapters you haven't started then stop showing up as weak chapters or mistakes, and you get a separate score on what you have studied.</div>
        </div>
        {onSyllabus && <button type="button" className="btn-pri" style={{ fontSize: 13, padding: '8px 14px' }} onClick={onSyllabus}>Set up</button>}
      </div>
    )
  }
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', padding: '10px 14px', background: '#ecfdf5', border: '1px solid #a7f3d0', borderRadius: 14, marginBottom: 16, fontSize: 13, color: '#065f46' }}>
      <BookOpenCheck size={17} aria-hidden style={{ flexShrink: 0 }} />
      <span style={{ flex: 1, minWidth: 200, lineHeight: 1.5 }}>
        <b>On {adminView ? 'their' : 'your'} syllabus: {n1(syllabus.average_score_pct)}%</b> average score on the chapters studied.
        {syllabus.outside_marks_per_test > 0 && <> About {n1(syllabus.outside_marks_per_test)} marks per test came from chapters not started yet; they are left out of weak chapters and mistakes.</>}
      </span>
      {onSyllabus && <button type="button" className="btn-sec" style={{ fontSize: 12.5, padding: '6px 12px' }} onClick={onSyllabus}>Update syllabus</button>}
    </div>
  )
}

const STEP_COLOR = { repeat: '#dc2626', leak: '#ea580c', rule: '#4f46e5' }

/** "Before your next test": at most 3 things. */
export function NextStepsCard({ data, onNotebook, onPractice, adminView = false }) {
  const items = data?.items || []
  if (!items.length) return null
  const act = it => (it.action === 'notebook' ? onNotebook : it.action === 'practice' ? onPractice : null)
  return (
    <section className="coach-card" aria-label="Before your next test">
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
        <Target size={18} aria-hidden color="#4338ca" />
        <h3 style={{ margin: 0, fontSize: 16.5, fontWeight: 900, color: '#1e1b4b' }}>{adminView ? 'Before their next test' : 'Before your next test'}</h3>
        <span style={{ fontSize: 12, color: '#6366f1', fontWeight: 700 }}>· {pl(items.length, 'thing')} to do</span>
      </div>
      <div style={{ display: 'grid', gap: 8 }}>
        {items.map((it, i) => {
          const fn = !adminView && act(it)
          return (
            <div key={i} className="coach-item">
              <div className="coach-num" style={{ background: STEP_COLOR[it.kind] || '#4f46e5' }}>{i + 1}</div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 900, color: '#111827', fontSize: 14.5, display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                  {it.subject && <SubjectDot subject={it.subject} size={9} />}{it.title}
                </div>
                <div style={{ fontSize: 13, color: '#475569', marginTop: 3, lineHeight: 1.5 }}>{it.detail}</div>
                {it.questions?.length > 0 && (
                  <div style={{ fontSize: 12, color: '#64748b', marginTop: 4 }}>
                    {it.questions.slice(0, 6).map(q => `Q${q.number} (${q.quiz_title})`).join(' · ')}{it.questions.length > 6 ? ` · +${it.questions.length - 6} more` : ''}
                  </div>
                )}
                {fn && it.action_label && (
                  <button type="button" className="btn-sec" style={{ fontSize: 12.5, padding: '5px 12px', marginTop: 8 }} onClick={fn}>
                    {it.action_label} <ArrowRight size={13} aria-hidden />
                  </button>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </section>
  )
}

/** Result page: overall vs on-syllabus score of one test. */
export function SyllabusSplit({ syllabus, score, total }) {
  if (!syllabus) return null
  const on = syllabus.on_syllabus, out = syllabus.outside
  if (!out?.questions) return null
  return (
    <Panel title="Overall vs on your syllabus" icon={<BookOpenCheck size={16} aria-hidden />}>
      <div className="coach-split">
        <SplitBox label="Overall" value={`${n1(score)}/${n1(total)}`} sub="the whole paper" />
        <SplitBox label="On your syllabus" value={`${n1(on.score)}/${n1(on.max)}`} sub={`${n1(on.score_pct)}% · accuracy ${n1(on.accuracy)}%`} strong />
        <SplitBox label="Paper you have studied" value={`${n1(syllabus.coverage_pct)}%`} sub="of the marks in this paper" />
        <SplitBox label="Not started yet" value={`${n1(out.max)} marks`} sub={`${pl(out.questions, 'question')}${out.attempted ? `, ${out.attempted} tried (net ${n1(out.net)})` : ''}`} muted />
      </div>
      <p style={{ fontSize: 12.5, color: '#64748b', margin: '10px 0 0', lineHeight: 1.5 }}>
        Questions from chapters you have not started ({out.chapters.slice(0, 4).map(c => c.chapter).join(', ')}{out.chapters.length > 4 ? '…' : ''}) are not counted as mistakes. They are syllabus still to cover, not a weakness.
        {out.attempted > 0 && out.net < 0 && ' Guessing on them cost you marks: leave them blank until you study the chapter.'}
      </p>
    </Panel>
  )
}

function SplitBox({ label, value, sub, strong, muted }) {
  return (
    <div style={{ padding: '11px 13px', borderRadius: 13, border: `1.5px solid ${strong ? '#a5b4fc' : '#eef2f7'}`, background: strong ? '#eef2ff' : muted ? '#f8fafc' : '#fff' }}>
      <div style={{ fontSize: 11.5, fontWeight: 800, color: '#64748b' }}>{label}</div>
      <div style={{ fontSize: 20, fontWeight: 900, color: muted ? '#64748b' : '#111827', marginTop: 2 }}>{value}</div>
      <div style={{ fontSize: 11.5, color: '#94a3b8', marginTop: 1 }}>{sub}</div>
    </div>
  )
}

/** Result page: chapters left completely with no syllabus status → one tap each. */
export function AskChapters({ chapters, onChanged }) {
  const [done, setDone] = useState({})
  const [busy, setBusy] = useState(null)
  const [err, setErr] = useState(null)
  const left = (chapters || []).filter(c => !done[c.subject + c.chapter])
  if (!left.length) return null
  const mark = async (c, status) => {
    setBusy(c.subject + c.chapter); setErr(null)
    try {
      await setMySyllabus([{ subject: c.subject, chapter: c.chapter, status }], 'after_test')
      setDone(d => ({ ...d, [c.subject + c.chapter]: status }))
      onChanged?.()
    } catch (e) { setErr(e?.response?.data?.detail || 'Could not save. Try again.') } finally { setBusy(null) }
  }
  return (
    <div className="syl-suggest" style={{ display: 'block', marginBottom: 18 }}>
      <b style={{ color: '#4c1d95', display: 'flex', alignItems: 'center', gap: 6 }}><BookOpenCheck size={17} aria-hidden />You left these chapters completely. Haven't studied them yet?</b>
      <div style={{ fontSize: 12.5, color: '#6d28d9', margin: '3px 0 10px' }}>Chapters you have not started are kept out of your mistakes and weak chapters.</div>
      <div style={{ display: 'grid', gap: 7 }}>
        {left.map(c => (
          <div key={c.subject + c.chapter} className="syl-row" style={{ background: '#fff' }}>
            <div style={{ minWidth: 0, display: 'flex', alignItems: 'center', gap: 7, fontWeight: 800, color: '#1e293b', fontSize: 14 }}>
              <SubjectDot subject={c.subject} size={9} />{c.chapter}<span style={{ fontWeight: 500, color: '#94a3b8', fontSize: 12 }}>· {pl(c.questions, 'question')}</span>
            </div>
            <div className="syl-seg">
              <button type="button" disabled={busy !== null} onClick={() => mark(c, 'not_started')} style={{ borderColor: '#cbd5e1', background: '#f8fafc', color: '#334155', borderStyle: 'solid' }}>Not started yet</button>
              <button type="button" disabled={busy !== null} onClick={() => mark(c, 'done')} style={{ borderColor: '#6ee7b7', background: '#fff', color: '#047857', borderStyle: 'solid' }}>I've studied it</button>
            </div>
          </div>
        ))}
      </div>
      {err && <div role="alert" style={{ fontSize: 12, color: '#b91c1c', marginTop: 6 }}>{err}</div>}
    </div>
  )
}

const RC = {
  repeated: { label: 'Repeated', color: '#b91c1c', bg: '#fee2e2', Icon: XCircle },
  fixed: { label: 'Fixed', color: '#047857', bg: '#d1fae5', Icon: CheckCircle2 },
  skipped: { label: 'Left this time', color: '#92400e', bg: '#fef3c7', Icon: MinusCircle },
  not_in_paper: { label: 'Not in this paper', color: '#64748b', bg: '#f1f5f9', Icon: MinusCircle },
}

/** Result page: last test's mistake chapters → repeated / fixed in this test. */
export function RepeatCheckCard({ rc }) {
  if (!rc || !rc.rows?.length) return null
  return (
    <Panel title="Repeat check" icon={<Repeat size={16} aria-hidden />} right={<span style={{ fontSize: 12, color: '#94a3b8' }}>Mistakes from {rc.previous_title}</span>}>
      <p style={{ fontSize: 13.5, color: '#1f2937', margin: '0 0 10px' }}>
        {rc.repeated === 0 && rc.fixed > 0 ? <b style={{ color: '#047857' }}>No mistake from last test came back. </b> : null}
        Of last test's mistake chapters that came again: <b style={{ color: '#047857' }}>{rc.fixed} fixed</b>, <b style={{ color: '#b91c1c' }}>{rc.repeated} repeated</b>.
      </p>
      <div style={{ display: 'grid', gap: 6 }}>
        {rc.rows.map(r => {
          const m = RC[r.status]
          return (
            <div key={r.subject + r.chapter} style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', padding: '7px 10px', borderRadius: 10, background: '#f8fafc' }}>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 800, color: '#1e293b', fontSize: 13.5, flex: 1, minWidth: 160 }}><SubjectDot subject={r.subject} />{r.chapter}</span>
              <span style={{ fontSize: 12, color: '#64748b' }}>last time {r.before_wrong} wrong{r.status !== 'not_in_paper' ? ` · now ${r.now_correct} right, ${r.now_wrong} wrong` : ''}</span>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11.5, fontWeight: 800, padding: '3px 9px', borderRadius: 20, background: m.bg, color: m.color }}><m.Icon size={12} aria-hidden />{m.label}</span>
            </div>
          )
        })}
      </div>
    </Panel>
  )
}

/** My Progress: are mistakes closing or coming back? */
export function MistakeLoopPanel({ loop, adminView = false }) {
  if (!loop || !loop.total) return null
  const series = loop.series || []
  const tr = loop.trend
  return (
    <Panel title="Are mistakes repeating?" icon={<Repeat size={16} aria-hidden />}
      right={loop.repeat_rate != null && <span style={{ fontSize: 12, color: '#64748b', fontWeight: 700 }}>Last test: {n1(loop.repeat_rate)}% came back</span>}>
      <div className="coach-split" style={{ marginBottom: 12 }}>
        <SplitBox label="Mistakes (studied chapters)" value={loop.total} sub="every wrong answer counted" />
        <SplitBox label="Still open" value={loop.open} sub="not closed yet" strong />
        <SplitBox label="Closed" value={loop.closed} sub="re-solved and not repeated" />
        <SplitBox label="Re-solved in notebook" value={loop.solved_in_notebook} sub="right on a second try" />
      </div>
      {series.length > 0 && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ fontSize: 12, fontWeight: 800, color: '#64748b', marginBottom: 6 }}>LAST TEST'S MISTAKE CHAPTERS THAT CAME BACK WRONG, PER TEST</div>
          <div style={{ display: 'grid', gap: 5 }}>
            {series.slice(-8).map(x => (
              <div key={x.attempt_id} style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) 150px', gap: 10, alignItems: 'center', fontSize: 12.5 }}>
                <span style={{ color: '#334155', fontWeight: 700, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{x.quiz_title}<span style={{ color: '#94a3b8', fontWeight: 500 }}> · {x.repeated} of {x.checked}</span></span>
                {x.repeat_rate == null ? <span style={{ color: '#94a3b8' }}>nothing to check</span>
                  : <PctBar value={x.repeat_rate} color={x.repeat_rate >= 50 ? '#ef4444' : x.repeat_rate >= 25 ? '#f59e0b' : '#22c55e'} label={`${n1(x.repeat_rate)}%`} />}
              </div>
            ))}
          </div>
          {tr && <p style={{ fontSize: 12.5, margin: '8px 0 0', color: tr.change === 'better' ? '#047857' : tr.change === 'worse' ? '#b91c1c' : '#475569', fontWeight: 700 }}>
            Last 3 tests: {n1(tr.recent)}% came back, before that {n1(tr.earlier)}%. {tr.change === 'better' ? 'Fewer repeats: the revision is working.' : tr.change === 'worse' ? 'More repeats than before: re-solve the open mistakes below.' : 'About the same as before.'}
          </p>}
        </div>
      )}
      {loop.chapters?.length > 0 && (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, minWidth: 460 }}>
            <thead><tr style={{ color: '#64748b', fontSize: 11, borderBottom: '1.5px solid #f1f5f9' }}>
              <th style={{ textAlign: 'left', padding: 7 }}>CHAPTER</th><th>TESTS WRONG</th><th>CAME BACK</th><th>OPEN</th>
            </tr></thead>
            <tbody>
              {loop.chapters.slice(0, 8).map(c => (
                <tr key={c.subject + c.chapter} style={{ borderBottom: '1px solid #f8fafc', textAlign: 'center' }}>
                  <td style={{ textAlign: 'left', padding: '8px 7px', fontWeight: 700, color: '#1e293b' }}><span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}><SubjectDot subject={c.subject} />{c.chapter}</span></td>
                  <td>{c.tests_wrong}</td>
                  <td style={{ color: c.repeats ? '#b91c1c' : '#475569', fontWeight: 800 }}>{c.repeats ? `${c.repeats}×` : '—'}</td>
                  <td style={{ fontWeight: 800 }}>{c.open}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p style={{ fontSize: 12, color: '#94a3b8', margin: '10px 0 0', lineHeight: 1.5 }}>{loop.rule}{!adminView && ' Chapters not started yet are not counted.'}</p>
    </Panel>
  )
}

const VERDICT = {
  attempt: { label: 'Attempt', color: '#047857', bg: '#d1fae5' },
  careful: { label: 'Rule out 2 first', color: '#92400e', bg: '#fef3c7' },
  skip: { label: 'Only when sure', color: '#b91c1c', bg: '#fee2e2' },
  always: { label: 'Never leave blank', color: '#1d4ed8', bg: '#dbeafe' },
  too_few: { label: 'Too few yet', color: '#64748b', bg: '#f1f5f9' },
}

/** My Progress: is attempting worth it, where time goes, which subject first. */
export function AttemptStrategyPanel({ st, adminView = false }) {
  if (!st || !st.tests) return null
  const you = adminView ? 'this student' : 'you'
  return (
    <Panel title="Attempt strategy" icon={<ListChecks size={16} aria-hidden />} right={<span style={{ fontSize: 12, color: '#94a3b8' }}>Latest {pl(st.tests, 'test')} · chapters studied only</span>}>
      {st.rules?.length > 0 && (
        <div style={{ display: 'grid', gap: 7, marginBottom: 14 }}>
          {st.rules.map(r => (
            <div key={r.kind} style={{ padding: '9px 12px', borderRadius: 12, background: '#f8fafc', border: '1px solid #eef2f7' }}>
              <div style={{ fontWeight: 900, fontSize: 13.5, color: '#1e293b' }}>{r.title}</div>
              <div style={{ fontSize: 12.5, color: '#475569', marginTop: 2, lineHeight: 1.5 }}>{r.detail}</div>
            </div>
          ))}
        </div>
      )}
      {st.types?.length > 0 && (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, minWidth: 520 }}>
            <thead><tr style={{ color: '#64748b', fontSize: 11, borderBottom: '1.5px solid #f1f5f9' }}>
              <th style={{ textAlign: 'left', padding: 7 }}>SUBJECT · TYPE</th><th>ATTEMPTS</th><th>RIGHT</th><th title="Marks gained per question attempted, after negative marks">MARKS / ATTEMPT</th><th>VERDICT</th>
            </tr></thead>
            <tbody>
              {st.types.map(t => {
                const v = VERDICT[t.verdict]
                return (
                  <tr key={t.subject + t.question_type} style={{ borderBottom: '1px solid #f8fafc', textAlign: 'center' }} title={t.text}>
                    <td style={{ textAlign: 'left', padding: '8px 7px', fontWeight: 700, color: '#1e293b' }}><span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}><SubjectDot subject={t.subject} />{t.subject} · {t.label}</span></td>
                    <td>{t.attempted}</td>
                    <td>{n1(t.accuracy)}%{t.minus > 0 && <span style={{ color: '#94a3b8', fontSize: 11 }}> (need {n1(t.break_even_accuracy)}%)</span>}</td>
                    <td style={{ fontWeight: 800, color: t.marks_per_attempt < 0 ? '#b91c1c' : '#047857' }}>{t.marks_per_attempt > 0 ? '+' : ''}{n1(t.marks_per_attempt)}</td>
                    <td><span style={{ fontSize: 11.5, fontWeight: 800, padding: '3px 9px', borderRadius: 20, background: v.bg, color: v.color, whiteSpace: 'nowrap' }}>{v.label}</span></td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <div className="coach-split" style={{ marginTop: 12 }}>
        {st.free_blanks && <SplitBox label="Blank, no negative marks" value={`${n1(st.free_blanks.per_test)} / test`} sub={`${st.free_blanks.types.join(', ')}: a guess costs nothing`} />}
        {st.time_sinks && <SplitBox label="Time on questions finally skipped / long and wrong" value={`${n1(st.time_sinks.minutes_per_test)} min / test`} sub={st.time_sinks.chapters?.[0] ? `most in ${st.time_sinks.chapters[0].chapter}` : ''} />}
        {st.safe_marks && <SplitBox label="Safe marks left (finished chapters)" value={`${n1(st.safe_marks.marks_per_test)} / test`} sub={`questions most of the batch solved`} />}
        {st.paper_order && <SplitBox label="Fastest marks" value={st.paper_order.subjects[0].subject} sub={st.paper_order.subjects.map(s => `${s.subject} ${n1(s.marks_per_10_min)}`).join(' · ') + ' per 10 min'} />}
      </div>
      <p style={{ fontSize: 12, color: '#94a3b8', margin: '10px 0 0', lineHeight: 1.5 }}>Marks / attempt = what {you} gained on average for each question attempted, after negative marks. Break-even is the accuracy where attempting stops losing marks (20% at +4/−1).</p>
    </Panel>
  )
}

/** My Progress (detail): chapters not started yet that appeared in the tests. */
export function OutsideSyllabusPanel({ syllabus }) {
  const rows = syllabus?.outside_chapters || []
  if (!syllabus?.is_set || !rows.length) return null
  return (
    <Panel title="Not started yet (left out of mistakes)" icon={<BookOpenCheck size={16} aria-hidden />}>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7 }}>
        {rows.map(c => (
          <span key={c.subject + c.chapter} title={`${c.questions} questions in ${c.tests} tests${c.attempted ? `, ${c.attempted} tried (net ${n1(c.net)})` : ''}`}
            style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '6px 11px', borderRadius: 20, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 12.5, fontWeight: 700, color: '#334155' }}>
            <SubjectDot subject={c.subject} />{c.chapter} · {n1(c.max)} marks
          </span>
        ))}
      </div>
      {syllabus.outside_net < 0 && <p style={{ fontSize: 12.5, color: '#b91c1c', margin: '10px 0 0' }}>Guessing on these chapters has cost {n1(-syllabus.outside_net)} marks so far. Leave them blank until you study them.</p>}
    </Panel>
  )
}
