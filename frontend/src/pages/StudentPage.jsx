import { useState, useEffect, useCallback } from 'react'
import { Clock, Lock, ClipboardList } from 'lucide-react'
import StudentHome from '../components/Student/StudentHome.jsx'
import AttemptHistory from '../components/Student/AttemptHistory.jsx'
import QuizAttempt from '../components/Quiz/QuizAttempt.jsx'
import DemoResult from '../components/Student/DemoResult.jsx'
import { makeDemoQuiz, clearOldDemoRuns, gradeDemo } from '../services/demoTest.js'
import { examOrder } from '../services/examOrder.js'
import Tour, { tourSeen, markTourSeen } from '../components/Common/Tour.jsx'
import Results from '../components/Quiz/Results.jsx'
import AnalyticsDashboard from '../components/Admin/Analytics/AnalyticsDashboard.jsx'
import CelebrationOverlay from '../components/Quiz/CelebrationOverlay.jsx'
import NoticeBoard from '../components/Notice/NoticeBoard.jsx'
import PasswordInput from '../components/Common/PasswordInput.jsx'
import { submitAttempt, autosaveAttempt, saveStrikes, getLeaderboard, getMyAttempts } from '../services/sessionService.js'
import { lockDetectionState, requestLockDetection } from '../services/screenGuard.js'
import { SubscribeButton } from '../components/Billing/AccessBanner.jsx'
import { buildAnswerPayload } from '../services/answerPayload.js'
import { startQuizAttempt, getQuiz, fromApiFormat } from '../services/quizService.js'
import MyProgress from '../components/Progress/MyProgress.jsx'
import MySyllabus from '../components/Progress/MySyllabus.jsx'
import MistakeNotebook from '../components/Practice/MistakeNotebook.jsx'
import WeakChapterPractice from '../components/Practice/WeakChapterPractice.jsx'
import Subscription from '../components/Billing/Subscription.jsx'
import FeedbackScreen from '../components/Feedback/FeedbackScreen.jsx'
import { resumableSeconds, clearAttempt, writeAttempt, readAutoNextPref, writeAutoNextPref, autoNextForResume } from '../services/attemptStorage.js'
import { enterFullscreen, exitFullscreen } from '../services/fullscreen.js'
import { login as apiLogin } from '../services/authService.js'
import { formatMinutes } from '../services/utils.js'

