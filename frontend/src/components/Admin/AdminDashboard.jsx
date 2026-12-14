import { useBackNav } from '../../services/backNav.js'
import { useState, useRef, useEffect } from 'react'
import { useQuizzes } from '../../hooks/useQuizzes.js'
import {
  createQuiz, publishQuiz, toApiFormat, uploadSolutionPdf,
  deleteSolutionPdf, viewSolutionPdf, confirmBulkImport, updateQuizAvailability, updateQuiz, linkPapers
} from '../../services/quizService.js'
import SectionConfig from './SectionConfig.jsx'
import QuestionEditor from './QuestionEditor.jsx'
import AnalyticsDashboard from './Analytics/AnalyticsDashboard.jsx'
import PdfUploadModal from './BulkImport/PdfUploadModal.jsx'
import QuestionReviewScreen from './BulkImport/QuestionReviewScreen.jsx'
import AdminNoticeManager from './AdminNoticeManager.jsx'
import BatchInsights from './BatchInsights.jsx'
import Subscribers from './Subscribers.jsx'
import AdminFeedback from '../Feedback/AdminFeedback.jsx'
import SolutionsFromPdf from './SolutionsFromPdf.jsx'
import { getAllFeedback } from '../../services/feedbackService.js'
import ChapterTagger from './ChapterTagger.jsx'
import DeleteQuizModal from './DeleteQuizModal.jsx'
import { Users, CreditCard, Megaphone, FileUp, CalendarDays, MessageSquare } from 'lucide-react'
import AdminUsers from './AdminUsers.jsx'
import TestPlannerAdmin from './TestPlannerAdmin.jsx'
import { CATEGORIES, AUDIENCES } from '../../services/categories.js'
import { formatMinutes } from '../../services/utils.js'

function formatIST(dateStr) {
  if (!dateStr) return 'Open / No deadline'
  try {
    const d = new Date(dateStr)
    return d.toLocaleString('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: 'numeric',
      month: 'short',
      year: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      hour12: true
    }) + ' IST'
  } catch {
    return dateStr
  }
}

function toLocalInput(dateStr) {
  if (!dateStr) return ''
  try {
    const d = new Date(dateStr)
    const pad = n => String(n).padStart(2, '0')
    const year = d.getFullYear()
    const month = pad(d.getMonth() + 1)
    const day = pad(d.getDate())
    const hours = pad(d.getHours())
    const minutes = pad(d.getMinutes())
    return `${year}-${month}-${day}T${hours}:${minutes}`
  } catch {
    return ''
  }
}

function parseToISTIso(val) {
  if (!val) return null
  try {
    return new Date(`${val}:00+05:30`).toISOString()
  } catch {
    return null
  }
}

