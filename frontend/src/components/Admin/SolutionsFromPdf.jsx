import { useRef, useState } from 'react'
import { FileText, Upload, CheckCircle2, AlertTriangle, Trash2 } from 'lucide-react'
import { readSolutionsPdf, saveSolutions, deleteSolutions, uploadSolutionPdf } from '../../services/quizService.js'

/**
 * Admin: add a worked solution under every question of an existing test, cut from a solution PDF
 * ("Q1." headers; the part under a "Solution" heading). Preview, untick wrong ones, save.
 */
export default function SolutionsFromPdf({ quiz: startQuiz, allQuizzes = [], onBack }) {
  const [quiz, setQuiz] = useState(startQuiz)
  const fileRef = useRef(null)
  const [file, setFile] = useState(null)
  const [data, setData] = useState(null)
  const [use, setUse] = useState({})            // question_id → true / false
  const [busy, setBusy] = useState(null)        // 'read' | 'save' | 'delete'
  const [err, setErr] = useState(null)
  const [done, setDone] = useState(null)
  const [keepPdf, setKeepPdf] = useState(!(quiz.has_solution_pdf || quiz.solution_pdf_name))
  const [existing, setExisting] = useState(quiz.solution_count || 0)

  const pick = async e => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    if (!f.name.toLowerCase().endsWith('.pdf')) { setErr('Please choose a PDF file.'); return }
    if (f.size > 40 * 1024 * 1024) { setErr('PDF must be under 40 MB. Please split it into parts.'); return }
    setFile(f)
    await read(quiz, f)
  }

  // the PDF fits another test better: open that test and read the same PDF again
  const switchTo = async s => {
    const q = allQuizzes.find(x => x.id === s.quiz_id) || { id: s.quiz_id, title: s.title, question_count: s.question_count }
    setQuiz(q); setExisting(q.solution_count || 0); setKeepPdf(!(q.has_solution_pdf || q.solution_pdf_name))
    window.scrollTo({ top: 0, behavior: 'smooth' })
    await read(q, file)
  }

  const read = async (q, f) => {
    setErr(null); setDone(null); setData(null); setBusy('read')
    try {
      const d = await readSolutionsPdf(q.id, f)
      setData(d)
      setUse(Object.fromEntries(d.items.map(it => [it.question_id, !d.wrong_test && Boolean(it.image) && it.answer_check !== 'differs'])))
    } catch (e2) {
      setErr(e2?.response?.data?.detail || 'Could not read this PDF. Check your internet and try again.')
    }
    setBusy(null)
  }

  const chosen = data ? data.items.filter(it => it.image && use[it.question_id]) : []

  const save = async () => {
    if (!chosen.length) return
    setBusy('save'); setErr(null)
    try {
      const r = await saveSolutions(quiz.id, chosen.map(it => ({ question_id: it.question_id, image: it.image })))
      let pdfNote = ''
      if (keepPdf && file) {
        try { await uploadSolutionPdf(quiz.id, file); pdfNote = ' The PDF is also kept as the downloadable solution PDF.' }
        catch (e3) { pdfNote = ` (The full PDF could not be kept: ${e3?.response?.data?.detail || 'upload failed'}.)` }
      }
      setExisting(r.with_solution)
      setDone(`Saved. ${r.with_solution} of ${r.total_questions} questions now show a solution to students after they submit.${pdfNote}`)
      setData(null); setFile(null)
    } catch (e2) {
      setErr(e2?.response?.data?.detail || 'Could not save. Check your internet and try again.')
    }
    setBusy(null)
  }

  const removeAll = async () => {
    if (!window.confirm(`Remove the solution under every question of "${quiz.title}"? The solution PDF (if any) stays.`)) return
    setBusy('delete'); setErr(null)
    try { await deleteSolutions(quiz.id); setExisting(0); setDone('All per-question solutions removed.') }
    catch { setErr('Could not remove. Try again.') }
    setBusy(null)
  }

  return (
    <div style={{ maxWidth: 'var(--page-max)', margin: '0 auto', padding: '2rem 1.25rem 3rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 6, flexWrap: 'wrap' }}>
        <button className="btn-ghost" onClick={onBack}>← Back</button>
        <h2 style={{ margin: 0, fontSize: 22, fontWeight: 900, color: '#111827', display: 'flex', alignItems: 'center', gap: 8 }}>
          <FileText size={21} color="#6366f1" aria-hidden /> Solutions from PDF
        </h2>
      </div>
      <p style={{ fontSize: 13.5, color: '#64748b', margin: '0 0 6px' }}>{quiz.title} · {quiz.question_count ?? '?'} questions · {existing} with a solution now</p>
      <p style={{ fontSize: 13, color: '#475569', margin: '0 0 16px', lineHeight: 1.6 }}>
        Choose the solution PDF of this test. Each solution must start with the question number (<b>Q1.</b>, <b>Q2.</b> …). If the PDF has a
        <b> Solution</b> heading under each question, only the part under it is used. Every solution is kept as a picture, so maths stays exact.
        Students see it under the question after they submit the test.
      </p>

      <input ref={fileRef} type="file" accept="application/pdf,.pdf" onChange={pick} style={{ display: 'none' }} />
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 16 }}>
        <button className="btn-pri" disabled={!!busy} onClick={() => fileRef.current?.click()}
          style={{ display: 'inline-flex', alignItems: 'center', gap: 8, minHeight: 44 }}>
          <Upload size={16} aria-hidden /> {busy === 'read' ? 'Reading the PDF…' : data ? 'Choose another PDF' : 'Choose solution PDF'}
        </button>
        {existing > 0 && !data && (
          <button className="btn-sec" disabled={!!busy} onClick={removeAll} style={{ color: '#b91c1c', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <Trash2 size={15} aria-hidden /> {busy === 'delete' ? 'Removing…' : 'Remove all solutions'}
          </button>
        )}
      </div>

      {err && <div role="alert" style={{ padding: '10px 14px', borderRadius: 12, background: '#fef2f2', color: '#991b1b', border: '1px solid #fecaca', fontSize: 13.5, marginBottom: 14 }}>{err}</div>}
      {done && (
        <div role="status" style={{ padding: '10px 14px', borderRadius: 12, background: '#ecfdf5', color: '#047857', border: '1px solid #a7f3d0', fontSize: 13.5, marginBottom: 14, fontWeight: 600 }}>
          <CheckCircle2 size={15} style={{ verticalAlign: -3, marginRight: 6 }} aria-hidden />{done}
        </div>
      )}

      {data && (
        <>
          {data.wrong_test && (
            <div role="alert" style={{ padding: '14px 16px', borderRadius: 12, background: '#fef2f2', border: '1.5px solid #fca5a5', color: '#991b1b', fontSize: 14, marginBottom: 14, lineHeight: 1.6 }}>
              <b><AlertTriangle size={16} style={{ verticalAlign: -3, marginRight: 6 }} aria-hidden />This PDF does not seem to be the solution of "{quiz.title}".</b><br />
              Only {data.answers_agree} of {data.answers_agree + data.answers_differ} answers in the PDF match this test's answer key (about 1 in 4 match by chance).
              {data.suggestions?.length > 0
                ? <> It fits {data.suggestions.length === 1 ? 'this test' : 'these tests'} instead:</>
                : <> No other test of yours matches it either: check that you chose the right PDF. Nothing is ticked.</>}
              {data.suggestions?.length > 0 && (
                <div style={{ display: 'grid', gap: 8, marginTop: 10 }}>
                  {data.suggestions.map(sg => (
                    <div key={sg.quiz_id} style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', background: '#fff', border: '1px solid #fecaca', borderRadius: 10, padding: '8px 12px' }}>
                      <span style={{ color: '#111827', fontWeight: 800 }}>{sg.title}</span>
                      <span style={{ color: '#047857', fontWeight: 700, fontSize: 13 }}>{sg.agree} of {sg.compared} answers match</span>
                      <button className="btn-pri" disabled={!!busy} onClick={() => switchTo(sg)} style={{ marginLeft: 'auto', fontSize: 13, padding: '7px 14px' }}>
                        Use this PDF on “{sg.title}”
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
          <div style={{ padding: '12px 14px', borderRadius: 12, background: '#f8fafc', border: '1px solid #e2e8f0', fontSize: 13.5, color: '#334155', marginBottom: 14, lineHeight: 1.7 }}>
            Found <b>{data.found}</b> solutions in the PDF · matched <b>{data.matched}</b> of <b>{data.total_questions}</b> questions ({data.numbering}).
            {(data.answers_agree > 0 || data.answers_differ > 0) && (
              <div style={{ color: data.answers_differ ? '#b45309' : '#047857', fontWeight: 600 }}>
                {data.answers_differ
                  ? <><AlertTriangle size={14} style={{ verticalAlign: -2 }} aria-hidden /> The answer in the PDF agrees with the test's key for {data.answers_agree} questions and differs for {data.answers_differ} (unticked below, check them).</>
                  : <><CheckCircle2 size={14} style={{ verticalAlign: -2 }} aria-hidden /> The answer in the PDF agrees with the test's answer key for all {data.answers_agree} matched questions.</>}
              </div>
            )}
            {data.missing.length > 0 && <div style={{ color: '#b45309' }}><AlertTriangle size={14} style={{ verticalAlign: -2 }} aria-hidden /> No solution for Q{data.missing.slice(0, 20).join(', Q')}{data.missing.length > 20 ? '…' : ''}</div>}
            {data.extra.length > 0 && <div style={{ color: '#b45309' }}><AlertTriangle size={14} style={{ verticalAlign: -2 }} aria-hidden /> In the PDF but not in this test: Q{data.extra.slice(0, 20).join(', Q')}</div>}
            <div style={{ color: '#64748b' }}>Check a few below: the question on the left, its solution on the right. Untick any that do not match.</div>
          </div>

          <div style={{ display: 'grid', gap: 10, marginBottom: 90 }}>
            {data.items.map(it => (
              <div key={it.question_id} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 12, padding: 12, borderRadius: 14,
                border: `1.5px solid ${it.image && use[it.question_id] ? '#c7d2fe' : '#e5e7eb'}`, background: '#fff', opacity: it.image && !use[it.question_id] ? 0.6 : 1 }}>
                <div style={{ minWidth: 0 }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', fontWeight: 800, fontSize: 14, color: '#111827', marginBottom: 6, cursor: it.image ? 'pointer' : 'default' }}>
                    <input type="checkbox" disabled={!it.image} checked={!!use[it.question_id]}
                      onChange={e => setUse(u => ({ ...u, [it.question_id]: e.target.checked }))} style={{ width: 18, height: 18 }} />
                    Q{it.number}
                    <span style={{ fontWeight: 600, fontSize: 12, color: '#64748b' }}>{it.section}</span>
                    {it.answer_check === 'differs' && <span style={{ fontWeight: 700, fontSize: 11, color: '#b91c1c', background: '#fef2f2', padding: '1px 7px', borderRadius: 999 }}>answer differs: PDF {it.pdf_answer} · test {it.test_answer}</span>}
                    {it.answer_check === 'match' && <span style={{ fontWeight: 700, fontSize: 11, color: '#047857', background: '#ecfdf5', padding: '1px 7px', borderRadius: 999 }}>answer {it.pdf_answer} ✓</span>}
                    {it.has_solution && <span style={{ fontWeight: 700, fontSize: 11, color: '#92400e', background: '#fffbeb', padding: '1px 7px', borderRadius: 999 }}>will replace</span>}
                  </label>
                  {it.question_text
                    ? <div style={{ fontSize: 13, color: '#475569', lineHeight: 1.5 }}>{it.question_text}</div>
                    : it.question_image
                      ? <img src={it.question_image} alt={`Question ${it.number}`} loading="lazy" style={{ maxWidth: '100%', maxHeight: 140, objectFit: 'contain', objectPosition: 'left top' }} />
                      : <div style={{ fontSize: 12.5, color: '#94a3b8' }}>(picture question)</div>}
                  {it.pdf_question && (
                    <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px dashed #e2e8f0' }}>
                      <div style={{ fontSize: 11.5, fontWeight: 800, color: it.answer_check === 'differs' ? '#b91c1c' : '#64748b', marginBottom: 4 }}>
                        Same question in the PDF? (PDF Q{it.pdf_number})
                      </div>
                      <img src={it.pdf_question} alt={`PDF question ${it.pdf_number}`} loading="lazy" style={{ maxWidth: '100%', maxHeight: 160, objectFit: 'contain', objectPosition: 'left top', border: '1px solid #eef2f7', borderRadius: 6 }} />
                    </div>
                  )}
                </div>
                <div style={{ minWidth: 0 }}>
                  {it.image ? (
                    <>
                      <div style={{ fontSize: 11.5, fontWeight: 800, color: '#4338ca', marginBottom: 4 }}>Solution · PDF Q{it.pdf_number}, page {it.pdf_page}</div>
                      <img src={it.image} alt={`Solution ${it.number}`} loading="lazy" style={{ maxWidth: '100%', border: '1px solid #eef2f7', borderRadius: 8 }} />
                    </>
                  ) : <div style={{ fontSize: 13, color: '#b45309', paddingTop: 4 }}>No solution found in the PDF</div>}
                </div>
              </div>
            ))}
          </div>

          <div style={{ position: 'sticky', bottom: 0, background: 'rgba(255,255,255,.96)', borderTop: '1px solid #e5e7eb', padding: '12px 0', display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: '#334155', cursor: 'pointer' }}>
              <input type="checkbox" checked={keepPdf} onChange={e => setKeepPdf(e.target.checked)} style={{ width: 17, height: 17 }} />
              Also keep this PDF as the downloadable "Solution PDF"{(quiz.has_solution_pdf || quiz.solution_pdf_name) ? ' (replaces the current one)' : ''}
            </label>
            <button className="btn-pri" disabled={!!busy || !chosen.length} onClick={save} style={{ marginLeft: 'auto', minHeight: 44, fontWeight: 800 }}>
              {busy === 'save' ? 'Saving…' : `Save ${chosen.length} solution${chosen.length === 1 ? '' : 's'}`}
            </button>
          </div>
        </>
      )}
    </div>
  )
}