function formatIST(dateStr) {
  if (!dateStr) return ''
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

// Tour of the exam screen, shown on the first demo test (the demo clock waits until it is closed)
const EXAM_TOUR = [
  { target: null, title: 'The exam screen', text: 'This screen works like the real JEE Main computer-based test. A short tour first: the clock starts when it ends.' },
  { target: '.cbt-time:not(.cbt-qtime)', title: 'Time Left', text: 'Time for the whole test. At 0 the test is submitted by itself, with every saved answer.' },
  { target: '.cbt-qtime', title: 'This Question', text: 'Each question gets the test time ÷ the number of questions. At 0 you move to the next question, and a choice on screen is saved first.' },
  { target: '.cbt-tabs', title: 'Subjects', text: 'Mathematics, then Physics, then Chemistry. Tap a subject to jump to it.' },
  { target: ['.cbt-opts', '.cbt-qscroll'], title: 'Answer here', text: 'Tap an option. For a numerical question, type the number.' },
  { target: '.cbt-btn.green', title: 'SAVE & NEXT: important!', text: 'Your choice counts ONLY after you press a save button. Moving away with NEXT, BACK or the palette does not save it.' },
  { target: '.cbt-btn.blue', title: 'Mark for review', text: 'Not sure? MARK FOR REVIEW & NEXT keeps the question purple so you can come back. SAVE & MARK FOR REVIEW saves the answer too, and it is counted.' },
  { target: ['.cbt-pal-btn', '.cbt-pal'], title: 'Question palette', text: 'Green = answered, red = not answered, grey = not visited, purple = marked for review, purple with a tick = answered and marked (counted). Tap a number to go there.' },
  { target: '.cbt-btn.submit', title: 'SUBMIT', text: 'Shows a summary of each subject first, then submits. On the last question the buttons read SAVE and MARK FOR REVIEW.' },
  { target: null, title: 'Ready?', text: 'Marking: +4 for a correct answer, −1 for a wrong option, 0 for a wrong number. The demo is practice only. Press Start and the clock begins.' },
]

export default function StudentPage({
  user, screen, setScreen,
  activeQuiz, currentResult,
  attempts, setAttempts,
  viewingAttempt, setViewingAttempt,
  unreadCount = 0, onMarkNoticesRead,
  onTake, onResult, onLogout,
}) {
  const [session, setSession] = useState(null)
  const [leaderboard, setLeaderboard] = useState([])
  const [analyticsQuiz, setAnalyticsQuiz] = useState(null)
  // Built-in demo test (browser only): the running demo quiz, then its result
  const [demoQuiz, setDemoQuiz] = useState(null)
  const [demoResult, setDemoResult] = useState(null)
  const [examTour, setExamTour] = useState(false)   // exam-screen tour on the first demo test; the clock waits
  useEffect(() => { if (screen !== 'quiz' && demoQuiz) setDemoQuiz(null) }, [screen, demoQuiz])
  const startDemo = () => {
    enterFullscreen()   // inside the click, like a real test
    clearOldDemoRuns()
    setDemoResult(null)
    setDemoQuiz(makeDemoQuiz())
    setExamTour(!tourSeen('exam', user?.id))
    setScreen('quiz')
  }
  const handleDemoSubmit = async (answers) => {
    setDemoResult(gradeDemo(answers))
    setScreen('demoResult')
  }

  // Pre-test instructions modal state
  const [instructionTarget, setInstructionTarget] = useState(null)
  const [startingAttempt, setStartingAttempt] = useState(false)
  const [startError, setStartError] = useState(null)
  const [needsPass, setNeedsPass] = useState(false)   // 402: trial / pass ended
  // "Auto next" (student feedback, Dec 2026): asked on the instructions screen; null = not chosen yet
  const [autoNext, setAutoNext] = useState(null)
  const [autoNextHint, setAutoNextHint] = useState(false)
  // Chrome on Android / desktop can tell a locked screen apart from switching apps (one-time permission)
  const [lockPerm, setLockPerm] = useState('unsupported')
  useEffect(() => {
    if (instructionTarget) lockDetectionState().then(setLockPerm)
  }, [instructionTarget])

  // Celebration overlay state
  const [celebrationResult, setCelebrationResult] = useState(null)
  const [pendingResultsData, setPendingResultsData] = useState(null)

  // Session expired recovery state
  const [showSessionExpired, setShowSessionExpired] = useState(false)
  const [reauthPassword, setReauthPassword] = useState('')
  const [reauthError, setReauthError] = useState(null)
  const [reauthLoading, setReauthLoading] = useState(false)

  // Track active quiz session for authentication interceptors
  useEffect(() => {
    if (screen === 'quiz' && session?.id) {
      sessionStorage.setItem('quizee_active_quiz', 'true')
      sessionStorage.setItem('quizee_active_session_id', session.id)
    } else {
      sessionStorage.removeItem('quizee_active_quiz')
      sessionStorage.removeItem('quizee_active_session_id')
    }
  }, [screen, session])

  // Listen for session expiration events during active quiz
  useEffect(() => {
    const handleExpired = () => {
      setShowSessionExpired(true)
    }
    window.addEventListener('auth:session-expired', handleExpired)
    return () => window.removeEventListener('auth:session-expired', handleExpired)
  }, [])

  const handleReauth = async (e) => {
    e?.preventDefault()
    if (!reauthPassword) return
    setReauthLoading(true)
    setReauthError(null)
    try {
      await apiLogin({ email: user.email, password: reauthPassword })
      setShowSessionExpired(false)
      setReauthPassword('')
    } catch (err) {
      setReauthError(err?.response?.data?.detail || 'Invalid password. Please try again.')
    } finally {
      setReauthLoading(false)
    }
  }

  // Load student's attempts from the database on mount
  const loadAttempts = async () => {
    try {
      const data = await getMyAttempts()
      if (Array.isArray(data)) {
        const mapped = data.map(item => ({
          id: item.id,
          date: item.submitted_at || item.date,
          quizTitle: item.quiz_title || item.quizTitle,
          quizId: item.quiz_id || item.quizId,
          sessionId: item.session_id,
          session_id: item.session_id,
          score: item.score,
          total_marks: item.total_marks,
          totalQ: item.questions?.length || item.total_questions || 0,
          total_questions: item.questions?.length || item.total_questions || 0,
          attempted_count: item.attempted_count,
          correct_count: item.correct_count,
          incorrect_count: item.incorrect_count,
          skipped_count: item.skipped_count,
          marked_count: item.marked_count,
          accuracy: item.accuracy,
          rank: item.rank,
          total_participants: item.total_participants,
          time_taken_sec: item.time_taken_sec,
          totalTimeSpent: item.time_taken_sec,
          auto: item.auto,
          solution_pdf_name: item.solution_pdf_name,
          has_solution_pdf: item.has_solution_pdf,
          questions: item.questions || [],
          answers: (item.questions || []).reduce((acc, q, idx) => {
            if (q.selected_option !== null && q.selected_option !== undefined) {
              acc[idx] = q.selected_option
            } else if (q.userAnswer !== null && q.userAnswer !== undefined) {
              acc[idx] = q.userAnswer
            }
            return acc
          }, {}),
          questionTimes: (item.questions || []).reduce((acc, q, idx) => {
            acc[idx] = q.time_taken_sec || q.timeSpent || 0
            return acc
          }, {})
        }))
        setAttempts(mapped)
      }
    } catch (err) {
      console.error('Failed to load my attempts:', err)
    }
  }

  useEffect(() => {
    loadAttempts()
  }, [])

  // Load leaderboard when inspecting attempt from history
  useEffect(() => {
    const sId = viewingAttempt?.session_id || viewingAttempt?.sessionId
    if (screen === 'historyDetail' && sId) {
      getLeaderboard(sId)
        .then(lb => setLeaderboard(lb || []))
        .catch(err => {
          console.error('Failed to load leaderboard for attempt:', err)
          setLeaderboard([])
        })
    }
  }, [screen, viewingAttempt?.session_id, viewingAttempt?.sessionId])

  // Student clicks Start on a quiz card → show pre-test instruction screen FIRST
  const handleTake = (quiz) => {
    setStartError(null)
    // An unfinished attempt on this device → skip the instructions and resume directly
    if (resumableSeconds(user?.id, quiz.id) > 0 || quiz.in_progress) {
      handleStartAttemptNow(quiz)
      return
    }
    setAutoNext(readAutoNextPref(user?.id))   // preselect the student's last choice (none the first time)
    setAutoNextHint(false)
    setInstructionTarget(quiz)
  }

  // Pre-test instruction screen: Student clicks "Start Test Now" (or resume from the home card)
  const handleStartAttemptNow = async (quizArg) => {
    const target = (quizArg && quizArg.id) ? quizArg : instructionTarget
    if (!target || startingAttempt) return
    // From the instructions screen the student must answer the "Auto next" question first
    const fromInstructions = !(quizArg && quizArg.id)
    if (fromInstructions && autoNext === null) { setAutoNextHint(true); return }
    const useAutoNext = fromInstructions ? autoNext : autoNextForResume(user?.id, target.id)
    // Must run inside the click (user gesture) — before any await
    enterFullscreen()
    setStartingAttempt(true)
    setStartError(null)

    try {
      const resp = await startQuizAttempt(target.id)
      setSession({
        id: resp.session_id,
      })
      // Lists only carry lightweight cards; load the full (student-safe) test now
      const full = fromApiFormat(await getQuiz(target.id))

      // Update quiz effective duration if clamped by closing deadline
      const category = full.category || target.category || 'jee_main'
      const configuredQuiz = {
        ...target,
        ...full,
        category,
        // JEE Main order on screen: Mathematics → Physics → Chemistry (JEE Advanced keeps its paper's order)
        questions: examOrder(full.questions || [], category),
        legacyOrderIds: (full.questions || []).map(q => q.id),   // order before this change, for tests already in progress
        savedAnswers: resp.saved_answers || [],
        savedTabSwitches: resp.tab_switches || 0,
        effectiveDurationSec: resp.duration_sec,
        effectiveDeadline: resp.effective_deadline,
        timePerQ: Math.max(1, Math.round(resp.duration_sec / (full.questions?.length || 1))),
        autoNext: useAutoNext,
      }
      writeAttempt(user?.id, target.id, 'autonext', useAutoNext)
      if (fromInstructions) writeAutoNextPref(user?.id, useAutoNext)

      onTake(configuredQuiz)
      setInstructionTarget(null)
      setScreen('quiz')
    } catch (err) {
      console.error('Failed to start attempt:', err)
      exitFullscreen()
      setNeedsPass(err?.response?.status === 402)
      setStartError(err?.response?.data?.detail || 'Failed to start quiz attempt. Please check availability window.')
      // Test already finished/closed on the server → forget the stale local copy
      if ([400, 403, 404].includes(err?.response?.status)) clearAttempt(user?.id, target.id)
      if (!instructionTarget) setInstructionTarget(target)
    } finally {
      setStartingAttempt(false)
    }
  }

  // Autosave from QuizAttempt (every ~30 s and when the tab is hidden)
  const handleAutosave = useCallback(async (answers, marked, questionTimes, totalTimeSpent) => {
    if (!activeQuiz || !session) return null
    const payload = buildAnswerPayload(activeQuiz.questions || [], answers, marked, questionTimes)
    return autosaveAttempt(session.id, payload, totalTimeSpent)
  }, [activeQuiz, session])

  // Strike count → server (keeps the highest value, so refresh / new device can't reset it)
  const handleStrike = useCallback(async (count) => {
    if (!session) return null
    return saveStrikes(session.id, count)
  }, [session])

  // Submit attempt from QuizAttempt component
  const handleSubmit = async (answers, auto, marked = new Set(), questionTimes = {}, totalTimeSpent = 0) => {
    if (!activeQuiz || !session) return
    const questions = activeQuiz.questions || []

    const payload = buildAnswerPayload(questions, answers, marked, questionTimes)

    let attemptResult
    try {
      attemptResult = await submitAttempt(session.id, payload, totalTimeSpent, auto)
    } catch (e) {
      console.error('Submit to backend failed', e)
      // Re-throw so QuizAttempt knows submit failed, preserves answers, and allows retry
      throw e
    }

    // Backend is the authoritative source of truth for evaluation, scores, and review statuses
    const correctMap = {}
    for (const r of attemptResult.results || []) {
      correctMap[r.question_id] = r
    }

    const resolved = questions.map((q, i) => {
      const resItem = correctMap[q.id]
      const correctAns = resItem?.correct_answer ?? q.correct
      const rawAns = resItem?.raw_answer ?? q.raw_answer
      const userAns = answers[i]
      const isCorrect = resItem ? resItem.is_correct : false
      return {
        ...q,
        correct: correctAns,
        correct_answer: correctAns,
        raw_answer: rawAns,
        selectedOption: typeof userAns === 'number' ? userAns : null,
        userAnswer: userAns,
        response_text: q.question_type === 'numerical' ? (userAns ?? null) : (Array.isArray(userAns) ? JSON.stringify(userAns) : null),
        isCorrect,
        marked_for_review: marked.has(i) || resItem?.marked_for_review,
        marks_awarded: resItem?.marks_awarded,
        timeSpent: questionTimes[i] || 0,
      }
    })

    const score = attemptResult.score !== undefined ? attemptResult.score : 0
    const totalMarks = attemptResult.total_marks !== undefined ? attemptResult.total_marks : questions.reduce((sum, q) => sum + Number(q.positive_marks ?? q.marks ?? 4), 0)

    // Compute Section-wise Breakdown
    const secMap = {}
    resolved.forEach(q => {
      const s = q.section || 'General'
      if (!secMap[s]) {
        secMap[s] = {
          name: s,
          total: 0,
          correct: 0,
          timeSpent: 0,
          totalMarks: 0,
          score: 0,
        }
      }
      secMap[s].total += 1
      secMap[s].timeSpent += (q.timeSpent || 0)
      const qPos = Number(q.positive_marks ?? q.marks ?? 4)
      secMap[s].totalMarks += qPos
      if (q.isCorrect) secMap[s].correct += 1
      // Backend marks are authoritative: covers multi-correct partial credit and
      // numerical negatives (selectedOption is null for those question types).
      if (q.marks_awarded !== undefined && q.marks_awarded !== null) {
        secMap[s].score += Number(q.marks_awarded)
      } else if (q.isCorrect) {
        secMap[s].score += qPos
      }
    })

    const sectionBreakdown = Object.values(secMap).map(s => ({
      ...s,
      accuracyPct: s.total > 0 ? Math.round((s.correct / s.total) * 100) : 0,
    }))

    // Fetch leaderboard
    let lb = []
    try {
      lb = await getLeaderboard(session.id)
    } catch (e) {
      console.error('Failed to load leaderboard', e)
    }
    setLeaderboard(lb)

    const finalResultData = {
      id: attemptResult.id,
      answers,
      score,
      total_marks: totalMarks,
      accuracy: attemptResult.accuracy,
      correct_count: attemptResult.correct_count,
      incorrect_count: attemptResult.incorrect_count,
      skipped_count: attemptResult.skipped_count,
      marked_count: attemptResult.marked_count,
      attempted_count: attemptResult.attempted_count,
      rank: attemptResult.rank,
      total_participants: lb.length || 1,
      auto,
      questions: resolved,
      sectionBreakdown,
      totalTimeSpent,
      questionTimes,
      has_solution_pdf: activeQuiz.has_solution_pdf,
      solution_pdf_name: activeQuiz.solution_pdf_name,
    }

    // Persist locally and refresh database list
    const attempt = {
      id: attemptResult.id,
      date: new Date().toISOString(),
      quizTitle: activeQuiz.title,
      quizId: activeQuiz.id,
      ...finalResultData
    }
    setAttempts(prev => [attempt, ...prev.filter(a => a.id !== attempt.id)])
    loadAttempts()

    // Trigger celebration overlay before proceeding to results
    setPendingResultsData(finalResultData)
    setCelebrationResult(attemptResult)
  }

  const handleFinishCelebration = () => {
    if (pendingResultsData) {
      onResult(pendingResultsData)
    }
    setCelebrationResult(null)
    setPendingResultsData(null)
    setScreen('results')
  }

  // ── Pre-Test Instructions Modal (Feature 6) ──────────────────────────────────
  const instructionModal = instructionTarget && (
    <div style={{ position: 'fixed', inset: 0, background: 'rgba(10, 10, 25, 0.65)', backdropFilter: 'blur(4px)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 500, padding: '1.2rem' }}>
      <div style={{ background: '#fff', borderRadius: 24, padding: '2rem 2.2rem', maxWidth: 580, width: '100%', boxShadow: '0 25px 60px rgba(0,0,0,0.22)', maxHeight: '90vh', overflowY: 'auto' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 18 }}>
          <div style={{ width: 48, height: 48, borderRadius: 14, background: 'linear-gradient(135deg, #ede9fe, #ddd6fe)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 24, flexShrink: 0 }}>
            <ClipboardList size={24} color="#6d28d9" aria-hidden />
          </div>
          <div>
            <h3 style={{ margin: 0, fontSize: 20, fontWeight: 900, color: '#111827' }}>Test Instructions</h3>
            <p style={{ margin: '2px 0 0', fontSize: 13, color: '#6366f1', fontWeight: 700 }}>{instructionTarget.title}</p>
          </div>
        </div>

        {/* Quick parameters summary */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(115px, 1fr))', gap: 10, marginBottom: 18 }}>
          <div style={{ background: '#f8fafc', padding: '10px', borderRadius: 12, border: '1px solid #e2e8f0', textAlign: 'center' }}>
            <div style={{ fontSize: 11, color: '#64748b', fontWeight: 800 }}>QUESTIONS</div>
            <div style={{ fontSize: 16, fontWeight: 900, color: '#111827', marginTop: 2 }}>{instructionTarget.question_count ?? instructionTarget.questions?.length ?? 0} Qs</div>
          </div>
          <div style={{ background: '#f8fafc', padding: '10px', borderRadius: 12, border: '1px solid #e2e8f0', textAlign: 'center' }}>
            <div style={{ fontSize: 11, color: '#64748b', fontWeight: 800 }}>DURATION</div>
            <div style={{ fontSize: 16, fontWeight: 900, color: '#111827', marginTop: 2 }}>
              {formatMinutes(instructionTarget.total_duration_minutes != null
                ? instructionTarget.total_duration_minutes
                : (instructionTarget.question_count ?? instructionTarget.questions?.length ?? 0) * ((instructionTarget.time_per_q_sec || instructionTarget.timePerQ || 300) / 60))}
            </div>
          </div>
          <div style={{ background: '#ecfdf5', padding: '10px', borderRadius: 12, border: '1px solid #a7f3d0', textAlign: 'center' }}>
            <div style={{ fontSize: 11, color: '#065f46', fontWeight: 800 }}>CORRECT</div>
            <div style={{ fontSize: 16, fontWeight: 900, color: '#059669', marginTop: 2 }}>
              +{instructionTarget.positive_marks ?? instructionTarget.questions?.[0]?.positive_marks ?? 4} marks
            </div>
          </div>
          <div style={{ background: '#fef2f2', padding: '10px', borderRadius: 12, border: '1px solid #fecaca', textAlign: 'center' }}>
            <div style={{ fontSize: 11, color: '#991b1b', fontWeight: 800 }}>NEGATIVE</div>
            <div style={{ fontSize: 16, fontWeight: 900, color: '#dc2626', marginTop: 2 }}>
              {(() => { const n = Number(instructionTarget.negative_marks ?? instructionTarget.questions?.[0]?.negative_marks ?? 1) || 0; return n > 0 ? `−${n} marks` : 'None' })()}
            </div>
          </div>
        </div>

        {instructionTarget.availability_end && (
          <div style={{ padding: '8px 12px', background: '#eff6ff', borderRadius: 10, border: '1px solid #bfdbfe', fontSize: 12, color: '#1e40af', fontWeight: 700, marginBottom: 16 }}>
            <Clock size={13} aria-hidden style={{ verticalAlign: '-2px' }} /> Availability Deadline: {formatIST(instructionTarget.availability_end)} (Timer will be clamped to deadline if remaining time is less than test duration).
          </div>
        )}

        {/* Detailed Instructions content */}
        <div style={{ background: '#f8fafc', padding: '16px 18px', borderRadius: 14, border: '1px solid #e2e8f0', fontSize: 13, color: '#334155', lineHeight: 1.7, marginBottom: 18 }}>
          <div style={{ fontWeight: 800, color: '#0f172a', marginBottom: 8, fontSize: 14 }}>Rules & Guidelines:</div>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            <li><strong>Timer starts immediately</strong> upon clicking "Start Test Now".</li>
            <li><strong>Fullscreen:</strong> the test opens in fullscreen and the screen stays on. Leaving fullscreen or switching to another app or tab for more than 2 seconds counts as a strike; <strong>3 strikes auto-submit</strong>. Locking the phone screen is not a strike{lockPerm === 'granted' ? '' : ' (on iPhone, avoid locking the screen)'}.</li>
            <li><strong>Autosave:</strong> answers are saved on this device instantly and to the server every 30 seconds. If your connection drops, keep going.</li>
            <li><strong>Clear Response:</strong> Use the "Clear Response" button anytime to deselect an answer without affecting your "Mark for Review" status.</li>
            <li><strong>Mark for Review:</strong> You can mark questions for later review and return to them using the question palette.</li>
            <li><strong>Scoring:</strong> Correct answers receive positive marks. Incorrect answers receive negative marks penalty. Unanswered/skipped questions carry zero penalty.</li>
            <li><strong>Auto-Submit:</strong> The test will auto-submit when the overall timer expires. Ensure you finalize your answers in time.</li>
          </ul>
          {instructionTarget.instructions ? (
            <div style={{ marginTop: 12, paddingTop: 10, borderTop: '1px dashed #cbd5e1', whiteSpace: 'pre-line' }}>
              <strong>Test Instructions & Question Guidelines:</strong><br />
              {instructionTarget.instructions}
            </div>
          ) : (
            <div style={{ marginTop: 12, paddingTop: 10, borderTop: '1px dashed #cbd5e1', whiteSpace: 'pre-line' }}>
              <strong>Test Instructions & Question Guidelines:</strong><br />
              • Single Correct MCQ: Select exactly ONE option.<br />
              • Multi-Correct MCQ: Select all options you believe are correct.<br />
              • Partial Marking: Partial marks may be awarded when only a subset of correct options is selected and no wrong option is selected.<br />
              • Wrong Option Penalty: Selecting even one incorrect option in a Multi-Correct question results in the configured negative mark.<br />
              • Numerical Answer: Enter an integer or decimal value with at most 2 decimal places. Values with more than 2 decimal places are not allowed. Fewer than 2 decimal places is allowed (units or text are not permitted).<br />
              • Match the Column: Match items according to the instructions given in the question.
            </div>
          )}
        </div>

        <fieldset style={{ border: `1.5px solid ${autoNextHint ? '#f87171' : '#c7d2fe'}`, background: '#eef2ff', borderRadius: 14, padding: '12px 14px', margin: '0 0 16px' }}>
          <legend style={{ fontWeight: 800, color: '#1e1b4b', fontSize: 14, padding: '0 4px' }}>Do you want "Auto next"?</legend>
          <p style={{ margin: '0 0 10px', fontSize: 12.5, color: '#3730a3', lineHeight: 1.5 }}>
            Each question gets the test time ÷ the number of questions. With Auto next, when that time runs out your choice on screen is saved and the next question opens. It helps you manage time faster.
          </p>
          <div role="radiogroup" aria-label="Auto next" style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {[{ v: true, t: 'Yes, move me on' }, { v: false, t: 'No, I will move myself' }].map(o => {
              const on = autoNext === o.v
              return (
                <button key={String(o.v)} type="button" role="radio" aria-checked={on}
                  onClick={() => { setAutoNext(o.v); setAutoNextHint(false) }}
                  style={{ flex: 1, minWidth: 150, minHeight: 42, padding: '8px 12px', borderRadius: 10, fontSize: 13.5, fontWeight: 800, cursor: 'pointer',
                    border: '1.5px solid', borderColor: on ? '#4f46e5' : '#c7d2fe', background: on ? '#4f46e5' : '#fff', color: on ? '#fff' : '#3730a3' }}>
                  {on ? '✓ ' : ''}{o.t}
                </button>
              )
            })}
          </div>
          {autoNextHint && <div role="alert" style={{ marginTop: 8, fontSize: 12.5, color: '#b91c1c', fontWeight: 700 }}>Please choose Yes or No before starting.</div>}
        </fieldset>

        {lockPerm === 'prompt' && (
          <div style={{ padding: '10px 14px', background: '#f0fdf4', border: '1px solid #bbf7d0', borderRadius: 10, fontSize: 12.5, color: '#166534', marginBottom: 16, display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
            <span style={{ flex: 1, minWidth: 200 }}>
              <strong>Recommended:</strong> allow QuiZee to notice when your screen is locked, so locking your phone is never counted as a tab switch.
            </span>
            <button
              type="button"
              className="btn-sec"
              style={{ fontSize: 12, padding: '6px 12px', whiteSpace: 'nowrap' }}
              onClick={() => requestLockDetection().then(r => setLockPerm(r === 'granted' ? 'granted' : 'denied'))}
            >
              Allow
            </button>
          </div>
        )}

        {startError && (
          <div style={{ padding: '10px 14px', background: '#fef2f2', border: '1px solid #fca5a5', borderRadius: 10, fontSize: 13, color: '#dc2626', marginBottom: 16 }}>
            ⚠ {startError}
            {needsPass && (
              <div style={{ marginTop: 10 }}>
                <SubscribeButton status={null} only={instructionTarget?.category === 'jee_advanced' ? 'advanced' : null} onDone={() => { setNeedsPass(false); setStartError(null) }} />
              </div>
            )}
          </div>
        )}

        <div style={{ display: 'flex', gap: 10 }}>
          <button
            type="button"
            className="btn-sec"
            style={{ flex: 1, padding: '12px' }}
            onClick={() => setInstructionTarget(null)}
            disabled={startingAttempt}
          >
            Cancel
          </button>
          <button
            type="button"
            className="btn-pri"
            style={{ flex: 2, padding: '12px', fontSize: 15, fontWeight: 900 }}
            onClick={() => handleStartAttemptNow()}
            disabled={startingAttempt}
          >
            {startingAttempt ? 'Starting Test…' : 'Start Test Now →'}
          </button>
        </div>
      </div>
    </div>
  )

  if (screen === 'home') return (
    <>
      <StudentHome
        user={user}
        onTake={handleTake}
        onHistory={() => setScreen('history')}
        onProgress={() => setScreen('progress')}
        onNotebook={() => setScreen('notebook')}
        onSyllabus={() => setScreen('syllabus')}
        onSubscription={() => setScreen('subscription')}
        onFeedback={() => setScreen('feedback')}
        onAnalytics={quiz => { setAnalyticsQuiz(quiz); setScreen('analytics') }}
        onLogout={onLogout}
        attempts={attempts}
        histCount={attempts.length}
        onViewAttempt={a => { setViewingAttempt(a); setScreen('historyDetail') }}
        unreadCount={unreadCount}
        onOpenNotices={() => setScreen('notices')}
        onStartDemo={startDemo}
      />
      {instructionModal}
      {celebrationResult && (
        <CelebrationOverlay result={celebrationResult} onDone={handleFinishCelebration} />
      )}
    </>
  )

  if (screen === 'progress') return (
    <MyProgress
      onBack={() => setScreen('home')}
      onPractice={() => setScreen('practice')}
      onNotebook={() => setScreen('notebook')}
      onSyllabus={() => setScreen('syllabus')}
    />
  )

  if (screen === 'syllabus') return (
    <MySyllabus onBack={() => setScreen('home')} />
  )

  if (screen === 'notebook') return (
    <MistakeNotebook onBack={() => setScreen('home')} onPractice={() => setScreen('practice')} />
  )

  if (screen === 'practice') return (
    <WeakChapterPractice onBack={() => setScreen('home')} onNotebook={() => setScreen('notebook')} />
  )

  if (screen === 'feedback') return (
    <FeedbackScreen onBack={() => setScreen('home')} />
  )

  if (screen === 'subscription') return (
    <Subscription onBack={() => setScreen('home')} />
  )

  if (screen === 'notices') return (
    <NoticeBoard
      onBack={() => setScreen('home')}
      onMarkedRead={onMarkNoticesRead}
    />
  )

  if (screen === 'analytics' && analyticsQuiz) return (
    <AnalyticsDashboard
      quiz={analyticsQuiz}
      onBack={() => setScreen('home')}
    />
  )

  if (screen === 'quiz' && demoQuiz) return (
    <>
      <QuizAttempt key={demoQuiz.id} quiz={demoQuiz} userName={user?.name} userId={user?.id} onSubmit={handleDemoSubmit} holdTimer={examTour} />
      {examTour && <Tour steps={EXAM_TOUR} startLabel="Start the demo" onClose={() => { setExamTour(false); markTourSeen('exam', user?.id) }} />}
    </>
  )

  if (screen === 'demoResult' && demoResult) return (
    <DemoResult result={demoResult} onHome={() => setScreen('home')} onRetry={startDemo} />
  )

  if (screen === 'quiz' && activeQuiz) return (
    <>
      <QuizAttempt quiz={activeQuiz} userName={user?.name} userId={user?.id} onSubmit={handleSubmit} onAutosave={handleAutosave} onStrike={handleStrike} />
      {celebrationResult && (
        <CelebrationOverlay result={celebrationResult} onDone={handleFinishCelebration} />
      )}
      {showSessionExpired && (
        <div style={{ position:'fixed',inset:0,background:'rgba(10,10,25,.78)',display:'flex',alignItems:'center',justifyContent:'center',zIndex:500 }}>
          <div style={{ background:'#fff',borderRadius:20,padding:'2rem',maxWidth:420,width:'90%',boxShadow:'0 20px 60px rgba(0,0,0,.3)' }}>
            <div style={{ textAlign:'center', marginBottom:12, color:'#6366f1' }}><Lock size={40} aria-hidden /></div>
            <h3 style={{ margin:'0 0 8px', fontSize:19, fontWeight:800, textAlign:'center' }}>Session Expired</h3>
            <p style={{ color:'#4b5563', fontSize:13, textAlign:'center', margin:'0 0 16px', lineHeight:1.5 }}>
              Your login session expired, but <strong>all your selected answers are safely preserved</strong>. Please enter your password to re-authenticate and submit your test.
            </p>
            {reauthError && (
              <div style={{ background:'#fee2e2',color:'#991b1b',padding:'8px 12px',borderRadius:8,fontSize:12,marginBottom:12,fontWeight:600 }}>
                {reauthError}
              </div>
            )}
            <form onSubmit={handleReauth}>
              <div style={{ marginBottom:14 }}>
                <label style={{ display:'block',fontSize:12,fontWeight:700,color:'#374151',marginBottom:4 }}>Account Email</label>
                <input
                  type="email"
                  value={user?.email || ''}
                  disabled
                  style={{ width:'100%',padding:'9px 12px',borderRadius:8,border:'1px solid #d1d5db',background:'#f3f4f6',color:'#6b7280',fontSize:13,boxSizing:'border-box' }}
                />
              </div>
              <div style={{ marginBottom:18 }}>
                <label style={{ display:'block',fontSize:12,fontWeight:700,color:'#374151',marginBottom:4 }}>Password</label>
                <PasswordInput
                  placeholder="Enter your password"
                  value={reauthPassword}
                  onChange={e => setReauthPassword(e.target.value)}
                  required
                  autoFocus
                />
              </div>
              <button
                type="submit"
                className="btn-pri"
                style={{ width:'100%',padding:'11px',borderRadius:10,fontSize:14,fontWeight:700 }}
                disabled={reauthLoading}
              >
                {reauthLoading ? 'Verifying...' : 'Re-login & Continue'}
              </button>
            </form>
          </div>
        </div>
      )}
    </>
  )

  if (screen === 'results' && activeQuiz && currentResult) return (
    <Results
      quiz={{
        ...activeQuiz,
        questions: currentResult.questions || activeQuiz.questions,
        has_solution_pdf: currentResult.has_solution_pdf || activeQuiz.has_solution_pdf,
        solution_pdf_name: currentResult.solution_pdf_name || activeQuiz.solution_pdf_name
      }}
      result={currentResult}
      leaderboard={leaderboard}
      currentUserId={user?.id}
      currentUserName={user?.name}
      onOpenProgress={() => setScreen('progress')}
      onOpenSyllabus={() => setScreen('syllabus')}
      onOpenNotebook={() => setScreen('notebook')}
      onOpenPractice={() => setScreen('practice')}
      onBack={() => setScreen('home')}
      onHome={() => setScreen('home')}
    />
  )

  if (screen === 'history') return (
    <AttemptHistory
      attempts={attempts}
      onView={a => { setViewingAttempt(a); setScreen('historyDetail') }}
      onBack={() => setScreen('home')}
    />
  )

  if (screen === 'historyDetail' && viewingAttempt) return (
    <Results
      quiz={{
        id: viewingAttempt.quizId || viewingAttempt.quiz_id,
        title: viewingAttempt.quizTitle || viewingAttempt.quiz_title,
        questions: viewingAttempt.questions || [],
        has_solution_pdf: viewingAttempt.has_solution_pdf,
        solution_pdf_name: viewingAttempt.solution_pdf_name,
      }}
      result={{
        id: viewingAttempt.id,
        attempt_id: viewingAttempt.id,
        answers: viewingAttempt.answers,
        score: viewingAttempt.score,
        total_marks: viewingAttempt.total_marks,
        totalMarks: viewingAttempt.total_marks,
        accuracy: viewingAttempt.accuracy,
        correct_count: viewingAttempt.correct_count,
        incorrect_count: viewingAttempt.incorrect_count,
        skipped_count: viewingAttempt.skipped_count,
        marked_count: viewingAttempt.marked_count,
        attempted_count: viewingAttempt.attempted_count,
        rank: viewingAttempt.rank,
        total_participants: viewingAttempt.total_participants,
        auto: viewingAttempt.auto,
        sectionBreakdown: viewingAttempt.sectionBreakdown,
        totalTimeSpent: viewingAttempt.totalTimeSpent || viewingAttempt.time_taken_sec || 0,
        questionTimes: viewingAttempt.questionTimes || {},
        has_solution_pdf: viewingAttempt.has_solution_pdf,
        solution_pdf_name: viewingAttempt.solution_pdf_name,
        questions: viewingAttempt.questions || [],
      }}
      leaderboard={leaderboard}
      currentUserId={user?.id}
      currentUserName={user?.name}
      onOpenProgress={() => setScreen('progress')}
      onOpenSyllabus={() => setScreen('syllabus')}
      onOpenNotebook={() => setScreen('notebook')}
      onOpenPractice={() => setScreen('practice')}
      onBack={() => setScreen('history')}
      onHome={() => setScreen('home')}
    />
  )

  return null
}