export default function AdminDashboard({ onLogout }) {
  const { quizzes, loading, error, reload, remove, togglePublish } = useQuizzes()
  const [screen, setScreen] = useState('dash')
  // phone / tablet back gesture: previous screen instead of closing the app
  useBackNav(screen, setScreen, {
    home: 'dash', scope: 'admin',
    confirm: { editor: 'Leave the question editor? Changes you have not saved may be lost.',
               bulk_review: 'Leave the import review? The questions are not saved yet.' },
  })
  const [draftQ, setDraftQ] = useState(null)
  const [draftMeta, setDraftMeta] = useState(null)
  const [saving, setSaving] = useState(false)
  const [saveErr, setSaveErr] = useState(null)
  const [analyticsQuiz, setAnalyticsQuiz] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)
  // the "Users" button lives in the top bar (App.jsx) and opens a screen here
  useEffect(() => {
    const open = e => setScreen(e.detail || 'dash')
    window.addEventListener('admin:open', open)
    return () => window.removeEventListener('admin:open', open)
  }, [])
  const [taggingQuizId, setTaggingQuizId] = useState(null)
  const [solutionsQuiz, setSolutionsQuiz] = useState(null)
  // unread student requests / feedback, shown on the dashboard button
  const [newFeedback, setNewFeedback] = useState(0)
  useEffect(() => {
    if (screen !== 'dash') return
    getAllFeedback({ status: 'new' }).then(d => setNewFeedback(d?.counts?.new || 0)).catch(() => {})
  }, [screen])
  const [uploadingPdfQuizId, setUploadingPdfQuizId] = useState(null)
  const [showBulkModal, setShowBulkModal] = useState(false)
  const [bulkTargetQuizId, setBulkTargetQuizId] = useState(null)
  const [bulkAnalysisData, setBulkAnalysisData] = useState(null)
  const [bulkImporting, setBulkImporting] = useState(false)

  // Edit Availability Modal state (Feature 2 B)
  const [editingAvailQuiz, setEditingAvailQuiz] = useState(null)
  const [availStartInput, setAvailStartInput] = useState('')
  const [availEndInput, setAvailEndInput] = useState('')
  const [savingAvail, setSavingAvail] = useState(false)
  const [availErr, setAvailErr] = useState(null)

  const pdfInputRef = useRef(null)
  const targetPdfQuizId = useRef(null)

  const handleConfigDone = (questions, title, totalDurationMin, instructions, solutionPdf, solutionPdfName, availabilityStart, availabilityEnd) => {
    setDraftQ(questions)
    setDraftMeta({ title, totalDurationMin, instructions, solutionPdf, solutionPdfName, availabilityStart, availabilityEnd })
    setScreen('editor')
  }

  const handleSave = async (questions, solutionPdf, solutionPdfName) => {
    setSaving(true)
    setSaveErr(null)
    try {
      const payload = toApiFormat(
        {
          title: draftMeta.title,
          questions,
          instructions: draftMeta.instructions,
          solution_pdf: solutionPdf !== undefined ? solutionPdf : draftMeta.solutionPdf,
          solution_pdf_name: solutionPdfName !== undefined ? solutionPdfName : draftMeta.solutionPdfName,
          availability_start: draftMeta.availabilityStart,
          availability_end: draftMeta.availabilityEnd,
          total_duration_minutes: draftMeta.totalDurationMin,
        },
        draftMeta.totalDurationMin
      )
      const quiz = await createQuiz(payload)
      await publishQuiz(quiz.id)
      await reload()
      setScreen('dash')
      setDraftQ(null)
      setDraftMeta(null)
    } catch (e) {
      setSaveErr(e?.response?.data?.detail || 'Failed to save quiz.')
    } finally {
      setSaving(false)
    }
  }

  // Solution PDF Management (Feature 4 B)
  const triggerUploadPdf = (quizId) => {
    targetPdfQuizId.current = quizId
    if (pdfInputRef.current) {
      pdfInputRef.current.value = ''
      pdfInputRef.current.click()
    }
  }

  const onPdfFileSelected = async (e) => {
    const file = e.target.files?.[0]
    const quizId = targetPdfQuizId.current
    if (!file || !quizId) return
    if (file.type !== 'application/pdf' && !file.name.endsWith('.pdf')) {
      alert('Please select a valid PDF file.')
      return
    }
    if (file.size > 40 * 1024 * 1024) {
      alert('PDF must be under 40 MB (files over 15 MB are compressed automatically; if it is still too big, split it into parts).')
      return
    }

    try {
      setUploadingPdfQuizId(quizId)
      await uploadSolutionPdf(quizId, file)
      await reload()
    } catch (err) {
      alert(err?.response?.data?.detail || 'Failed to upload PDF')
    } finally {
      setUploadingPdfQuizId(null)
    }
  }

  const handleDeletePdf = async (quizId) => {
    if (!window.confirm('Are you sure you want to remove the solution PDF for this quiz?')) return
    try {
      setUploadingPdfQuizId(quizId)
      await deleteSolutionPdf(quizId)
      await reload()
    } catch (err) {
      alert(err?.response?.data?.detail || 'Failed to delete PDF')
    } finally {
      setUploadingPdfQuizId(null)
    }
  }

  // Edit Availability Window (Feature 2 B)
  const handleOpenEditAvail = (quiz) => {
    setEditingAvailQuiz(quiz)
    setAvailStartInput(toLocalInput(quiz.availability_start))
    setAvailEndInput(toLocalInput(quiz.availability_end))
    setAvailErr(null)
  }

  const handleSaveAvailability = async () => {
    if (!editingAvailQuiz) return
    setSavingAvail(true)
    setAvailErr(null)

    const startIso = parseToISTIso(availStartInput)
    const endIso = parseToISTIso(availEndInput)

    if (startIso && endIso && new Date(startIso) >= new Date(endIso)) {
      setAvailErr('End time must be after start time.')
      setSavingAvail(false)
      return
    }

    try {
      await updateQuizAvailability(editingAvailQuiz.id, startIso, endIso)
      await reload()
      setEditingAvailQuiz(null)
    } catch (err) {
      setAvailErr(err?.response?.data?.detail || 'Failed to update availability window.')
    } finally {
      setSavingAvail(false)
    }
  }

  const handleAnalytics = (quiz) => {
    setAnalyticsQuiz(quiz)
    setScreen('analytics')
  }

  const handleBulkAnalysisComplete = (data) => {
    setBulkAnalysisData(data)
    setShowBulkModal(false)
    setScreen('bulk_review')
  }

  const handleConfirmBulkImport = async (approvedQuestions, extraConfig = {}) => {
    setBulkImporting(true)
    try {
      let targetQuiz = null
      if (bulkTargetQuizId) {
        targetQuiz = await confirmBulkImport(bulkTargetQuizId, approvedQuestions)
      } else {
        const totDurationMin = extraConfig?.total_duration_minutes ?? extraConfig?.totalDurationMin ?? bulkAnalysisData?.totalDurationMinutes ?? null
        const timePerQMin = extraConfig?.timePerQMin || (extraConfig?.timePerQ ? (extraConfig.timePerQ > 30 ? Math.round(extraConfig.timePerQ / 60) : extraConfig.timePerQ) : (bulkAnalysisData?.timePerQMin || 5))
        const payload = toApiFormat({
          title: extraConfig?.title || bulkAnalysisData?.title || bulkAnalysisData?.metadata?.title || 'Imported Quiz',
          questions: approvedQuestions,
          instructions: extraConfig?.instructions !== undefined
            ? extraConfig.instructions
            : (bulkAnalysisData?.customInstructions ||
               'Please read each question carefully before answering.\n\n' +
               '• Single Correct MCQ:\n' +
               '  Select exactly ONE option.\n\n' +
               '• Multi-Correct MCQ:\n' +
               '  Select ALL options that you believe are correct.\n' +
               '  Selecting even ONE incorrect option will result in -1 mark for the question.\n' +
               '  If you select only correct options but not all of them, you get +1 for each correct option selected.\n' +
               '  Leaving the question unanswered gives 0 marks.\n\n' +
               '• Numerical Answer:\n' +
               '  Enter only the numerical value.\n' +
               '  You may enter an integer or a decimal value with up to 2 decimal places.\n' +
               '  Values with more than 2 decimal places are not allowed.\n' +
               '  You may enter fewer than 2 decimal places.\n' +
               '  Do not enter units or other text.\n\n' +
               '• Match the Column:\n' +
               '  Match the items according to the instructions given in the question.\n\n' +
               '• Check your answers carefully before submitting the test.'),
          solution_pdf: extraConfig?.solution_pdf || bulkAnalysisData?.solutionPdf || null,
          solution_pdf_name: extraConfig?.solution_pdf_name || bulkAnalysisData?.solutionPdfName || null,
          availability_start: extraConfig?.availability_start !== undefined
            ? extraConfig.availability_start
            : (bulkAnalysisData?.availabilityStart || null),
          availability_end: extraConfig?.availability_end !== undefined
            ? extraConfig.availability_end
            : (bulkAnalysisData?.availabilityEnd || null),
          total_duration_minutes: totDurationMin,
        }, totDurationMin, timePerQMin)
        payload.category = extraConfig?.category || bulkAnalysisData?.category || 'jee_main'
        payload.audience = extraConfig?.audience || bulkAnalysisData?.audience || 'all'
        const newQuiz = await createQuiz(payload)
        await publishQuiz(newQuiz.id)
        targetQuiz = newQuiz
      }

      await reload()
      setScreen('dash')
      setBulkAnalysisData(null)
      setBulkTargetQuizId(null)
      alert(`Successfully saved ${approvedQuestions.length} questions to ${targetQuiz?.title || 'quiz'}!`)
    } catch (err) {
      alert(err?.response?.data?.detail || 'Failed to save imported questions.')
    } finally {
      setBulkImporting(false)
    }
  }

  // ── Screens ──────────────────────────────────────────────────────────────────
  if (screen === 'config') return (
    <SectionConfig
      onDone={handleConfigDone}
      onBack={() => setScreen('dash')}
      onBulkImportClick={() => { setBulkTargetQuizId(null); setShowBulkModal(true) }}
    />
  )

  if (screen === 'editor' && draftQ && draftMeta) return (
    <QuestionEditor
      initQuestions={draftQ}
      questions={draftQ}
      meta={draftMeta}
      quizTitle={draftMeta.title}
      timePerQ={draftMeta.timePerQ}
      instructions={draftMeta.instructions}
      initSolutionPdf={draftMeta.solutionPdf}
      initSolutionPdfName={draftMeta.solutionPdfName}
      saving={saving}
      saveError={saveErr}
      saveErr={saveErr}
      onSave={handleSave}
      onBack={() => setScreen('config')}
      onBulkImportClick={() => { setBulkTargetQuizId(null); setShowBulkModal(true) }}
      onImportClick={() => { setBulkTargetQuizId(null); setShowBulkModal(true) }}
    />
  )

  if (screen === 'bulk_review' && bulkAnalysisData) return (
    <QuestionReviewScreen
      analysisData={bulkAnalysisData}
      extractedQuestions={bulkAnalysisData.questions || []}
      metadata={{
        filename: bulkAnalysisData.filename || 'Uploaded PDF',
        total_questions: bulkAnalysisData.total_questions || (bulkAnalysisData.questions?.length || 0),
        title: bulkAnalysisData.filename ? bulkAnalysisData.filename.replace(/\.pdf$/i, '').replace(/_/g, ' ') : 'Imported Quiz'
      }}
      onConfirmImport={handleConfirmBulkImport}
      onConfirm={handleConfirmBulkImport}
      onCancel={() => { setScreen('dash'); setBulkAnalysisData(null); setBulkTargetQuizId(null) }}
      importing={bulkImporting}
      isSubmitting={bulkImporting}
    />
  )

  if (screen === 'analytics' && analyticsQuiz) return (
    <AnalyticsDashboard
      quiz={analyticsQuiz}
      onBack={() => setScreen('dash')}
    />
  )

  if (screen === 'notices') return (
    <AdminNoticeManager onBack={() => setScreen('dash')} />
  )

  if (screen === 'users') return (
    <AdminUsers onBack={() => setScreen('dash')} />
  )

  if (screen === 'planner') return (
    <TestPlannerAdmin onBack={() => setScreen('dash')} />
  )

  if (screen === 'feedback') return (
    <AdminFeedback onBack={() => setScreen('dash')} />
  )

  if (screen === 'subscribers') return (
    <Subscribers onBack={() => setScreen('dash')} />
  )

  if (screen === 'batch') return (
    <BatchInsights onBack={() => setScreen('dash')} />
  )

  if (screen === 'solutions' && solutionsQuiz) return (
    <SolutionsFromPdf quiz={solutionsQuiz} allQuizzes={quizzes} onBack={() => { setScreen('dash'); setSolutionsQuiz(null); reload() }} />
  )

  if (screen === 'chapters' && taggingQuizId) return (
    <ChapterTagger quizId={taggingQuizId} onBack={() => { setScreen('dash'); setTaggingQuizId(null); reload() }} />
  )

  // ── Dashboard ────────────────────────────────────────────────────────────────
  return (
    <div style={{ maxWidth: 'var(--page-max)', margin: '0 auto', padding: '2rem 1.5rem' }}>
      <PdfUploadModal
        open={showBulkModal}
        onClose={() => { setShowBulkModal(false); setBulkTargetQuizId(null) }}
        onAnalysisComplete={handleBulkAnalysisComplete}
        quizId={bulkTargetQuizId}
      />

      <input
        ref={pdfInputRef}
        type="file"
        accept="application/pdf"
        style={{ display: 'none' }}
        onChange={onPdfFileSelected}
      />

      {/* Edit Availability Modal (Feature 2 B) */}
      {editingAvailQuiz && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(10, 10, 25, 0.6)', backdropFilter: 'blur(4px)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 600, padding: '1rem' }}>
          <div style={{ background: '#fff', borderRadius: 20, padding: '2rem', maxWidth: 460, width: '100%', boxShadow: '0 25px 50px rgba(0,0,0,0.25)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 }}>
              <span style={{ fontSize: 24 }}>🕒</span>
              <div>
                <h3 style={{ margin: 0, fontSize: 18, fontWeight: 900, color: '#111827' }}>Edit Test Availability</h3>
                <p style={{ margin: '2px 0 0', fontSize: 12, color: '#6366f1', fontWeight: 700 }}>{editingAvailQuiz.title}</p>
              </div>
            </div>

            <p style={{ fontSize: 13, color: '#64748b', marginBottom: 16 }}>
              Set when students can begin and complete this test. Times are interpreted in <strong>Asia/Kolkata (IST)</strong>.
            </p>

            <div style={{ display: 'grid', gap: 12, marginBottom: 16 }}>
              <div>
                <label className="lbl" style={{ fontSize: 12 }}>Availability Start Time (IST)</label>
                <input
                  type="datetime-local"
                  className="inp"
                  value={availStartInput}
                  onChange={e => setAvailStartInput(e.target.value)}
                  style={{ fontSize: 13 }}
                />
              </div>

              <div>
                <label className="lbl" style={{ fontSize: 12 }}>Availability End Time (IST)</label>
                <input
                  type="datetime-local"
                  className="inp"
                  value={availEndInput}
                  onChange={e => setAvailEndInput(e.target.value)}
                  style={{ fontSize: 13 }}
                />
              </div>

              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  type="button"
                  className="btn-sec"
                  style={{ fontSize: 11, padding: '4px 8px' }}
                  onClick={() => {
                    const n = new Date()
                    const t = new Date(n.getTime() + 48 * 3600 * 1000)
                    setAvailStartInput(toLocalInput(n))
                    setAvailEndInput(toLocalInput(t))
                  }}
                >
                  Quick: Now + 48h
                </button>
                <button
                  type="button"
                  className="btn-sec"
                  style={{ fontSize: 11, padding: '4px 8px' }}
                  onClick={() => {
                    setAvailStartInput('')
                    setAvailEndInput('')
                  }}
                >
                  Clear Window (Open)
                </button>
              </div>
            </div>

            {availErr && (
              <div style={{ padding: '8px 12px', background: '#fef2f2', border: '1px solid #fca5a5', borderRadius: 8, fontSize: 12, color: '#dc2626', marginBottom: 14 }}>
                ⚠ {availErr}
              </div>
            )}

            <div style={{ display: 'flex', gap: 10 }}>
              <button
                type="button"
                className="btn-sec"
                style={{ flex: 1 }}
                onClick={() => setEditingAvailQuiz(null)}
                disabled={savingAvail}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn-pri"
                style={{ flex: 1.5, fontWeight: 800 }}
                onClick={handleSaveAvailability}
                disabled={savingAvail}
              >
                {savingAvail ? 'Saving…' : 'Save Availability'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Top Header */}
      <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', marginBottom: 26, flexWrap: 'wrap', gap: 16 }}>
        <div>
          <p className="home-eyebrow">{loading ? 'Loading…' : `${quizzes.length} test${quizzes.length !== 1 ? 's' : ''} · ${quizzes.filter(q => q.status === 'published').length} published`}</p>
          <h2 className="home-title">Admin Dashboard</h2>
        </div>
        <div style={{ display: 'flex', gap: 9, flexWrap: 'wrap' }}>
          <button
            className="btn-sec"
            style={{ display: 'flex', alignItems: 'center', gap: 6, color: '#4338ca', borderColor: '#c7d2fe', background: '#eef2ff' }}
            onClick={() => setScreen('batch')}
          >
            <Users size={16} aria-hidden /> Students & Progress
          </button>
          <button
            className="btn-sec"
            style={{ display: 'flex', alignItems: 'center', gap: 6 }}
            onClick={() => setScreen('subscribers')}
          >
            <CreditCard size={16} aria-hidden /> Subscribers
          </button>
          <button
            className="btn-sec"
            style={{ display: 'flex', alignItems: 'center', gap: 6 }}
            onClick={() => setScreen('planner')}
          >
            <CalendarDays size={16} aria-hidden /> Test Planner
          </button>
          <button
            className="btn-sec"
            style={{ display: 'flex', alignItems: 'center', gap: 6 }}
            onClick={() => setScreen('notices')}
          >
            <Megaphone size={16} aria-hidden /> Notice Board
          </button>
          <button
            className="btn-sec"
            style={{ display: 'flex', alignItems: 'center', gap: 6 }}
            onClick={() => setScreen('feedback')}
          >
            <MessageSquare size={16} aria-hidden /> Requests &amp; Feedback
            {newFeedback > 0 && <span aria-label={`${newFeedback} new`} style={{ background: '#ef4444', color: '#fff', fontSize: 10, fontWeight: 800, borderRadius: 10, padding: '1px 6px' }}>{newFeedback}</span>}
          </button>
          <button
            className="btn-pri"
            style={{ display: 'flex', alignItems: 'center', gap: 6 }}
            onClick={() => { setBulkTargetQuizId(null); setShowBulkModal(true) }}
          >
            <FileUp size={16} aria-hidden /> Bulk Import PDF
          </button>
          <button className="btn-pri" onClick={() => setScreen('config')}>+ New Quiz</button>
        </div>
      </div>

      {error && (
        <div style={{ marginBottom: 16, padding: '12px 16px', background: '#fef2f2', border: '1px solid #fca5a5', borderRadius: 12, fontSize: 14, color: '#dc2626' }}>
          ⚠ {error} — <button onClick={reload} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#dc2626', textDecoration: 'underline', fontSize: 14, fontWeight: 700 }}>Retry</button>
        </div>
      )}

      {!loading && quizzes.length === 0 && !error && (
        <div style={{ textAlign: 'center', padding: '4rem 2rem', background: '#fff', borderRadius: 20, border: '1.5px dashed #e2e8f0' }}>
          <div style={{ fontSize: 54, marginBottom: 14 }}>📋</div>
          <p style={{ fontWeight: 800, fontSize: 18, margin: '0 0 6px', color: '#111827' }}>No quizzes yet</p>
          <p style={{ color: '#94a3b8', fontSize: 14, marginBottom: 20 }}>Create a quiz manually or auto-extract questions in bulk from a PDF.</p>
          <div style={{ display: 'flex', justifyContent: 'center', gap: 12 }}>
            <button
              className="btn-pri"
              style={{ background: 'linear-gradient(135deg,#6366f1,#8b5cf6)' }}
              onClick={() => { setBulkTargetQuizId(null); setShowBulkModal(true) }}
            >
              ⚡ Bulk Import from PDF
            </button>
            <button className="btn-sec" onClick={() => setScreen('config')}>Manual Setup</button>
          </div>
        </div>
      )}

      {/* Quizzes List */}
      <div className="card-grid">
        {quizzes.map(quiz => {
          const hasPdf = Boolean(quiz.has_solution_pdf || quiz.solution_pdf_name)
          const isBusy = uploadingPdfQuizId === quiz.id
          const hasWindow = Boolean(quiz.availability_start || quiz.availability_end)
          const untaggedCount = quiz.untagged_count ?? (quiz.questions || []).filter(q => !q.chapter).length

          return (
            <div key={quiz.id} className="quiz-row" style={{ flexWrap: 'wrap', gap: 12, padding: '1.2rem 1.4rem' }}>
              <div style={{ width: 10, height: 10, borderRadius: '50%', background: quiz.status === 'published' ? '#34d399' : '#fbbf24', flexShrink: 0 }} />

              <div style={{ flex: 1, minWidth: 240 }}>
                <div style={{ fontWeight: 800, fontSize: 16, color: '#111827', marginBottom: 4 }}>
                  {quiz.title}
                </div>
                <div style={{ fontSize: 12, color: '#64748b', display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center', marginBottom: 4 }}>
                  <span>📝 {quiz.question_count ?? quiz.questions?.length ?? 0} Qs</span>
                  <span>⏱ {quiz.total_duration_minutes != null ? formatMinutes(quiz.total_duration_minutes) : formatMinutes(((quiz.time_per_q_sec || 300) / 60) * (quiz.question_count || quiz.questions?.length || 1))}</span>
                  <span>📅 Created {new Date(quiz.created_at).toLocaleDateString()}</span>
                  {hasPdf && (
                    <span style={{ color: '#059669', fontWeight: 800, background: '#ecfdf5', padding: '1px 8px', borderRadius: 6, border: '1px solid #a7f3d0' }}>
                      📄 Solution PDF
                    </span>
                  )}
                </div>

                {/* Availability Display */}
                <div style={{ fontSize: 12, color: '#4338ca', background: '#eef2ff', padding: '3px 10px', borderRadius: 8, display: 'inline-flex', alignItems: 'center', gap: 6, marginTop: 2 }}>
                  <span>🕒</span>
                  {hasWindow ? (
                    <span>
                      <strong>Window:</strong> {formatIST(quiz.availability_start)} → {formatIST(quiz.availability_end)}
                    </span>
                  ) : (
                    <span><strong>Window:</strong> Open (No deadline)</span>
                  )}
                </div>
              </div>

              <span className={`tag ${quiz.status === 'published' ? 'tag-green' : 'tag-yellow'}`} style={{ fontWeight: 800 }}>
                {quiz.status === 'published' ? 'Published' : 'Draft'}
              </span>

              {/* Action Buttons */}
              <div style={{ display: 'flex', gap: 7, flexShrink: 0, maxWidth: '100%', flexWrap: 'wrap', alignItems: 'center' }}>
                {/* Feature 2: Edit Availability */}
                <button
                  className="btn-sec"
                  style={{ fontSize: 12, padding: '6px 12px', color: '#4338ca', borderColor: '#c7d2fe', background: '#f5f3ff', fontWeight: 800 }}
                  onClick={() => handleOpenEditAvail(quiz)}
                >
                  🕒 Edit Availability
                </button>

                {/* Feature 4: Manage Solution PDF */}
                {hasPdf ? (
                  <>
                    <button
                      className="btn-sec"
                      style={{ fontSize: 12, padding: '6px 10px', color: '#059669', fontWeight: 800 }}
                      title="View solution PDF"
                      onClick={() => viewSolutionPdf(quiz.id)}
                    >
                      📄 View PDF
                    </button>
                    <button
                      className="btn-sec"
                      style={{ fontSize: 12, padding: '6px 8px' }}
                      title="Replace solution PDF"
                      disabled={isBusy}
                      onClick={() => triggerUploadPdf(quiz.id)}
                    >
                      🔄
                    </button>
                    <button
                      className="btn-sec"
                      style={{ fontSize: 12, padding: '6px 8px', color: '#dc2626' }}
                      title="Remove solution PDF"
                      disabled={isBusy}
                      onClick={() => handleDeletePdf(quiz.id)}
                    >
                      ✕
                    </button>
                  </>
                ) : (
                  <button
                    className="btn-sec"
                    style={{ fontSize: 12, padding: '6px 11px', color: '#4f46e5', fontWeight: 700 }}
                    title="Upload solution PDF"
                    disabled={isBusy}
                    onClick={() => triggerUploadPdf(quiz.id)}
                  >
                    {isBusy ? 'Uploading…' : '+ Solution PDF'}
                  </button>
                )}

                <button
                  className="btn-sec"
                  style={{ fontSize: 12, padding: '6px 11px', fontWeight: 700, ...(quiz.solution_count > 0 ? { color: '#047857', borderColor: '#a7f3d0', background: '#ecfdf5' } : { color: '#4f46e5' }) }}
                  title="Show a worked solution under every question, cut from the solution PDF"
                  onClick={() => { setSolutionsQuiz(quiz); setScreen('solutions') }}
                >
                  🧾 {quiz.solution_count > 0 ? `Solutions ${quiz.solution_count}/${quiz.question_count ?? '?'}` : 'Add solutions from PDF'}
                </button>
                <button
                  className="btn-sec"
                  style={{ fontSize: 12, padding: '6px 10px', color: '#6366f1' }}
                  title="Import more questions from PDF into this quiz"
                  onClick={() => { setBulkTargetQuizId(quiz.id); setShowBulkModal(true) }}
                >
                  ⚡ +PDF Qs
                </button>
                <button
                  className="btn-sec"
                  style={{ fontSize: 12, padding: '6px 11px', ...(untaggedCount > 0 ? { color: '#b45309', borderColor: '#fcd34d', background: '#fffbeb', fontWeight: 800 } : {}) }}
                  title="Tag questions with subject + chapter for weak-chapter analysis"
                  onClick={() => { setTaggingQuizId(quiz.id); setScreen('chapters') }}
                >
                  🏷 Chapters{untaggedCount > 0 ? ` (${untaggedCount} untagged)` : ''}
                </button>
                {quiz.missing_key_count > 0 && (
                  <button
                    className="btn-sec"
                    style={{ fontSize: 12, padding: '6px 11px', color: '#b91c1c', borderColor: '#fca5a5', background: '#fef2f2', fontWeight: 800 }}
                    title="These questions are not scored until you set their answer key"
                    onClick={() => { setTaggingQuizId(quiz.id); setScreen('chapters') }}
                  >
                    🔑 {quiz.missing_key_count} missing answer key{quiz.missing_key_count !== 1 ? 's' : ''}
                  </button>
                )}
                <button
                  className="btn-sec"
                  style={{ fontSize: 12, padding: '6px 11px' }}
                  onClick={() => handleAnalytics(quiz)}
                >
                  📊 Analytics
                </button>
                <select
                  className="inp-sm"
                  title="Category: decides which plan unlocks this test (JEE Advanced needs the Main + Advanced plan)"
                  value={quiz.category || 'jee_main'}
                  onChange={async e => {
                    try { await updateQuiz(quiz.id, { category: e.target.value }); reload() }
                    catch (err) { alert(err?.response?.data?.detail || 'Could not change the category.') }
                  }}
                  style={{ fontSize: 12, padding: '5px 8px' }}
                >
                  {CATEGORIES.map(c => <option key={c.id} value={c.id}>{c.label}</option>)}
                </select>
                <select
                  className="inp-sm"
                  title="Which students see this test"
                  value={quiz.audience || 'all'}
                  onChange={async e => {
                    try { await updateQuiz(quiz.id, { audience: e.target.value }); reload() }
                    catch (err) { alert(err?.response?.data?.detail || 'Could not change who sees this test.') }
                  }}
                  style={{ fontSize: 12, padding: '5px 8px' }}
                >
                  {AUDIENCES.map(a => <option key={a.id} value={a.id}>{a.id === 'all' ? 'Visible: all students' : `Visible: ${a.label}`}</option>)}
                </select>
                <label
                  title="Free test: students on the free trial (not paid) can write only the free tests"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 700, cursor: 'pointer',
                    padding: '5px 10px', borderRadius: 8, border: `1px solid ${quiz.is_free ? '#a7f3d0' : '#e5e7eb'}`,
                    background: quiz.is_free ? '#ecfdf5' : '#fff', color: quiz.is_free ? '#047857' : '#475569' }}
                >
                  <input
                    type="checkbox"
                    checked={Boolean(quiz.is_free)}
                    onChange={async e => {
                      try { await updateQuiz(quiz.id, { is_free: e.target.checked }); reload() }
                      catch (err) { alert(err?.response?.data?.detail || 'Could not change the free test setting.') }
                    }}
                  />
                  Free test
                </label>
                {quiz.category === 'jee_advanced' && (() => {
                  // Paper 1 + Paper 2 → combined score and rank for students
                  const partner = quiz.paper_group ? quizzes.find(o => o.paper_group === quiz.paper_group && o.id !== quiz.id) : null
                  const others = quizzes.filter(o => o.id !== quiz.id && o.category === 'jee_advanced')
                  return (
                    <select
                      className="inp-sm"
                      title="Link JEE Advanced Paper 1 and Paper 2: students get a combined score and rank"
                      value={partner ? partner.id : ''}
                      onChange={async e => {
                        try { await linkPapers(quiz.id, e.target.value || null); reload() }
                        catch (err) { alert(err?.response?.data?.detail || 'Could not link the papers.') }
                      }}
                      style={{ fontSize: 12, padding: '5px 8px', maxWidth: 220 }}
                    >
                      <option value="">{quiz.paper_no ? `Paper ${quiz.paper_no}: unlink` : 'Link with Paper 2…'}</option>
                      {others.map(o => <option key={o.id} value={o.id}>{(partner && partner.id === o.id ? `Paper ${quiz.paper_no} + ` : 'With: ') + o.title}</option>)}
                    </select>
                  )
                })()}
                <button
                  className="btn-sec"
                  style={{ fontSize: 12, padding: '6px 11px' }}
                  onClick={() => togglePublish(quiz)}
                >
                  {quiz.status === 'published' ? 'Unpublish' : 'Publish'}
                </button>
                <button className="btn-danger" onClick={() => setDeleteTarget(quiz)}>Delete</button>
              </div>
            </div>
          )
        })}
      </div>
      {deleteTarget && (
        <DeleteQuizModal
          quiz={deleteTarget}
          onClose={() => setDeleteTarget(null)}
          onConfirm={async () => { await remove(deleteTarget.id); setDeleteTarget(null) }}
        />
      )}
    </div>
  )
}
