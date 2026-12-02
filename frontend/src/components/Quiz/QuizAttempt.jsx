import { useState, useEffect, useRef, useCallback } from 'react'
import { Hash, ListChecks, ArrowLeftRight, CircleDot, FileText, Bookmark, BookmarkCheck, AlertTriangle, Table2, Eraser, ClipboardCheck, Maximize, Siren } from 'lucide-react'
import CircularTimer from '../Common/CircularTimer.jsx'
import Palette       from './Palette.jsx'
import Lightbox      from '../Common/Lightbox.jsx'
import { formatTime } from '../../services/utils.js'
import { attemptKey, readAttempt, writeAttempt, clearAttempt } from '../../services/attemptStorage.js'
import { restoreSavedAnswers } from '../../services/answerPayload.js'
import { fullscreenSupported, isFullscreen, enterFullscreen, exitFullscreen } from '../../services/fullscreen.js'
import { diag, diagOn, readDiag, clearDiag } from '../../services/diag.js'
import { keepScreenOn, watchScreenLock, lockDetectionState, requestLockDetection } from '../../services/screenGuard.js'

// Leaving the test for less than this is ignored (notifications, the OS taking focus)
const AWAY_GRACE_MS = 2000

const LABELS = ['A','B','C','D','E','F']

export default function QuizAttempt({ quiz, userName, userId = null, onSubmit, onAutosave = null, onStrike = null }) {
  const questions = quiz.questions || []
  const perQ      = Math.max(1, Math.round(Number(quiz.timePerQ) || 300))
  const totalTime = Math.max(1, Math.round(quiz.effectiveDurationSec || (questions.length * perQ)))

  // Saved per student + quiz so an accidental navigation / refresh resumes exactly here
  const storageDeadlineKey    = attemptKey(userId, quiz.id, 'deadline')
  const storageAnswersKey     = attemptKey(userId, quiz.id, 'answers')
  const storageTabSwitchesKey = attemptKey(userId, quiz.id, 'tab_switches')

  const getTargetDeadlineMs = () => {
    if (quiz.effectiveDeadline) {
      const ms = new Date(quiz.effectiveDeadline).getTime()
      try { localStorage.setItem(storageDeadlineKey, String(ms)) } catch {}
      return ms
    }
    try {
      const saved = localStorage.getItem(storageDeadlineKey)
      if (saved && !isNaN(Number(saved))) {
        return Number(saved)
      }
    } catch {}
    const calculated = Date.now() + totalTime * 1000
    try { localStorage.setItem(storageDeadlineKey, String(calculated)) } catch {}
    return calculated
  }

  const deadlineMsRef = useRef(null)
  if (deadlineMsRef.current === null) deadlineMsRef.current = getTargetDeadlineMs()

  const getInitialTotLeft = () => {
    const diffSec = Math.max(0, Math.ceil((deadlineMsRef.current - Date.now()) / 1000))
    return diffSec > 0 ? diffSec : totalTime
  }

  // Answers saved on the server (autosave) — used when this device has nothing, e.g. resuming on a new device
  const serverCopy = useRef(null)
  if (serverCopy.current === null) serverCopy.current = restoreSavedAnswers(questions, quiz.savedAnswers || [])
  const [answers,  setAnswers]  = useState(() => {
    try {
      const raw = localStorage.getItem(storageAnswersKey) || sessionStorage.getItem(storageAnswersKey)
      const local = raw ? JSON.parse(raw) : {}
      return Object.keys(local).length ? local : serverCopy.current.answers
    } catch { return serverCopy.current.answers }
  })
  const [cur,      setCur]      = useState(() => {
    const c = Number(readAttempt(userId, quiz.id, 'cur', 0))
    return Number.isInteger(c) && c >= 0 && c < questions.length ? c : 0
  })
  const [qTime,    setQTime]    = useState(perQ)
  const [totLeft,  setTotLeft]  = useState(getInitialTotLeft)
  const [confirm,  setConfirm]  = useState(false)
  const [marked,   setMarked]   = useState(() => {
    const local = readAttempt(userId, quiz.id, 'marked', null)
    return local ? new Set(local) : new Set(serverCopy.current.marked)
  })
  const [palette,  setPalette]  = useState(false)
  const [lightbox, setLightbox] = useState(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitError,  setSubmitError]  = useState(null)
  const [numErrors,    setNumErrors]    = useState({})

  // ── Tab Switch / Strike Monitoring (3 violations max) ──
  // Highest of this device's count and the server's count, so a refresh or a new device can't reset it
  const [tabSwitchCount, setTabSwitchCount] = useState(() => {
    const server = Math.min(3, Math.max(0, Number(quiz.savedTabSwitches) || 0))
    try {
      const saved = localStorage.getItem(storageTabSwitchesKey)
      return Math.max(server, saved ? Math.min(3, Math.max(0, parseInt(saved, 10) || 0)) : 0)
    } catch { return server }
  })
  const [tabWarningModal, setTabWarningModal] = useState(null)

  const [qTimes,   setQTimes]   = useState(() => readAttempt(userId, quiz.id, 'qtimes', null) || serverCopy.current.qTimes || {})
  const [totalSpent, setTotalSpent] = useState(() => Number(readAttempt(userId, quiz.id, 'spent', 0)) || 0)
  const [lastVisitedPerSec, setLastVisitedPerSec] = useState({})

  const answersRef          = useRef(answers)
  const markedRef           = useRef(marked)
  const qTimesRef           = useRef(qTimes)
  const totalSpentRef       = useRef(totalSpent)
  const curRef              = useRef(cur)
  const isSubmittingRef     = useRef(false)
  const submittedRef        = useRef(false)
  const tabSwitchCountRef   = useRef(tabSwitchCount)
  const lastViolationTimeRef = useRef(0)
  const isMountedRef        = useRef(false)

  useEffect(() => {
    answersRef.current = answers
    try {
      localStorage.setItem(storageAnswersKey, JSON.stringify(answers))
      sessionStorage.setItem(storageAnswersKey, JSON.stringify(answers))
    } catch {}
  }, [answers, storageAnswersKey])

  useEffect(() => {
    tabSwitchCountRef.current = tabSwitchCount
    try {
      localStorage.setItem(storageTabSwitchesKey, String(tabSwitchCount))
    } catch {}
  }, [tabSwitchCount, storageTabSwitchesKey])

  // Send the strike count to the server; retried with autosave / when back online if it fails
  const strikesSyncedRef = useRef(Math.min(3, Math.max(0, Number(quiz.savedTabSwitches) || 0)))
  const syncStrikes = useCallback(async () => {
    if (!onStrike) return
    const count = tabSwitchCountRef.current
    if (count <= strikesSyncedRef.current) return
    try {
      await onStrike(count)
      strikesSyncedRef.current = Math.max(strikesSyncedRef.current, count)
    } catch {}
  }, [onStrike])
  useEffect(() => { if (tabSwitchCount > 0) syncStrikes() }, [tabSwitchCount, syncStrikes])

  // ── Keep the screen on for the whole test (Wake Lock, or a silent video where that is refused) ──
  const [screenMode, setScreenMode] = useState('')   // 'wakelock' | 'video' | 'none'
  const stopScreenOnRef = useRef(null)
  const releaseWakeLock = useCallback(() => {
    const stop = stopScreenOnRef.current
    stopScreenOnRef.current = null
    if (stop) stop()
  }, [])
  useEffect(() => {
    stopScreenOnRef.current = keepScreenOn(m => { setScreenMode(m); diag('screen-on', { mode: m }) })
    return () => releaseWakeLock()
  }, [releaseWakeLock])

  // Prevent false-positive tab switches during initial component mount/hydration
  useEffect(() => {
    const timer = setTimeout(() => {
      isMountedRef.current = true
    }, 1000)
    return () => clearTimeout(timer)
  }, [])

  useEffect(() => { markedRef.current  = marked; if (!submittedRef.current) writeAttempt(userId, quiz.id, 'marked', [...marked]) }, [marked]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { qTimesRef.current  = qTimes; if (!submittedRef.current) writeAttempt(userId, quiz.id, 'qtimes', qTimes) }, [qTimes]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { totalSpentRef.current = totalSpent; if (!submittedRef.current && totalSpent % 5 === 0) writeAttempt(userId, quiz.id, 'spent', totalSpent) }, [totalSpent]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { curRef.current = cur; if (!submittedRef.current) writeAttempt(userId, quiz.id, 'cur', cur) }, [cur]) // eslint-disable-line react-hooks/exhaustive-deps

  // Warn before closing / refreshing the tab mid-test (answers are kept either way)
  useEffect(() => {
    const onBeforeUnload = e => {
      if (submittedRef.current) return
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [])

  // ── Server autosave: every 30 s when something changed, when the tab is hidden,
  //    and as soon as the connection comes back. Failures keep the device copy.
  const [saveState, setSaveState] = useState({ status: 'idle', at: null }) // idle | saving | saved | offline
  const dirtyRef = useRef(false)
  const savingRef = useRef(false)
  const firstRenderRef = useRef(true)
  useEffect(() => {
    if (firstRenderRef.current) { firstRenderRef.current = false; return }
    dirtyRef.current = true
  }, [answers, marked])
  const saveNow = useCallback(async (force = false) => {
    if (!onAutosave || submittedRef.current || isSubmittingRef.current || savingRef.current) return
    if (!force && !dirtyRef.current) return
    if (typeof navigator !== 'undefined' && navigator.onLine === false) { setSaveState(s => ({ ...s, status: 'offline' })); return }
    savingRef.current = true
    dirtyRef.current = false
    setSaveState(s => ({ ...s, status: 'saving' }))
    syncStrikes()
    try {
      await onAutosave(answersRef.current, markedRef.current, qTimesRef.current, totalSpentRef.current)
      setSaveState({ status: 'saved', at: new Date() })
    } catch (e) {
      dirtyRef.current = true
      const st = e?.response?.status
      setSaveState(s => ({ ...s, status: st === 409 ? 'closed' : 'offline' }))
    } finally {
      savingRef.current = false
    }
  }, [onAutosave, syncStrikes])
  useEffect(() => {
    const t = setInterval(() => saveNow(false), 30000)
    const onHidden = () => { if (document.visibilityState === 'hidden') saveNow(false) }
    const onOnline = () => saveNow(true)
    const onOffline = () => setSaveState(s => ({ ...s, status: 'offline' }))
    document.addEventListener('visibilitychange', onHidden)
    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    return () => {
      clearInterval(t)
      document.removeEventListener('visibilitychange', onHidden)
      window.removeEventListener('online', onOnline)
      window.removeEventListener('offline', onOffline)
    }
  }, [saveNow])

  // Track last visited question index per section
  useEffect(() => {
    if (questions[cur]) {
      const sec = questions[cur].section || 'General'
      setLastVisitedPerSec(prev => ({ ...prev, [sec]: cur }))
    }
  }, [cur, questions])

  const doSubmit = useCallback(
    async (auto = false) => {
      // Submission mutex: prevents double, triple, and race condition submits
      if (isSubmittingRef.current || submittedRef.current) return

      // Validate numerical inputs before submitting
      if (!auto) {
        for (let i = 0; i < questions.length; i++) {
          const qi = questions[i]
          if (qi.question_type === 'numerical' && answersRef.current[i] !== undefined && answersRef.current[i] !== null && String(answersRef.current[i]).trim() !== '') {
            const valStr = String(answersRef.current[i]).trim()
            if (/[^0-9.\-+]/.test(valStr) || valStr.split('.').length > 2 || (valStr.split('.').length === 2 && valStr.split('.')[1].length > 2)) {
              setCur(i)
              setNumErrors(prev => ({
                ...prev,
                [i]: 'Please enter a value with at most 2 decimal places.',
              }))
              alert(`Question ${i + 1} has an invalid numerical answer: Please enter a value with at most 2 decimal places.`)
              return
            }
          }
        }
      }

      isSubmittingRef.current = true
      setIsSubmitting(true)
      setSubmitError(null)

      try {
        await onSubmit(
          answersRef.current,
          auto,
          markedRef.current,
          qTimesRef.current,
          totalSpentRef.current
        )
        // Mark as submitted and clean up storage only after confirmed success
        submittedRef.current = true
        releaseWakeLock()
        clearAttempt(userId, quiz.id)
        exitFullscreen()
        try {
          localStorage.removeItem(storageDeadlineKey)
          localStorage.removeItem(storageAnswersKey)
          sessionStorage.removeItem(storageAnswersKey)
          localStorage.removeItem(storageTabSwitchesKey)
        } catch {}
      } catch (err) {
        console.error('Quiz submission failed:', err)
        // CRITICAL DATA INTEGRITY:
        // Do NOT delete localStorage or React answers!
        // Release the mutex so the student can retry.
        isSubmittingRef.current = false
        setIsSubmitting(false)
        const msg = err?.response?.data?.detail || err?.message || 'Submission failed. Your answers are safely preserved. Click to retry.'
        setSubmitError(msg)
      }
    },
    [onSubmit, storageDeadlineKey, storageAnswersKey, storageTabSwitchesKey, releaseWakeLock]
  )

  // ── Centralized Tab-Switch Violation Handler ──
  const handleTabViolation = useCallback((reason = 'tab') => {
    if (!isMountedRef.current) return
    if (isSubmittingRef.current || submittedRef.current) return
    const now = Date.now()
    // Deduplicate rapid/overlapping events (blur + visibilitychange) within 1.5s
    if (now - lastViolationTimeRef.current < 1500) return
    lastViolationTimeRef.current = now

    const curCount = tabSwitchCountRef.current
    if (curCount >= 3) return

    const nextCount = curCount + 1
    diag('strike', { count: nextCount, reason })
    tabSwitchCountRef.current = nextCount
    setTabSwitchCount(nextCount)
    try {
      localStorage.setItem(storageTabSwitchesKey, String(nextCount))
    } catch {}

    if (nextCount === 1) {
      setTabWarningModal({ count: 1, reason })
    } else if (nextCount === 2) {
      setTabWarningModal({ count: 2, reason })
    } else if (nextCount >= 3) {
      setTabWarningModal({ count: 3, reason })
      // Auto-submit immediately using existing safe submission pipeline
      doSubmit(true)
    }
  }, [doSubmit, storageTabSwitchesKey])

  // ── Leaving the test (fair rule) ──
  // A strike is counted only when the student is away for 2 s or more AND the
  // screen was not simply turned off / locked. Leaving fullscreen on its own
  // (Esc / back button) is also a strike, unless it happened because the page
  // was hidden (that is the same "away" event, judged by the rule above).
  //
  // "Screen off" signals (websites can't see the power button directly):
  //  - the page was fullscreen and is STILL fullscreen when the student is back
  //    (Android drops fullscreen when another app is opened, not when the screen goes off)
  //  - Idle Detection reported a locked screen (Chrome, after "Allow")
  const awayStartRef  = useRef(0)      // when the page was hidden (0 = visible)
  const lastLockAtRef = useRef(0)      // last time the screen locked (Idle Detection)
  const lastHiddenAtRef = useRef(0)
  const permPromptAtRef = useRef(0)    // Chrome may leave fullscreen to show the permission prompt
  const lastFsExitAtRef = useRef(0)    // last time fullscreen was dropped
  const awayFsRef = useRef(false)      // page was fullscreen when it was hidden

  // Lock detection permission can also be given here (a resumed test skips the instructions screen)
  const [lockPerm, setLockPerm] = useState('unsupported')
  const [lockWatchKey, setLockWatchKey] = useState(0)
  useEffect(() => { lockDetectionState().then(setLockPerm) }, [])
  const allowLockDetection = () => {
    permPromptAtRef.current = Date.now()
    requestLockDetection().then(r => {
      setLockPerm(r === 'granted' ? 'granted' : 'denied')
      if (r === 'granted') setLockWatchKey(k => k + 1)
      returnToFullscreen()
    })
  }
  const fsMode = fullscreenSupported()
  const [inFs, setInFs] = useState(() => isFullscreen())
  const wasFsRef = useRef(isFullscreen())

  useEffect(() => {
    let stop = () => {}
    let alive = true
    watchScreenLock(() => { lastLockAtRef.current = Date.now() }, (screen, user) => diag('idle', { screen, user })).then(fn => { if (alive) stop = fn; else fn() })
    return () => { alive = false; stop() }
  }, [lockWatchKey])

  useEffect(() => {
    let judgeTimer = null
    const onVisibilityChange = () => {
      diag('visibility', { state: document.visibilityState, fs: isFullscreen(), focus: document.hasFocus() })
      if (document.visibilityState === 'hidden') {
        if (!awayStartRef.current) {
          awayStartRef.current = Date.now()
          // fullscreen may already have been dropped a moment before "hidden"
          awayFsRef.current = isFullscreen() || (wasFsRef.current && Date.now() - lastFsExitAtRef.current > 1500)
        }
        lastHiddenAtRef.current = Date.now()
        return
      }
      const start = awayStartRef.current
      awayStartRef.current = 0
      if (!start) return
      const awayMs = Date.now() - start
      if (awayMs < AWAY_GRACE_MS) { diag('verdict', { awayMs, result: 'ignored (< 2 s)' }); return }
      const wasFs = awayFsRef.current
      // Wait a moment: the "screen locked" signal can arrive just after the page is shown again
      clearTimeout(judgeTimer)
      judgeTimer = setTimeout(() => {
        const lockedWhileAway = lastLockAtRef.current >= start - 3000
        const fsDroppedWhileAway = lastFsExitAtRef.current >= start - 1500
        const screenOff = wasFs && !fsDroppedWhileAway && isFullscreen()
        const strike = !lockedWhileAway && !screenOff
        diag('verdict', { awayMs, wasFs, fsDroppedWhileAway, fsNow: isFullscreen(), locked: lockedWhileAway, result: strike ? 'STRIKE' : 'no strike (screen off)' })
        if (strike) handleTabViolation('tab')
      }, 2500)
    }
    const onBlur = () => diag('blur', { vis: document.visibilityState })
    const onFocus = () => diag('focus', { vis: document.visibilityState })
    const onPageHide = () => diag('pagehide')
    const onFreeze = () => diag('freeze')
    const onResume = () => diag('resume')
    document.addEventListener('visibilitychange', onVisibilityChange)
    window.addEventListener('blur', onBlur)
    window.addEventListener('focus', onFocus)
    window.addEventListener('pagehide', onPageHide)
    document.addEventListener('freeze', onFreeze)
    document.addEventListener('resume', onResume)
    return () => {
      clearTimeout(judgeTimer)
      document.removeEventListener('visibilitychange', onVisibilityChange)
      window.removeEventListener('blur', onBlur)
      window.removeEventListener('focus', onFocus)
      window.removeEventListener('pagehide', onPageHide)
      document.removeEventListener('freeze', onFreeze)
      document.removeEventListener('resume', onResume)
    }
  }, [handleTabViolation])

  // ── Fullscreen test mode: leaving fullscreen while staying on the page counts as a strike ──
  useEffect(() => {
    if (!fsMode) return
    let fsTimer = null
    const onChange = () => {
      const now = isFullscreen()
      setInFs(now)
      diag('fullscreen', { on: now, vis: document.visibilityState })
      if (!now && wasFsRef.current) lastFsExitAtRef.current = Date.now()
      if (!now && wasFsRef.current && !submittedRef.current && !isSubmittingRef.current) {
        // Phones drop fullscreen when the screen locks or another app opens: judge that as "away", not here
        clearTimeout(fsTimer)
        fsTimer = setTimeout(() => {
          const hiddenRecently = document.visibilityState === 'hidden' || Date.now() - lastHiddenAtRef.current < 4000
          const lockedRecently = Date.now() - lastLockAtRef.current < 4000
          const permissionPrompt = Date.now() - permPromptAtRef.current < 8000
          if (!hiddenRecently && !lockedRecently && !permissionPrompt && !isFullscreen()) handleTabViolation('fullscreen')
        }, 1500)
      }
      wasFsRef.current = now
    }
    document.addEventListener('fullscreenchange', onChange)
    document.addEventListener('webkitfullscreenchange', onChange)
    return () => {
      clearTimeout(fsTimer)
      document.removeEventListener('fullscreenchange', onChange)
      document.removeEventListener('webkitfullscreenchange', onChange)
    }
  }, [fsMode, handleTabViolation])
  const returnToFullscreen = () => { if (fsMode) enterFullscreen() }

  // Opened (resumed) with the strike limit already reached: submit straight away
  useEffect(() => {
    if (tabSwitchCountRef.current >= 3 && !submittedRef.current) {
      setTabWarningModal({ count: 3, reason: 'tab' })
      doSubmit(true)
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // A forced auto-submit (strike limit) that failed, e.g. the network was still waking up
  // after the screen came on: keep retrying by itself every 5 s and when back online
  const forcedSubmit = Boolean(tabWarningModal && tabWarningModal.count >= 3)
  useEffect(() => {
    if (!forcedSubmit || !submitError) return
    const retry = () => { if (!submittedRef.current) doSubmit(true) }
    const t = setTimeout(retry, 5000)
    window.addEventListener('online', retry)
    return () => { clearTimeout(t); window.removeEventListener('online', retry) }
  }, [forcedSubmit, submitError, doSubmit])

  useEffect(() => {
    const t = setInterval(() => {
      if (submittedRef.current) return
      // Track per-question time
      setQTimes(prev => {
        const c = curRef.current
        return { ...prev, [c]: (prev[c] || 0) + 1 }
      })
      setTotalSpent(s => s + 1)

      setQTime(v => {
        const curSec = Math.max(0, Math.round(v))
        if (curRef.current >= questions.length - 1) {
          // On last question: timer counts down without looping and NEVER submits the quiz
          return Math.max(0, curSec - 1)
        }
        if (curSec <= 1) {
          setCur(c => {
            if (c + 1 >= questions.length) { return c }
            return c + 1
          })
          return perQ
        }
        return Math.max(0, curSec - 1)
      })

      // Authoritative overall remaining time against absolute deadline
      const curRemaining = Math.max(0, Math.ceil((deadlineMsRef.current - Date.now()) / 1000))
      setTotLeft(curRemaining)
      if (curRemaining <= 0) {
        doSubmit(true)
      }
    }, 1000)
    return () => clearInterval(t)
  }, [questions.length, perQ, doSubmit])

  useEffect(() => setQTime(perQ), [cur, perQ])

  const isQuestionAnswered = (targetQ, ans) => {
    if (ans === undefined || ans === null) return false
    if (targetQ?.question_type === 'numerical') return typeof ans === 'string' ? ans.trim() !== '' : true
    if (targetQ?.question_type === 'multi_correct') return Array.isArray(ans) ? ans.length > 0 : Boolean(ans)
    return true
  }

  const q        = questions[cur] || {}
  const done     = questions.filter((item, idx) => isQuestionAnswered(item, answers[idx])).length
  const totPct   = (totLeft / totalTime) * 100
  const qPct     = (qTime   / perQ)      * 100
  const isMrk    = marked.has(cur)

  // ── Sections metadata for top navigation bar ─────────────────────────────
  const sectionsMap = {}
  questions.forEach((item, idx) => {
    const s = item.section || 'General'
    if (!sectionsMap[s]) {
      sectionsMap[s] = []
    }
    sectionsMap[s].push({ ...item, globalIndex: idx })
  })

  const sectionsList = Object.entries(sectionsMap).map(([name, qs]) => ({
    name,
    questions: qs,
    firstIndex: qs[0].globalIndex,
    totalCount: qs.length,
    answeredCount: qs.filter(x => isQuestionAnswered(x, answers[x.globalIndex])).length,
  }))

  const curSecName = q.section || 'General'
  const curSecQuestions = sectionsMap[curSecName] || []
  const localQIndex = curSecQuestions.findIndex(x => x.globalIndex === cur) + 1
  const totalInSec = curSecQuestions.length

  const handleSectionSwitch = (secName) => {
    const targetIdx = lastVisitedPerSec[secName] !== undefined
      ? lastVisitedPerSec[secName]
      : (sectionsMap[secName]?.[0]?.globalIndex ?? 0)
    setCur(targetIdx)
  }

  const isMulti = q.question_type === 'multi_correct'
  const isNumerical = q.question_type === 'numerical'
  const isMatch = Boolean(
    q.question_type === 'match_column' ||
    q.text?.toLowerCase().includes('match the column') ||
    q.text?.toLowerCase().includes('match each')
  )

  const toggleMark = () =>
    setMarked(m => { const n = new Set(m); n.has(cur) ? n.delete(cur) : n.add(cur); return n })

  const clearResponse = () => {
    setNumErrors(prev => {
      const next = { ...prev }
      delete next[cur]
      return next
    })
    setAnswers(prev => {
      const next = { ...prev }
      delete next[cur]
      return next
    })
  }

  const handleNumericalInput = (e) => {
    const val = e.target.value
    if (val === '') {
      setNumErrors(prev => {
        const next = { ...prev }
        delete next[cur]
        return next
      })
      setAnswers(prev => {
        const next = { ...prev }
        delete next[cur]
        return next
      })
      return
    }

    // Check invalid non-numeric characters
    if (/[^0-9.\-+]/.test(val)) {
      setNumErrors(prev => ({
        ...prev,
        [cur]: 'Please enter a valid numeric value without units or letters.',
      }))
      setAnswers(prev => ({ ...prev, [cur]: val }))
      return
    }

    // Check decimal points
    const parts = val.split('.')
    if (parts.length > 2) {
      setNumErrors(prev => ({
        ...prev,
        [cur]: 'Multiple decimal points are not allowed.',
      }))
      setAnswers(prev => ({ ...prev, [cur]: val }))
      return
    }

    if (parts.length === 2 && parts[1].length > 2) {
      setNumErrors(prev => ({
        ...prev,
        [cur]: 'Please enter a value with at most 2 decimal places.',
      }))
      setAnswers(prev => ({ ...prev, [cur]: val }))
      return
    }

    // Valid number with <= 2 decimals
    setNumErrors(prev => {
      const next = { ...prev }
      delete next[cur]
      return next
    })
    setAnswers(prev => ({ ...prev, [cur]: val }))
  }

  return (
    <div className="qa-root">
      {palette && (
        <Palette
          questions={questions}
          answers={answers}
          marked={marked}
          current={cur}
          onJump={setCur}
          onClose={() => setPalette(false)}
        />
      )}
      <Lightbox src={lightbox} onClose={() => setLightbox(null)} />

      {/* ── Top bar: row 1 = palette · timer · strikes · Submit (always visible); row 2 = answered · saved · time bar ── */}
      <div className="qa-subbar">
        <div className="qa-bar-row">
          <button type="button" className="qa-palette-btn" onClick={() => setPalette(true)} aria-label="Questions palette">
            <span style={{ display:'grid',gridTemplateColumns:'1fr 1fr',gap:2,width:11 }}>
              {[0,1,2,3].map(i => <div key={i} style={{ width:4,height:4,borderRadius:1,background:'currentColor',opacity:.7 }} />)}
            </span>
            <span className="qa-hide-sm">Questions Palette</span>
            <span className="qa-show-sm">Q{cur + 1}</span>
          </button>

          <div className="qa-timer" title="Time left for the whole test">
            <CircularTimer value={totLeft} max={totalTime} size={30} />
            <span className="timer-display" style={{ color:totLeft<60?'#ef4444':totLeft<120?'#f59e0b':'#111827' }}>
              {formatTime(totLeft)}
            </span>
          </div>

          {tabSwitchCount > 0 && (
            <div className="qa-strikes" title="Times you left the test (3 = auto-submit)" style={{ background:tabSwitchCount>=2?'#fee2e2':'#fef3c7',color:tabSwitchCount>=2?'#991b1b':'#92400e',border:`1px solid ${tabSwitchCount>=2?'#fca5a5':'#fde68a'}` }}>
              ⚠ {tabSwitchCount}/3
            </div>
          )}

          <button className="btn-danger qa-submit-btn" onClick={() => setConfirm(true)} disabled={isSubmitting}>
            {isSubmitting ? 'Submitting…' : 'Submit'}
          </button>
        </div>

        <div className="qa-bar-row2">
          <span>{done}/{questions.length} answered</span>
          {onAutosave && (
            <span
              aria-live="polite"
              title="Answers are saved on this device instantly and to the server every 30 seconds"
              className="qa-save"
              style={{ color: saveState.status === 'offline' ? '#b45309' : saveState.status === 'closed' ? '#b91c1c' : '#059669' }}
            >
              {saveState.status === 'saving' && 'Saving…'}
              {saveState.status === 'saved' && `✓ Saved ${saveState.at ? saveState.at.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' }) : ''}`}
              {saveState.status === 'offline' && '⚠ Offline · saved on device'}
              {saveState.status === 'closed' && 'Time is over: submitting…'}
              {saveState.status === 'idle' && '✓ Saved on device'}
            </span>
          )}
          {screenMode === 'none' && (
            <span style={{ color: '#b45309', fontWeight: 700 }} title="This phone did not allow keeping the screen on (Battery Saver?). Tap the screen now and then.">⚠ Screen may sleep</span>
          )}
          <div className="qa-timebar">
            <div className="pbar-fill" style={{ height:'100%', width:`${totPct}%`, background:totLeft<60?'#ef4444':'linear-gradient(90deg,#6366f1,#8b5cf6)', borderRadius:2 }} />
          </div>
        </div>
      </div>

      {/* ── Section Navigation Bar (ISSUE 2) ── */}
      {sectionsList.length > 1 && (
        <div
          style={{
            background: '#fff',
            borderBottom: '1.5px solid #e2e8f0',
            padding: '8px 16px',
            display: 'flex',
            alignItems: 'center',
            gap: 8,
            overflowX: 'auto',
            WebkitOverflowScrolling: 'touch',
            scrollbarWidth: 'none',
            flexShrink: 0,
            zIndex: 40,
          }}
          className="qa-sections"
        >
          <span className="qa-hide-sm" style={{ fontSize: 11, fontWeight: 800, color: '#64748b', textTransform: 'uppercase', letterSpacing: '.05em', whiteSpace: 'nowrap', marginRight: 4 }}>
            Sections:
          </span>
          {sectionsList.map((sec) => {
            const isActive = curSecName === sec.name
            return (
              <button
                key={sec.name}
                type="button"
                onClick={() => handleSectionSwitch(sec.name)}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                  padding: '6px 13px',
                  borderRadius: 8,
                  border: `1.5px solid ${isActive ? '#6366f1' : '#e2e8f0'}`,
                  background: isActive ? '#ede9fe' : '#f8fafc',
                  color: isActive ? '#4338ca' : '#475569',
                  fontWeight: 800,
                  fontSize: 12,
                  cursor: 'pointer',
                  whiteSpace: 'nowrap',
                  flexShrink: 0,
                  transition: 'all .14s ease',
                  boxShadow: isActive ? '0 2px 8px rgba(99, 102, 241, 0.15)' : 'none',
                }}
              >
                <span>{sec.name}</span>
                <span
                  style={{
                    fontSize: 11,
                    fontWeight: 700,
                    background: isActive ? '#c7d2fe' : '#e2e8f0',
                    color: isActive ? '#312e81' : '#64748b',
                    padding: '1px 6px',
                    borderRadius: 10,
                  }}
                >
                  {sec.answeredCount}/{sec.totalCount}
                </span>
              </button>
            )
          })}
        </div>
      )}

      {/* ── Body ── */}
      <div className="qa-body">
        <div className="qa-main">

          {/* Q header row */}
          <div style={{ display:'flex', alignItems:'center', gap:8, marginBottom:10, flexWrap:'wrap' }}>
            <span style={{ fontSize:13,fontWeight:900,color:'#4338ca',letterSpacing:'.04em',textTransform:'uppercase',background:'#ede9fe',padding:'3px 10px',borderRadius:6 }}>
              {curSecName} · Q{localQIndex}/{totalInSec}
            </span>
            <span style={{ fontSize:11, fontWeight:800, padding:'3px 8px', borderRadius:6, background:'#f8fafc', color:'#475569', border:'1px solid #cbd5e1' }}>
              {isNumerical ? <><Hash size={12} aria-hidden style={{ verticalAlign: '-2px' }} /> Numerical Answer</> : isMulti ? <><ListChecks size={12} aria-hidden style={{ verticalAlign: '-2px' }} /> One or More Correct</> : isMatch ? <><ArrowLeftRight size={12} aria-hidden style={{ verticalAlign: '-2px' }} /> Matching</> : <><CircleDot size={12} aria-hidden style={{ verticalAlign: '-2px' }} /> Single Correct MCQ</>}
            </span>
            <div style={{ display:'flex', gap:6, alignItems:'center', flexWrap:'wrap' }}>
              <span style={{ fontSize:11, fontWeight:700, padding:'2px 7px', borderRadius:5, background:'#ecfdf5', color:'#065f46', border:'1px solid #a7f3d0' }}>
                +{q.positive_marks !== undefined ? q.positive_marks : (q.marks !== undefined ? q.marks : 4)} marks
              </span>
              <span style={{ fontSize:11, fontWeight:700, padding:'2px 7px', borderRadius:5, background: (q.negative_marks !== undefined ? q.negative_marks : 0) > 0 ? '#fef2f2' : '#f3f4f6', color: (q.negative_marks !== undefined ? q.negative_marks : 0) > 0 ? '#b91c1c' : '#6b7280', border: `1px solid ${(q.negative_marks !== undefined ? q.negative_marks : 0) > 0 ? '#fca5a5' : '#e5e7eb'}` }}>
                {(q.negative_marks !== undefined ? q.negative_marks : 0) > 0 ? `-${q.negative_marks} negative` : 'No negative marking'}
              </span>
              {isMulti && (
                <span style={{ fontSize:10, fontWeight:700, padding:'2px 6px', borderRadius:4, background:'#ede9fe', color:'#5b21b6', border:'1px solid #c7d2fe' }}>
                  Partial marking applies
                </span>
              )}
              {(q.explanation?.includes('Page') || q.source_page) && (
                <span style={{ fontSize:11, fontWeight:700, padding:'2px 7px', borderRadius:5, background:'#ede9fe', color:'#6d28d9', border:'1px solid #ddd6fe' }}>
                  <FileText size={12} aria-hidden style={{ verticalAlign: '-2px' }} /> {q.source_page ? `Page ${q.source_page}` : q.explanation}
                </span>
              )}
            </div>
            {isMrk && <span className="tag tag-yellow"><Bookmark size={12} aria-hidden style={{ verticalAlign: '-2px' }} /> Marked for Review</span>}
            <div style={{ flex:1, minWidth:60, height:3, background:'#f3f4f6', borderRadius:2, overflow:'hidden' }}>
              <div className="pbar-fill" style={{ height:'100%', width:`${qPct}%`, background:qPct<25?'#ef4444':qPct<50?'#f59e0b':'#6366f1', borderRadius:2 }} />
            </div>
            <div style={{ position:'relative', flexShrink:0 }} title={`Suggested time left for this question: ${formatTime(Math.round(qTime))}`}>
              <CircularTimer value={Math.round(qTime)} max={perQ} size={40} />
              <div style={{ position:'absolute',inset:0,display:'flex',alignItems:'center',justifyContent:'center',fontSize:Math.round(qTime) >= 600 ? 10 : 9.5,fontWeight:800,letterSpacing:'-.02em',fontVariantNumeric:'tabular-nums',color:qPct<25?'#dc2626':'#374151' }}>
                {Math.round(qTime) < 60 ? `${Math.round(qTime)}s` : Math.round(qTime) < 600 ? `${Math.floor(Math.round(qTime) / 60)}:${String(Math.round(qTime) % 60).padStart(2, '0')}` : `${Math.round(qTime / 60)}m`}
              </div>
            </div>
          </div>

          {lockPerm === 'prompt' && (
            <div style={{ background: '#f0fdf4', border: '1px solid #bbf7d0', borderRadius: 10, padding: '8px 12px', margin: '0 auto 12px', maxWidth: 880, display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', fontSize: 12.5, color: '#166534' }}>
              <span style={{ flex: 1, minWidth: 180 }}>Allow QuiZee to notice a locked screen, so locking your phone is never counted as leaving the test.</span>
              <button type="button" className="btn-sec" style={{ fontSize: 12, padding: '5px 12px' }} onClick={allowLockDetection}>Allow</button>
            </div>
          )}

          {/* Submission Error & Retry Banner */}
          {submitError && (
            <div style={{ background: '#fef2f2', border: '1.5px solid #ef4444', borderRadius: 12, padding: '12px 18px', marginBottom: 14, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, maxWidth: 880, margin: '0 auto 14px', width: '100%' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <AlertTriangle size={20} color="#dc2626" aria-hidden />
                <div>
                  <div style={{ fontSize: 13, fontWeight: 700, color: '#991b1b' }}>Submission Error</div>
                  <div style={{ fontSize: 12, color: '#b91c1c' }}>{submitError} (Your answers remain safely stored).</div>
                </div>
              </div>
              <button
                type="button"
                className="btn-pri"
                style={{ background: '#dc2626', padding: '7px 16px', fontSize: 12, whiteSpace: 'nowrap' }}
                onClick={() => doSubmit(false)}
                disabled={isSubmitting}
              >
                {isSubmitting ? 'Retrying...' : 'Retry Submit'}
              </button>
            </div>
          )}

          {/* Unified reading-order layout: Statement -> Diagram/Figure -> Options */}
          <div style={{ display: 'flex', flexDirection: 'column', minHeight: 0 }}>
            <div className="card" style={{ flex: 1, display: 'flex', flexDirection: 'column', padding: '16px 18px', maxWidth: 880, margin: '0 auto', width: '100%' }}>

              {/* 1. Problem Statement (text, or the statement exactly as printed when it is maths / a table) */}
              {(() => {
                const stmtImg = !String(q.text || '').trim() && !q.diagram && !isMatch ? (q.question_image || q.qImage) : null
                return stmtImg ? (
                  <img
                    src={stmtImg}
                    alt={`Question ${cur + 1}`}
                    onClick={() => setLightbox(stmtImg)}
                    style={{ display: 'block', width: '100%', maxWidth: 820, height: 'auto', margin: '0 0 16px', cursor: 'zoom-in', background: '#fff' }}
                  />
                ) : (
                  <p style={{ fontSize: 'clamp(17.5px, 1.3vw, 19.5px)', fontWeight: 700, margin: '0 0 16px', lineHeight: 1.55, color: '#0f172a', letterSpacing: '-0.01em', whiteSpace: 'pre-line' }}>
                    {q.text}
                  </p>
                )
              })()}

              {/* 2. Visual Asset (Original Diagram / Chemical Structure / Cropped Match Table) */}
              {(q.diagram || ((q.question_image || q.qImage) && (String(q.text || '').trim() || isMatch))) && (
                <div
                  style={{
                    margin: '6px 0 16px',
                    borderRadius: 10,
                    overflow: 'hidden',
                    border: '1.5px solid #e2e8f0',
                    background: '#f8fafc',
                    padding: '10px 12px',
                    textAlign: 'center',
                  }}
                >
                  {isMatch && (
                    <div style={{ fontSize: 11, fontWeight: 800, color: '#4f46e5', marginBottom: 8, textAlign: 'left', display: 'flex', alignItems: 'center', gap: 6 }}>
                      <Table2 size={14} aria-hidden /> Original Matching Table (from PDF)
                    </div>
                  )}
                  <img
                    src={q.diagram || q.question_image || q.qImage}
                    alt={isMatch ? 'Original Matching Table' : 'Question Figure'}
                    onClick={() => setLightbox(q.diagram || q.question_image || q.qImage)}
                    style={{
                      maxWidth: '100%',
                      maxHeight: isMatch ? 360 : 280,
                      objectFit: 'contain',
                      cursor: 'zoom-in',
                      display: 'block',
                      margin: '0 auto',
                      borderRadius: 6,
                      background: '#fff',
                      border: '1px solid #e2e8f0',
                    }}
                  />
                  <span style={{ fontSize: 10, color: '#94a3b8', display: 'block', marginTop: 5 }}>
                    Tap the image to enlarge
                  </span>
                </div>
              )}

              {/* 3. Question Input: Numerical Field or Options List */}
              {isNumerical ? (
                <div style={{ margin: '14px 0 6px', padding: '18px 22px', background: '#f8fafc', borderRadius: 14, border: `1.5px solid ${numErrors[cur] ? '#fca5a5' : '#e2e8f0'}` }}>
                  <label style={{ fontSize: 16, fontWeight: 800, color: '#1e293b', display: 'block', marginBottom: 10 }}>
                    Your Numerical Answer:
                  </label>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 12, maxWidth: 380 }}>
                    <input
                      type="text"
                      inputMode="decimal"
                      value={answers[cur] !== undefined && answers[cur] !== null ? answers[cur] : ''}
                      onChange={handleNumericalInput}
                      placeholder="Enter numerical value (e.g. 60 or 66.67)"
                      style={{
                        width: '100%',
                        padding: '12px 16px',
                        fontSize: 18,
                        fontWeight: 700,
                        borderRadius: 10,
                        border: `2px solid ${numErrors[cur] ? '#ef4444' : '#6366f1'}`,
                        outline: 'none',
                        fontFamily: 'monospace',
                        background: '#fff',
                        boxShadow: numErrors[cur] ? '0 0 0 3px rgba(239, 68, 68, 0.15)' : 'none',
                        minHeight: 48,
                      }}
                    />
                  </div>
                  {numErrors[cur] ? (
                    <div style={{ color: '#dc2626', fontSize: 13, fontWeight: 700, marginTop: 10, display: 'flex', alignItems: 'center', gap: 6 }}>
                      <AlertTriangle size={15} aria-hidden /> {numErrors[cur]}
                    </div>
                  ) : (
                    <div style={{ fontSize: 12.5, color: '#64748b', marginTop: 10, lineHeight: 1.55 }}>
                      • Enter an integer or decimal value with at most 2 decimal places.<br />
                      • Values with more than 2 decimal places are not allowed.<br />
                      • Fewer than 2 decimal places is allowed. Do not enter units or text.
                    </div>
                  )}
                </div>
              ) : isMulti ? (
                <div style={{ display: 'grid', gap: 10, marginTop: 4 }}>
                  <div style={{ fontSize: 13, fontWeight: 800, color: '#4f46e5', marginBottom: 2, display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span>☑</span> Select ALL options you believe are correct (Multi-Correct):
                  </div>
                  <div style={{ fontSize: 12, color: '#64748b', marginBottom: 8, lineHeight: 1.5 }}>
                    • Select all options you believe are correct.<br />
                    • All correct options selected: full marks. Only correct options but not all of them: +1 for each correct option selected.<br />
                    • Selecting even one incorrect option: {Number(q.negative_marks) > 0 ? `−${q.negative_marks}` : '0'} marks. Not answered: 0.
                  </div>
                  {(q.options || []).map((opt, oi) => {
                    const curAnsList = Array.isArray(answers[cur]) ? answers[cur] : []
                    const sel = curAnsList.includes(oi)
                    const isImg = opt && typeof opt === 'object' && opt.type === 'image'
                    return (
                      <button
                        key={oi}
                        type="button"
                        className={`opt${sel ? ' sel' : ''}`}
                        onClick={() => {
                          const nextList = sel
                            ? curAnsList.filter(x => x !== oi)
                            : [...curAnsList, oi].sort((a, b) => a - b)
                          if (nextList.length === 0) {
                            setAnswers(prev => {
                              const next = { ...prev }
                              delete next[cur]
                              return next
                            })
                          } else {
                            setAnswers(prev => ({ ...prev, [cur]: nextList }))
                          }
                        }}
                        style={{
                          alignItems: isImg ? 'flex-start' : 'center',
                          borderColor: sel ? '#6366f1' : '#e5e7eb',
                          background: sel ? '#f5f3ff' : '#fff',
                        }}
                      >
                        <span
                          className="obadge"
                          style={{
                            marginTop: isImg ? 4 : 0,
                            minWidth: 32,
                            height: 32,
                            fontSize: 13,
                            borderRadius: 6,
                            background: sel ? '#6366f1' : '#f1f5f9',
                            color: sel ? '#fff' : '#475569',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                          }}
                        >
                          {sel ? '☑' : '☐'} {LABELS[oi]}
                        </span>
                        {isImg ? (
                          <div style={{ flex: 1, lineHeight: 0 }}>
                            <img
                              src={opt.src}
                              alt={`Option ${LABELS[oi]}`}
                              style={{ maxWidth: '100%', maxHeight: 90, objectFit: 'contain', borderRadius: 7, background: '#f9fafb', display: 'block', cursor: 'pointer' }}
                              onClick={e => { e.stopPropagation(); setLightbox(opt.src) }}
                            />
                            <span style={{ fontSize: 10, color: '#9ca3af', lineHeight: 1, marginTop: 3, display: 'block' }}>Tap image to enlarge</span>
                          </div>
                        ) : (
                          <span className="olabel" style={{ flex: 1, lineHeight: 1.5, fontSize: 'clamp(15.5px, 1.1vw, 17.5px)' }}>
                            {typeof opt === 'object' ? opt.text : opt}
                          </span>
                        )}
                        {sel && <span style={{ fontSize: 18, color: '#6366f1', fontWeight: 800, marginTop: isImg ? 4 : 0 }}>✓</span>}
                      </button>
                    )
                  })}
                </div>
              ) : (
                <div style={{ display: 'grid', gap: 10, marginTop: 4 }}>
                  {(q.options || []).map((opt, oi) => {
                    const sel  = answers[cur] === oi
                    const isImg = opt && typeof opt === 'object' && opt.type === 'image'
                    return (
                      <button
                        key={oi}
                        type="button"
                        className={`opt${sel ? ' sel' : ''}`}
                        onClick={() => setAnswers(a => ({ ...a, [cur]: oi }))}
                        style={{ alignItems: isImg ? 'flex-start' : 'center' }}
                      >
                        <span className="obadge" style={{ marginTop: isImg ? 4 : 0, minWidth: 32, height: 32, fontSize: 13, borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                          {LABELS[oi]}
                        </span>
                        {isImg ? (
                          <div style={{ flex: 1, lineHeight: 0 }}>
                            <img
                              src={opt.src}
                              alt={`Option ${LABELS[oi]}`}
                              style={{ maxWidth: '100%', maxHeight: 90, objectFit: 'contain', borderRadius: 7, background: '#f9fafb', display: 'block', cursor: 'pointer' }}
                              onClick={e => { e.stopPropagation(); setLightbox(opt.src) }}
                            />
                            <span style={{ fontSize: 10, color: '#9ca3af', lineHeight: 1, marginTop: 3, display: 'block' }}>Tap image to enlarge</span>
                          </div>
                        ) : (
                          <span className="olabel" style={{ flex: 1, lineHeight: 1.5, fontSize: 'clamp(15.5px, 1.1vw, 17.5px)' }}>
                            {typeof opt === 'object' ? opt.text : opt}
                          </span>
                        )}
                        {sel && <span style={{ fontSize: 18, color: '#6366f1', fontWeight: 800, marginTop: isImg ? 4 : 0 }}>✓</span>}
                      </button>
                    )
                  })}
                </div>
              )}

              {/* 4. Actions row: Mark for review + Clear Response + Status */}
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: 16, paddingTop: 12, borderTop: '1px solid #f1f5f9', gap: 8, flexWrap: 'wrap' }}>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                  <button
                    type="button"
                    onClick={toggleMark}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 5,
                      padding: '6px 13px',
                      borderRadius: 20,
                      fontSize: 12,
                      fontWeight: 700,
                      cursor: 'pointer',
                      border: '1.5px solid',
                      borderColor: isMrk ? '#f59e0b' : '#d1d5db',
                      background: isMrk ? '#fef3c7' : '#fff',
                      color: isMrk ? '#92400e' : '#6b7280',
                    }}
                  >
                    {isMrk ? <><BookmarkCheck size={14} aria-hidden /> Marked</> : <><Bookmark size={14} aria-hidden /> Mark for later</>}
                  </button>
                  <button
                    type="button"
                    onClick={clearResponse}
                    disabled={!isQuestionAnswered(q, answers[cur])}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 5,
                      padding: '6px 13px',
                      borderRadius: 20,
                      fontSize: 12,
                      fontWeight: 700,
                      cursor: isQuestionAnswered(q, answers[cur]) ? 'pointer' : 'not-allowed',
                      border: '1.5px solid #e5e7eb',
                      background: isQuestionAnswered(q, answers[cur]) ? '#fef2f2' : '#f9fafb',
                      color: isQuestionAnswered(q, answers[cur]) ? '#dc2626' : '#9ca3af',
                      transition: 'all .15s ease',
                    }}
                    title="Remove selected option or answer for this question"
                  >
                    <Eraser size={14} aria-hidden /> Clear Response
                  </button>
                </div>
                <span style={{ fontSize: 12 }}>
                  {isQuestionAnswered(q, answers[cur]) && !numErrors[cur]
                    ? <span style={{ color: '#059669', fontWeight: 700 }}>✓ Answered</span>
                    : <span style={{ color: '#9ca3af' }}>Not answered</span>}
                </span>
              </div>

              {/* 5. Navigation buttons (Seamless section progression) */}
              <div style={{ display: 'flex', gap: 10, marginTop: 14 }}>
                <button
                  type="button"
                  className="navarr"
                  onClick={() => setCur(c => Math.max(0, c - 1))}
                  disabled={cur === 0}
                  style={{ flex: 1 }}
                >
                  ← Prev
                </button>
                {cur === questions.length - 1 ? (
                  <button
                    type="button"
                    className="btn-pri"
                    style={{ flex: 1, background: isSubmitting ? '#9ca3af' : '#dc2626', cursor: isSubmitting ? 'not-allowed' : 'pointer' }}
                    onClick={() => setConfirm(true)}
                    disabled={isSubmitting}
                  >
                    {isSubmitting ? 'Submitting...' : 'Submit Quiz ✓'}
                  </button>
                ) : (
                  <button
                    type="button"
                    className="navarr"
                    onClick={() => setCur(c => Math.min(questions.length - 1, c + 1))}
                    style={{ flex: 1 }}
                  >
                    Next →
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {diagOn() && <DiagPanel lockPerm={lockPerm} />}

      {/* ── Confirm submit modal ── */}
      {confirm && (
        <div style={{ position:'fixed',inset:0,background:'rgba(10,10,25,.58)',display:'flex',alignItems:'center',justifyContent:'center',zIndex:400 }}>
          <div style={{ background:'#fff',borderRadius:20,padding:'2rem',maxWidth:380,width:'90%',boxShadow:'0 20px 60px rgba(0,0,0,.18)' }}>
            <div style={{ textAlign:'center', marginBottom:12, color:'#6366f1' }}><ClipboardCheck size={40} aria-hidden /></div>
            <h3 style={{ margin:'0 0 9px', fontSize:19, fontWeight:800, textAlign:'center' }}>Submit quiz?</h3>
            <p style={{ color:'#6b7280', fontSize:14, textAlign:'center', margin:'0 0 5px' }}>{done}/{questions.length} answered across all sections</p>
            {questions.length - done > 0 && (
              <p style={{ color:'#dc2626', fontSize:13, textAlign:'center', margin:'0 0 18px' }}>⚠ {questions.length-done} unanswered</p>
            )}
            <div style={{ display:'flex', gap:9, marginTop:18 }}>
              <button className="btn-sec" style={{ flex:1 }} onClick={() => setConfirm(false)} disabled={isSubmitting}>Cancel</button>
              <button
                style={{ flex:1,padding:'11px',borderRadius:10,background:isSubmitting ? '#9ca3af' : '#ef4444',color:'#fff',border:'none',cursor:isSubmitting ? 'not-allowed' : 'pointer',fontSize:14,fontWeight:700 }}
                onClick={() => { setConfirm(false); doSubmit(false) }}
                disabled={isSubmitting}
              >
                {isSubmitting ? 'Submitting...' : 'Submit now'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Tab Switch Warning Modal (Strikes 1, 2, 3) ── */}
      {fsMode && !inFs && !tabWarningModal && !submittedRef.current && (
        <div role="alert" style={{ position:'fixed', left:'50%', bottom:18, transform:'translateX(-50%)', zIndex:450, background:'#111827', color:'#fff', borderRadius:14, padding:'10px 14px', display:'flex', gap:12, alignItems:'center', boxShadow:'0 12px 30px rgba(0,0,0,.3)', width:'min(520px, calc(100% - 24px))', boxSizing:'border-box' }}>
          <span style={{ fontSize:13, flex:1 }}>This test runs in fullscreen. Leaving it counts as a strike.</span>
          <button className="btn-pri" style={{ fontSize:12, padding:'6px 12px', whiteSpace:'nowrap' }} onClick={returnToFullscreen}><Maximize size={13} aria-hidden style={{ verticalAlign: '-2px' }} /> Enter fullscreen</button>
        </div>
      )}

      {tabWarningModal && (
        <div style={{ position:'fixed',inset:0,background:'rgba(10,10,25,.75)',display:'flex',alignItems:'center',justifyContent:'center',zIndex:500,backdropFilter:'blur(4px)' }}>
          <div style={{ background:'#fff',borderRadius:20,padding:'2rem',maxWidth:440,width:'90%',boxShadow:'0 25px 70px rgba(0,0,0,.25)',textAlign:'center' }}>
            <div style={{ fontSize:44, marginBottom:10 }}>
              {tabWarningModal.count >= 3 ? <Siren size={44} color="#dc2626" aria-hidden /> : <AlertTriangle size={44} color="#d97706" aria-hidden />}
            </div>

            {tabWarningModal.count === 1 && (
              <>
                <div style={{ display:'inline-block',background:'#fef3c7',color:'#92400e',fontWeight:800,fontSize:11,padding:'4px 12px',borderRadius:20,marginBottom:10,letterSpacing:'0.05em',textTransform:'uppercase' }}>
                  Violation 1 of 3
                </div>
                <h3 style={{ margin:'0 0 10px', fontSize:20, fontWeight:800, color:'#111827' }}>
                  {tabWarningModal.reason === 'fullscreen' ? 'You Left Fullscreen' : 'Tab Switch Detected'}
                </h3>
                <p style={{ color:'#4b5563', fontSize:14, margin:'0 0 20px', lineHeight:1.55 }}>
                  {tabWarningModal.reason === 'fullscreen' ? 'Leaving fullscreen during the test counts as a violation.' : 'You left the test for more than 2 seconds (another app or tab).'} This is your <strong>1st warning</strong>.<br/>
                  After <strong>2 more</strong> (tab switches or leaving fullscreen), your quiz will be <strong>automatically submitted</strong> immediately.
                </p>
                <button
                  type="button"
                  className="btn-pri"
                  style={{ width:'100%',padding:'12px',borderRadius:10,fontSize:14,fontWeight:700 }}
                  onClick={() => { setTabWarningModal(null); returnToFullscreen() }}
                >
                  {fsMode ? 'I Understand, Return to Fullscreen' : 'I Understand, Return to Quiz'}
                </button>
              </>
            )}

            {tabWarningModal.count === 2 && (
              <>
                <div style={{ display:'inline-block',background:'#fee2e2',color:'#991b1b',fontWeight:800,fontSize:11,padding:'4px 12px',borderRadius:20,marginBottom:10,letterSpacing:'0.05em',textTransform:'uppercase' }}>
                  Violation 2 of 3 — Final Warning
                </div>
                <h3 style={{ margin:'0 0 10px', fontSize:20, fontWeight:800, color:'#b91c1c' }}>
                  {tabWarningModal.reason === 'fullscreen' ? 'Warning: You Left Fullscreen Again' : 'Warning: Second Tab Switch'}
                </h3>
                <p style={{ color:'#4b5563', fontSize:14, margin:'0 0 20px', lineHeight:1.55 }}>
                  {tabWarningModal.reason === 'fullscreen' ? 'You left fullscreen again.' : 'You left the quiz tab again.'} This is your <strong>2nd violation</strong>.<br/>
                  <strong style={{ color:'#dc2626' }}>ONE MORE VIOLATION</strong> will immediately auto-submit your test and lock your answers.
                </p>
                <button
                  type="button"
                  className="btn-pri"
                  style={{ width:'100%',padding:'12px',borderRadius:10,fontSize:14,fontWeight:700,background:'#dc2626' }}
                  onClick={() => { setTabWarningModal(null); returnToFullscreen() }}
                >
                  {fsMode ? 'I Understand, Return to Fullscreen' : 'I Understand, Resume Test'}
                </button>
              </>
            )}

            {tabWarningModal.count >= 3 && (
              <>
                <div style={{ display:'inline-block',background:'#7f1d1d',color:'#fee2e2',fontWeight:800,fontSize:11,padding:'4px 12px',borderRadius:20,marginBottom:10,letterSpacing:'0.05em',textTransform:'uppercase' }}>
                  Violation 3 of 3 — Auto-Submitting
                </div>
                <h3 style={{ margin:'0 0 10px', fontSize:20, fontWeight:800, color:'#991b1b' }}>
                  Test Auto-Submitted
                </h3>
                <p style={{ color:'#4b5563', fontSize:14, margin:'0 0 20px', lineHeight:1.55 }}>
                  You have exceeded the maximum allowed tab switches (3/3).<br/>
                  Your quiz is now being <strong>automatically submitted</strong>. All your completed answers are being graded.
                </p>
                {submitError ? (
                  <div style={{ marginBottom:14 }}>
                    <div style={{ color:'#dc2626',fontSize:13,fontWeight:600,marginBottom:10 }}>
                      {submitError}
                    </div>
                    <button
                      type="button"
                      className="btn-pri"
                      style={{ width:'100%',padding:'12px',borderRadius:10,fontSize:14,fontWeight:700,background:'#dc2626' }}
                      onClick={() => doSubmit(true)}
                      disabled={isSubmitting}
                    >
                      {isSubmitting ? 'Submitting...' : 'Retry now (retrying automatically)'}
                    </button>
                  </div>
                ) : (
                  <div style={{ display:'flex',alignItems:'center',justifyContent:'center',gap:8,padding:'12px',background:'#f3f4f6',borderRadius:10,color:'#374151',fontSize:13,fontWeight:600 }}>
                    <span className="spinner" style={{ display:'inline-block',width:16,height:16,border:'2px solid #9ca3af',borderTopColor:'#111827',borderRadius:'50%',animation:'spin 1s linear infinite' }} />
                    Submitting your answers securely...
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}


/** Test-screen event log (only when diagnostics are on: tap the logo 5 times). */
function DiagPanel({ lockPerm }) {
  const [open, setOpen] = useState(false)
  const [rows, setRows] = useState(readDiag)
  useEffect(() => {
    const on = () => setRows(readDiag())
    window.addEventListener('quizee-diag', on)
    return () => window.removeEventListener('quizee-diag', on)
  }, [])
  const text = rows.map(r => { const { t, event, ...rest } = r; return `${t} ${event} ${JSON.stringify(rest)}` }).join('\n')
  return (
    <div style={{ position: 'fixed', left: 8, bottom: 8, zIndex: 420, maxWidth: 'calc(100% - 16px)' }}>
      {open ? (
        <div style={{ background: '#0f172a', color: '#e2e8f0', borderRadius: 10, padding: 10, width: 'min(560px, calc(100vw - 16px))', boxSizing: 'border-box', boxShadow: '0 10px 30px rgba(0,0,0,.35)' }}>
          <div style={{ display: 'flex', gap: 6, marginBottom: 6, alignItems: 'center', fontSize: 11 }}>
            <strong style={{ flex: 1 }}>Log · lock detection: {lockPerm}</strong>
            <button type="button" onClick={() => navigator.clipboard?.writeText(text)} style={{ fontSize: 11 }}>Copy</button>
            <button type="button" onClick={clearDiag} style={{ fontSize: 11 }}>Clear</button>
            <button type="button" onClick={() => setOpen(false)} style={{ fontSize: 11 }}>Close</button>
          </div>
          <pre style={{ margin: 0, maxHeight: '45vh', overflow: 'auto', fontSize: 10.5, lineHeight: 1.45, whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{text || 'No events yet'}</pre>
        </div>
      ) : (
        <button type="button" onClick={() => setOpen(true)} style={{ fontSize: 11, padding: '5px 9px', borderRadius: 8, background: '#0f172a', color: '#fff', border: 'none', opacity: 0.85 }}>Log ({rows.length})</button>
      )}
    </div>
  )
}
