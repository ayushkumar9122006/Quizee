import { useState, useEffect } from 'react'
import { TrendingUp, NotebookPen, BookOpenCheck, Crown, MessageSquare, Megaphone, History, Trophy, Clock, FileText, BarChart3, Play, Bell, Inbox, Target, Lock, CheckCircle2, CircleDot, ListChecks, Timer, ArrowRight, PlayCircle, HelpCircle } from 'lucide-react'
import { usePublishedQuizzes } from '../../hooks/usePublishedQuizzes.js'
import { formatMinutes } from '../../services/utils.js'
import { categoryLabel } from '../../services/categories.js'
import { resumableSeconds } from '../../services/attemptStorage.js'
import InstallAppButton from '../Common/InstallAppButton.jsx'
import AccessBanner, { useBilling } from '../Billing/AccessBanner.jsx'
import TestPlannerCard from './TestPlannerCard.jsx'
import UrgentNotices from '../Notice/UrgentNotices.jsx'
import Tour, { tourSeen, markTourSeen } from '../Common/Tour.jsx'
import { DEMO_MINUTES, DEMO_QUESTIONS } from '../../services/demoTest.js'
import { StreakChip, useStreak } from '../Progress/Motivation.jsx'

function greeting() {
  const h = Number(new Date().toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', hour: 'numeric', hour12: false }))
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
}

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

export default function StudentHome({
  user,
  onTake,
  onHistory,
  onProgress,
  onNotebook,
  onSyllabus,
  onSubscription,
  onFeedback,
  onAnalytics,
  onLogout,
  attempts = [],
  histCount = 0,
  onViewAttempt,
  unreadCount = 0,
  onOpenNotices,
  onStartDemo
}) {
  const { quizzes, loading, error, reload } = usePublishedQuizzes()
  const [streak] = useStreak(Boolean(onNotebook))
  const [showCompleted, setShowCompleted] = useState(false)
  const [billing, , setBilling] = useBilling()
  // First visit: guided tour of the home page (once per student on this device; "How to use" shows it again)
  const [tour, setTour] = useState(false)
  useEffect(() => {
    if (!loading && user?.id && !tourSeen('home', user.id)) setTour(true)
  }, [loading, user?.id])
  const closeTour = (how) => {
    setTour(false)
    if (user?.id) markTourSeen('home', user.id)
    if (how === 'done' && histCount === 0 && onStartDemo) onStartDemo()
  }
  const firstName = (user?.name || '').split(' ')[0] || 'there'
  const tourSteps = [
    { target: null, title: `Welcome to QuiZee, ${firstName}!`, text: 'A quick tour of your home page: it takes under a minute. Use Next, or Skip if you know your way around.' },
    { target: '[data-tour="demo"]', title: 'Start with the demo test', text: 'A 6-minute practice test on the same screen as the real exam. It teaches the buttons and the question palette. Nothing is saved and there is no rank.' },
    { target: '.tcard', title: 'Your tests', text: 'Each card is a test. Tap Start Test, read the instructions, and the test opens full screen. A card with a lock needs a plan (see Subscription).' },
    { target: '[data-tour="progress"]', title: 'My Progress', text: 'After each test: your score curve, rank, weak chapters and where you lose the most marks. Full JEE Main, part syllabus, formula and JEE Advanced tests each have their own tab.' },
    { target: '[data-tour="syllabus"]', title: 'My Syllabus', text: 'Mark each chapter Done, Half done or Not started. Chapters you have not started yet are kept out of your weak chapters and mistakes, so a full-syllabus test is judged fairly.' },
    { target: '[data-tour="notebook"]', title: 'Mistake Notebook', text: 'Every wrong or skipped question is saved here with its solution, so you can practise it again.' },
    { target: '[data-tour="history"]', title: 'Test History', text: 'Your results, the solution of every question and the response sheet PDF of each test you wrote.' },
    { target: ['[data-tour="bell"]', '[data-tour="notices"]'], title: 'Notices', text: 'Updates from your teacher. Urgent notices also appear at the top of this page.' },
    { target: '[data-tour="sub"]', title: 'Subscription', text: 'Your free trial and plans. The free tests are marked "Free" on their cards.' },
    { target: '[data-tour="feedback"]', title: 'Requests & Feedback', text: 'Ask for a test, rate a test or report a problem. You will see the reply here.' },
    { target: '[data-tour="howto"]', title: 'See this tour again', text: histCount === 0 ? 'Tap "How to use" any time. Ready? Start the demo test now.' : 'Tap "How to use" any time to see this tour again.' },
  ]

  // Map of completed quiz IDs
  const completedMap = {}
  attempts.forEach(a => {
    const qid = a.quizId || a.quiz_id
    if (qid) completedMap[qid] = a
  })

  const getQuizAvailability = (quiz) => {
    const completedAttempt = completedMap[quiz.id]
    if (completedAttempt) {
      return {
        status: 'completed',
        label: <><CheckCircle2 size={12} aria-hidden /> Completed</>,
        badgeBg: '#d1fae5',
        badgeColor: '#059669',
        badgeBorder: '#a7f3d0',
        canStart: false,
        isCompleted: true,
        attempt: completedAttempt,
        detail: `Submitted on ${formatIST(completedAttempt.date || completedAttempt.submitted_at)}`
      }
    }

    const now = new Date()
    if (quiz.availability_start) {
      const start = new Date(quiz.availability_start)
      if (now < start) {
        return {
          status: 'scheduled',
          label: <><Clock size={12} aria-hidden /> Scheduled</>,
          badgeBg: '#fef3c7',
          badgeColor: '#b45309',
          badgeBorder: '#fde68a',
          canStart: false,
          detail: `Available From: ${formatIST(quiz.availability_start)}`
        }
      }
    }

    if (quiz.availability_end) {
      const end = new Date(quiz.availability_end)
      if (now > end) {
        return {
          status: 'closed',
          label: <><Lock size={12} aria-hidden /> Closed</>,
          badgeBg: '#fee2e2',
          badgeColor: '#dc2626',
          badgeBorder: '#fecaca',
          canStart: false,
          detail: `Test Ended: ${formatIST(quiz.availability_end)}`
        }
      }
    }

    return {
      status: 'available',
      label: <><CircleDot size={12} aria-hidden /> Available now</>,
      badgeBg: '#dcfce7',
      badgeColor: '#15803d',
      badgeBorder: '#86efac',
      canStart: true,
      detail: quiz.availability_end ? `Closes: ${formatIST(quiz.availability_end)}` : 'Open for attempts'
    }
  }

  // One card per test (same look for every group)
  const renderCard = ({ quiz, availability }) => {
      const totalQ = quiz.question_count ?? quiz.questions?.length ?? 0
      const mins = quiz.total_duration_minutes != null
        ? quiz.total_duration_minutes
        : totalQ * ((quiz.time_per_q_sec || quiz.timePerQ || 300) / 60)
      const secs = quiz.sections?.length ? quiz.sections.map(x => x.name) : [...new Set((quiz.questions || []).map(q => q.section || 'General'))]
      const subjectsCount = (quiz.subjects || []).length || new Set(secs.map(n => (n.match(/physics|chemistry|math/i) || [n])[0].toLowerCase())).size

      const isAdv = quiz.category === 'jee_advanced'
      const icTone = availability.status === 'available'
        ? { bg: '#ecfdf5', fg: '#059669' }
        : availability.status === 'completed' ? { bg: '#fffbeb', fg: '#d97706' } : { bg: '#eef2ff', fg: '#4f46e5' }

      return (
        <div key={quiz.id} className="tcard">
          <div className="tcard-body">
            <div className="tcard-ic" style={{ background: icTone.bg, color: icTone.fg }}>
              {availability.status === 'completed' ? <Trophy size={21} aria-hidden /> : availability.status === 'scheduled' ? <Clock size={21} aria-hidden /> : <FileText size={21} aria-hidden />}
            </div>

            <div style={{ flex: 1, minWidth: 0 }}>
              <h4 className="tcard-title">{quiz.title}</h4>
              <div className="tcard-chips">
                <span className="tcard-chip" style={{ background: isAdv ? '#fdf2f8' : '#f1f5f9', color: isAdv ? '#9d174d' : '#475569' }}>
                  {categoryLabel(quiz.category)}
                </span>
                {quiz.is_free && (
                  <span className="tcard-chip" style={{ background: '#ecfdf5', color: '#047857', borderColor: '#a7f3d0' }}>Free</span>
                )}
                <span className="tcard-chip" style={{ background: availability.badgeBg, color: availability.badgeColor, borderColor: availability.badgeBorder }}>
                  {availability.label}
                </span>
              </div>

              <div className="tcard-meta">
                <span><ListChecks size={14} aria-hidden /> {totalQ} questions</span>
                <span><Timer size={14} aria-hidden /> {formatMinutes(mins)}</span>
                {subjectsCount > 1 && <span>{subjectsCount} subjects</span>}
                {secs.length > 1 && <span>{secs.length} sections</span>}
              </div>
            </div>
          </div>

          <div className="tcard-foot">
            <span className="tcard-detail">{availability.detail}</span>
            <div className="quiz-card-actions" style={{ display: 'flex', gap: 8, flexShrink: 0, alignItems: 'center', flexWrap: 'wrap' }}>
              {onAnalytics && availability.isCompleted && (
                <button
                  className="btn-sec"
                  style={{ fontSize: 12, padding: '7px 12px' }}
                  onClick={() => onAnalytics(quiz)}
                >
                  <BarChart3 size={14} aria-hidden /> Analytics
                </button>
              )}

              {availability.isCompleted ? (
                <button
                  className="btn-sec"
                  style={{ fontSize: 13, padding: '8px 16px', color: '#059669', borderColor: '#86efac', background: '#ecfdf5', fontWeight: 800 }}
                  onClick={() => onViewAttempt ? onViewAttempt(availability.attempt) : onHistory()}
                >
                  View Result →
                </button>
              ) : availability.canStart ? (
                (() => {
                  const left = resumableSeconds(user?.id, quiz.id)
                  if (quiz.locked && !(left > 0 || quiz.in_progress)) return (
                    <button
                      className="btn-sec"
                      style={{ fontSize: 13, padding: '8px 16px', fontWeight: 800, color: '#6d28d9', borderColor: '#ddd6fe', background: '#f5f3ff', display: 'inline-flex', alignItems: 'center', gap: 6 }}
                      title="This test needs a plan. On the free trial you can write the free tests."
                      onClick={() => (onSubscription ? onSubscription() : onTake(quiz))}
                    >
                      <Lock size={14} aria-hidden /> Subscribe to unlock
                    </button>
                  )
                  return (left > 0 || quiz.in_progress) ? (
                    <button
                      className="btn-pri"
                      style={{ fontSize: 14, padding: '8px 20px', fontWeight: 800, background: 'linear-gradient(135deg,#f59e0b,#f97316)' }}
                      title="Continue where you left off. Your answers are saved."
                      onClick={() => onTake(quiz)}
                    >
                      <Play size={14} aria-hidden style={{ verticalAlign: '-2px' }} /> Resume Test{left > 0 ? ` · ${Math.floor(left / 60)}m left` : ''}
                    </button>
                  ) : (
                    <button
                      className="btn-pri"
                      style={{ fontSize: 14, padding: '8px 20px', fontWeight: 800 }}
                      onClick={() => onTake(quiz)}
                    >
                      Start Test →
                    </button>
                  )
                })()
              ) : availability.status === 'scheduled' ? (
                <button
                  className="btn-sec"
                  disabled
                  style={{ fontSize: 12, padding: '8px 14px', background: '#f8fafc', color: '#94a3b8', cursor: 'not-allowed' }}
                >
                  Available Soon
                </button>
              ) : (
                <button
                  className="btn-sec"
                  disabled
                  style={{ fontSize: 12, padding: '8px 14px', background: '#f8fafc', color: '#94a3b8', cursor: 'not-allowed' }}
                >
                  Test Closed
                </button>
              )}
            </div>
          </div>
        </div>
      )
  }

  // Group the tests so "Available now" is always at the top
  const groups = { available: [], scheduled: [], closed: [], completed: [] }
  quizzes.forEach(quiz => {
    const availability = getQuizAvailability(quiz)
    groups[availability.status]?.push({ quiz, availability })
  })
  groups.scheduled.sort((a, b) => new Date(a.quiz.availability_start || 0) - new Date(b.quiz.availability_start || 0))
  const resumable = groups.available
    .map(({ quiz }) => ({ quiz, left: resumableSeconds(user?.id, quiz.id) }))
    .filter(x => x.left > 0 || x.quiz.in_progress)

  return (
    <div className="student-home" style={{ maxWidth: 'var(--page-max)', margin: '0 auto', padding: '2rem 1.5rem' }}>
      {/* Header: greeting + streak */}
      <div className="home-hero">
        <div>
          <p className="home-eyebrow">{new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })}</p>
          <h2 className="home-title">{greeting()}, <em>{(user?.name || '').split(' ')[0] || 'there'}</em></h2>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          {streak && <StreakChip streak={streak} onClick={onNotebook} />}
          <button type="button" className="btn-sec home-howto" data-tour="howto" onClick={() => setTour(true)}>
            <HelpCircle size={15} aria-hidden /> How to use
          </button>
          <InstallAppButton />
        </div>
      </div>

      {/* Urgent notices: shown in full right here */}
      <UrgentNotices refreshKey={unreadCount} />

      {/* First-time students: a short practice test on the real exam screen */}
      {onStartDemo && histCount === 0 && (
        <div className="demo-card" data-tour="demo">
          <div className="demo-card-icon"><PlayCircle size={22} aria-hidden /></div>
          <div className="demo-card-text">
            <strong>New here? Try a {DEMO_MINUTES}-minute demo test</strong>
            <span>{DEMO_QUESTIONS.length} easy questions on the same screen as the real exam. Practice only: no rank, nothing saved.</span>
          </div>
          <button type="button" className="btn-pri" onClick={onStartDemo}>Start demo</button>
        </div>
      )}

      {/* Shortcuts */}
      <nav className="home-tiles" aria-label="Shortcuts">
        {[
          onProgress && { key: 'progress', primary: true, icon: <TrendingUp size={18} aria-hidden />, title: 'My Progress', desc: 'Score trend, weak chapters', onClick: onProgress },
          onNotebook && { key: 'notebook', icon: <NotebookPen size={18} aria-hidden />, tone: ['#fff7ed', '#ea580c'], title: 'Mistake Notebook', desc: 'Revise wrong questions', onClick: onNotebook },
          onSyllabus && { key: 'syllabus', icon: <BookOpenCheck size={18} aria-hidden />, tone: ['#ecfdf5', '#059669'], title: 'My Syllabus', desc: 'Chapters done / not started', onClick: onSyllabus },
          { key: 'history', icon: <History size={18} aria-hidden />, tone: ['#eef2ff', '#4f46e5'], title: `Test History${(histCount || attempts.length) ? ` (${histCount || attempts.length})` : ''}`, desc: 'Results and response sheets', onClick: onHistory },
          { key: 'notices', icon: <Megaphone size={18} aria-hidden />, tone: ['#f0f9ff', '#0284c7'], title: 'Notices', badge: unreadCount, desc: 'Updates from your teacher', onClick: onOpenNotices },
          onSubscription && { key: 'sub', icon: <Crown size={18} aria-hidden />, tone: ['#fefce8', '#ca8a04'], title: 'Subscription', desc: 'Plans and payments', onClick: onSubscription },
          onFeedback && { key: 'feedback', icon: <MessageSquare size={18} aria-hidden />, tone: ['#f0fdf4', '#16a34a'], title: 'Requests & Feedback', desc: 'Ask for a test, report a problem', onClick: onFeedback },
        ].filter(Boolean).map(t => (
          <button key={t.key} type="button" data-tour={t.key} className={`home-tile${t.primary ? ' primary' : ''}`} onClick={t.onClick}>
            <span className="home-tile-ic" style={t.tone ? { background: t.tone[0], color: t.tone[1] } : undefined}>{t.icon}</span>
            <span style={{ minWidth: 0 }}>
              <span className="home-tile-t">{t.title}{t.badge > 0 && <span className="home-tile-badge">{t.badge}</span>}</span>
              <span className="home-tile-d">{t.desc}</span>
            </span>
          </button>
        ))}
      </nav>

      <div className="home-section-head">
        <h3 style={{ fontSize: 19, fontWeight: 700, margin: 0, color: '#0f172a' }}>Your Tests</h3>
        {onStartDemo && histCount > 0 && (
          <button type="button" data-tour="demo" className="btn-ghost demo-link" onClick={onStartDemo}>
            <PlayCircle size={14} aria-hidden /> Try the demo test
          </button>
        )}
      </div>

      {/* Notice Alert Banner (if unread notices exist) */}
      {unreadCount > 0 && (
        <div
          id="student-home-notice-banner"
          onClick={onOpenNotices}
          style={{
            marginBottom: 20,
            padding: '12px 18px',
            background: '#fff',
            border: '1px solid #c7d2fe',
            borderRadius: 16,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            cursor: 'pointer',
            boxShadow: '0 1px 2px rgba(15,23,42,.04), 0 0 0 4px rgba(99,102,241,.06)',
            transition: 'transform 0.15s ease'
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <div style={{ width: 36, height: 36, borderRadius: 10, background: '#6366f1', color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18 }}>
              <Bell size={18} aria-hidden />
            </div>
            <div>
              <strong style={{ color: '#312e81', fontSize: 14 }}>
                {unreadCount === 1 ? '1 new announcement available' : `${unreadCount} new announcements available`}
              </strong>
              <p style={{ margin: 0, fontSize: 12.5, color: '#4f46e5' }}>
                Click to open Notice Board and view important updates
              </p>
            </div>
          </div>
          <span style={{
            fontSize: 12,
            fontWeight: 800,
            background: '#6366f1',
            color: '#fff',
            padding: '5px 12px',
            borderRadius: 20
          }}>
            View Notices →
          </span>
        </div>
      )}

      {loading && (
        <div className="card-grid" aria-busy="true" aria-label="Loading active tests…">
          {[0, 1].map(i => (
            <div key={i} className="skel-card">
              <div className="skel" style={{ width: 44, height: 44, borderRadius: 12, flexShrink: 0 }} />
              <div style={{ flex: 1, display: 'grid', gap: 9 }}>
                <div className="skel" style={{ height: 16, width: '60%' }} />
                <div className="skel" style={{ height: 12, width: '35%' }} />
                <div className="skel" style={{ height: 12, width: '80%' }} />
              </div>
            </div>
          ))}
        </div>
      )}

      {error && (
        <div style={{ padding: '12px 16px', background: '#fef2f2', border: '1px solid #fca5a5', borderRadius: 12, fontSize: 14, color: '#dc2626', marginBottom: 18 }}>
          ⚠ {error} — <button onClick={reload} style={{ background: 'none', border: 'none', color: '#dc2626', textDecoration: 'underline', cursor: 'pointer', fontWeight: 700 }}>Retry</button>
        </div>
      )}

      {!loading && quizzes.length === 0 && !error && (
        <div style={{ textAlign: 'center', padding: '4rem 2rem', background: '#fff', borderRadius: 20, border: '1.5px dashed #e2e8f0' }}>
          <div style={{ marginBottom: 14, color: '#94a3b8' }}><Inbox size={48} aria-hidden /></div>
          <p style={{ fontWeight: 800, fontSize: 17, margin: '0 0 6px', color: '#111827' }}>No tests available right now</p>
          <p style={{ color: '#9ca3af', fontSize: 14 }}>Your instructor has not scheduled any quizzes at this time.</p>
        </div>
      )}

      <TestPlannerCard />

      <AccessBanner status={billing} onChange={setBilling} />

      {/* Resume banner: an unfinished test always comes first */}
      {resumable.length > 0 && (
        <div
          role="button"
          onClick={() => onTake(resumable[0].quiz)}
          style={{ marginBottom: 18, padding: '14px 18px', borderRadius: 16, cursor: 'pointer', background: 'linear-gradient(135deg,#fff7ed,#ffedd5)', border: '1.5px solid #fdba74', display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}
        >
          <span style={{ fontSize: 26 }} aria-hidden>⏳</span>
          <div style={{ flex: 1, minWidth: 180 }}>
            <div style={{ fontWeight: 800, color: '#9a3412', fontSize: 15 }}>You have a test in progress</div>
            <div style={{ fontSize: 13, color: '#c2410c' }}>
              {resumable[0].quiz.title}{resumable[0].left > 0 ? ` · about ${Math.floor(resumable[0].left / 60)} min left` : ''}. Your answers are saved and the timer is still running.
            </div>
          </div>
          <button className="btn-pri" style={{ fontWeight: 800, background: 'linear-gradient(135deg,#f59e0b,#f97316)', whiteSpace: 'nowrap' }} onClick={e => { e.stopPropagation(); onTake(resumable[0].quiz) }}>
            <Play size={14} aria-hidden style={{ verticalAlign: '-2px' }} /> Resume Test
          </button>
        </div>
      )}

      {/* Tests: available now → upcoming → completed (collapsed) */}
      {[['available', 'Available now'], ['scheduled', 'Upcoming'], ['closed', 'Closed']].map(([key, title]) => groups[key].length > 0 && (
        <section key={key} style={{ marginBottom: 22 }}>
          <h3 className="home-group-title">{title} <span>({groups[key].length})</span></h3>
          <div className="card-grid">
            {groups[key].map(renderCard)}
          </div>
        </section>
      ))}

      {groups.completed.length > 0 && (
        <section style={{ marginBottom: 22 }}>
          <button type="button" className="home-group-toggle" onClick={() => setShowCompleted(v => !v)} aria-expanded={showCompleted}>
            <span>{showCompleted ? '▾' : '▸'} Completed tests ({groups.completed.length})</span>
          </button>
          {showCompleted && (
            <div className="card-grid" style={{ marginTop: 12 }}>
              {groups.completed.map(renderCard)}
            </div>
          )}
        </section>
      )}
      {onProgress && (histCount || attempts.length) > 0 && (
        <div onClick={onProgress} role="button" className="insight-banner">
          <span style={{ width: 42, height: 42, borderRadius: 12, background: 'rgba(255,255,255,.14)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }} aria-hidden><Target size={22} /></span>
          <div style={{ flex: 1 }}>
            <div style={{ fontWeight: 700, fontSize: 15.5, letterSpacing: '-.01em' }}>See if you're improving</div>
            <div style={{ fontSize: 13, color: 'rgba(255,255,255,.8)' }}>Your score curve across {histCount || attempts.length} test{(histCount || attempts.length) !== 1 ? 's' : ''}, the chapters you keep getting wrong, and what to revise next.</div>
          </div>
          <ArrowRight size={18} aria-hidden />
        </div>
      )}
      {tour && <Tour steps={tourSteps} onClose={closeTour} startLabel={histCount === 0 && onStartDemo ? 'Start demo test' : null} />}
    </div>
  )
}
