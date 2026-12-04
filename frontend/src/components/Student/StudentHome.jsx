import { useState } from 'react'
import { TrendingUp, NotebookPen, Crown, MessageSquare, Megaphone, History, Trophy, Clock, FileText, BarChart3, Play, Bell, Inbox, Target, Lock, CheckCircle2, CircleDot } from 'lucide-react'
import { usePublishedQuizzes } from '../../hooks/usePublishedQuizzes.js'
import { formatMinutes } from '../../services/utils.js'
import { categoryLabel } from '../../services/categories.js'
import { resumableSeconds } from '../../services/attemptStorage.js'
import InstallAppButton from '../Common/InstallAppButton.jsx'
import AccessBanner, { useBilling } from '../Billing/AccessBanner.jsx'
import TestPlannerCard from './TestPlannerCard.jsx'
import { StreakChip, useStreak } from '../Progress/Motivation.jsx'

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
  onSubscription,
  onFeedback,
  onAnalytics,
  onLogout,
  attempts = [],
  histCount = 0,
  onViewAttempt,
  unreadCount = 0,
  onOpenNotices
}) {
  const { quizzes, loading, error, reload } = usePublishedQuizzes()
  const [streak] = useStreak(Boolean(onNotebook))
  const [showCompleted, setShowCompleted] = useState(false)
  const [billing, , setBilling] = useBilling()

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

      return (
        <div
          key={quiz.id}
          style={{
            background: '#fff',
            borderRadius: 18,
            border: '1.5px solid #e2e8f0',
            overflow: 'hidden',
            transition: 'box-shadow .2s',
            boxShadow: '0 2px 8px rgba(0,0,0,0.02)'
          }}
          onMouseEnter={e => e.currentTarget.style.boxShadow = '0 8px 24px rgba(0,0,0,0.06)'}
          onMouseLeave={e => e.currentTarget.style.boxShadow = '0 2px 8px rgba(0,0,0,0.02)'}
        >
          <div style={{ padding: '1.3rem 1.5rem', display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
            <div style={{
              width: 52,
              height: 52,
              borderRadius: 15,
              background: availability.status === 'available' ? 'linear-gradient(135deg, #dcfce7, #bbf7d0)' : 'linear-gradient(135deg, #ede9fe, #ddd6fe)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: 24,
              color: availability.status === 'available' ? '#15803d' : '#6d28d9',
              flexShrink: 0
            }}>
              {availability.status === 'completed' ? <Trophy size={24} aria-hidden /> : availability.status === 'scheduled' ? <Clock size={24} aria-hidden /> : <FileText size={24} aria-hidden />}
            </div>

            <div style={{ flex: 1, minWidth: 0, flexBasis: 220 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 4 }}>
                <span style={{ fontWeight: 800, fontSize: 17, color: '#111827' }}>{quiz.title}</span>
                <span style={{ padding: '2px 8px', borderRadius: 20, background: quiz.category === 'jee_advanced' ? '#fdf2f8' : '#f1f5f9', color: quiz.category === 'jee_advanced' ? '#9d174d' : '#475569', fontSize: 11, fontWeight: 800 }}>
                  {categoryLabel(quiz.category)}
                </span>
                {quiz.is_free && (
                  <span style={{ padding: '2px 8px', borderRadius: 20, background: '#ecfdf5', color: '#047857', border: '1px solid #a7f3d0', fontSize: 11, fontWeight: 800 }}>
                    Free
                  </span>
                )}
                <span style={{
                  padding: '2px 9px',
                  borderRadius: 20,
                  background: availability.badgeBg,
                  color: availability.badgeColor,
                  border: `1px solid ${availability.badgeBorder}`,
                  fontSize: 11,
                  fontWeight: 800,
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 4
                }}>
                  {availability.label}
                </span>
              </div>

              {/* One compact line: "3 subjects · 6 sections · 75 questions · 180 min" */}
              <div style={{ fontSize: 12.5, color: '#475569', marginBottom: 3 }}>
                {[
                  subjectsCount > 1 && `${subjectsCount} subjects`,
                  secs.length > 1 && `${secs.length} sections`,
                  `${totalQ} questions`,
                  formatMinutes(mins),
                ].filter(Boolean).join(' · ')}
              </div>
              <div style={{ fontSize: 12, color: '#4f46e5', fontWeight: 600 }}>{availability.detail}</div>
            </div>

            {/* Right Action Button */}
            <div className="quiz-card-actions" style={{ display: 'flex', gap: 8, flexShrink: 0, alignItems: 'center', flexWrap: 'wrap' }}>
              {onAnalytics && (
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
    <div className="student-home" style={{ maxWidth: 740, margin: '0 auto', padding: '2rem 1.5rem' }}>
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 26, flexWrap: 'wrap', gap: 12 }}>
        <div>
          <h2 style={{ fontSize: 24, fontWeight: 900, margin: '0 0 4px', color: '#111827' }}>Your Tests</h2>
          <p style={{ fontSize: 14, color: '#6b7280', margin: 0 }}>Welcome back, <strong style={{ color: '#111827' }}>{user?.name}</strong>!</p>
          {streak && <div style={{ marginTop: 10 }}><StreakChip streak={streak} onClick={onNotebook} /></div>}
        </div>
        <div className="page-actions" style={{ display: 'flex', gap: 9, flexWrap: 'wrap' }}>
          {onProgress && (
            <button className="btn-pri" onClick={onProgress} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <TrendingUp size={16} aria-hidden /> My Progress
            </button>
          )}
          {onNotebook && (
            <button className="btn-sec" onClick={onNotebook} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <NotebookPen size={16} aria-hidden /> Mistake Notebook
            </button>
          )}
          <button className="btn-sec" onClick={onOpenNotices} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Megaphone size={16} aria-hidden /> Notices {unreadCount > 0 && <span style={{ background: '#ef4444', color: '#fff', fontSize: 10, fontWeight: 800, borderRadius: 10, padding: '1px 6px' }}>{unreadCount}</span>}
          </button>
          <button className="btn-sec" onClick={onHistory} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <History size={16} aria-hidden /> My Test History ({histCount || attempts.length})
          </button>
          {onSubscription && (
            <button className="btn-sec" onClick={onSubscription} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Crown size={16} aria-hidden /> Subscription
            </button>
          )}
          {onFeedback && (
            <button className="btn-sec" onClick={onFeedback} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <MessageSquare size={16} aria-hidden /> Requests &amp; Feedback
            </button>
          )}
          <InstallAppButton />
        </div>
      </div>

      {/* Notice Alert Banner (if unread notices exist) */}
      {unreadCount > 0 && (
        <div
          id="student-home-notice-banner"
          onClick={onOpenNotices}
          style={{
            marginBottom: 20,
            padding: '12px 18px',
            background: 'linear-gradient(135deg, #eef2ff, #ede9fe)',
            border: '1.5px solid #c7d2fe',
            borderRadius: 16,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            cursor: 'pointer',
            boxShadow: '0 2px 10px rgba(99, 102, 241, 0.08)',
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
        <div style={{ textAlign: 'center', color: '#9ca3af', padding: '3rem' }}>
          Loading active tests…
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
          <div style={{ display: 'grid', gap: 14 }}>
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
            <div style={{ display: 'grid', gap: 14, marginTop: 12 }}>
              {groups.completed.map(renderCard)}
            </div>
          )}
        </section>
      )}
      {onProgress && (histCount || attempts.length) > 0 && (
        <div
          onClick={onProgress}
          role="button"
          style={{ marginBottom: 20, padding: '14px 18px', borderRadius: 16, cursor: 'pointer', background: 'linear-gradient(135deg,#eef2ff,#f5f3ff)', border: '1px solid #c7d2fe', display: 'flex', alignItems: 'center', gap: 14 }}
        >
          <span style={{ color: '#4338ca', display: 'flex' }} aria-hidden><Target size={28} /></span>
          <div style={{ flex: 1 }}>
            <div style={{ fontWeight: 800, color: '#312e81', fontSize: 15 }}>See if you're improving</div>
            <div style={{ fontSize: 13, color: '#4f46e5' }}>Your score curve across {histCount || attempts.length} test{(histCount || attempts.length) !== 1 ? 's' : ''}, the chapters you keep getting wrong, and what to revise next.</div>
          </div>
          <span style={{ fontWeight: 800, color: '#4338ca' }}>→</span>
        </div>
      )}
    </div>
  )
}
