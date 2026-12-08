import { useState, useEffect, useRef, useCallback } from 'react'
import { AlertTriangle, Table2, ClipboardCheck, Maximize, Siren, LayoutGrid, X } from 'lucide-react'
import Palette from './Palette.jsx'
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

export default function QuizAttempt({ quiz, userName, userId = null, onSubmit, onAutosave = null, onStrike = null, holdTimer = false }) {
  // holdTimer: the clocks wait (demo test while its guided tour is open); the deadline moves on with it
  const holdRef = useRef(holdTimer)
  holdRef.current = holdTimer
  const questions = quiz.questions || []
  const perQ      = Math.max(1, Math.round(Number(quiz.timePerQ) || 300))
  const totalTime = Math.max(1, Math.round(quiz.effectiveDurationSec || (questions.length * perQ)))
  // Time per question = test duration ÷ number of questions (100 min, 100 questions → 1 min).
  // When it runs out the student is moved on to the next question (not on the last one).
  const qLimit    = Math.max(10, Math.floor(totalTime / Math.max(1, questions.length)))
  // The student chooses this before the test ("Auto next"); off = no per-question clock and no auto-move
  const autoNext  = quiz.autoNext !== false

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

  // This device keeps answers by question position. If the order changed since it was saved (e.g. the
  // Maths → Physics → Chemistry order arrived mid-test), move each saved item to its question's new place.
  const remapRef = useRef(null)
  if (remapRef.current === null) {
    const ids = questions.map((x, i) => x.id ?? `#${i}`)
    const stored = readAttempt(userId, quiz.id, 'order', null)
    const oldIds = Array.isArray(stored) && stored.length === ids.length ? stored
      : (Array.isArray(quiz.legacyOrderIds) && quiz.legacyOrderIds.length === ids.length ? quiz.legacyOrderIds : ids)
    const pos = Object.fromEntries(ids.map((id, i) => [id, i]))
    const same = oldIds.every((id, i) => id === ids[i])
    const at = i => (same ? i : pos[oldIds[i]])
    remapRef.current = {
      index: i => { const n = at(Number(i)); return Number.isInteger(n) ? n : null },
      keys: obj => {
        if (same || !obj || typeof obj !== 'object') return obj
        const out = {}
        Object.entries(obj).forEach(([k, v]) => { const n = at(Number(k)); if (Number.isInteger(n)) out[n] = v })
        return out
      },
      list: arr => (same || !Array.isArray(arr) ? arr : arr.map(i => at(Number(i))).filter(Number.isInteger)),
    }
    remapRef.current.ids = ids
  }
  const remap = remapRef.current
  // Remember the order only after mounting (render must stay free of side effects)
  useEffect(() => { writeAttempt(userId, quiz.id, 'order', remap.ids) }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Answers saved on the server (autosave) — used when this device has nothing, e.g. resuming on a new device
  const serverCopy = useRef(null)
  if (serverCopy.current === null) serverCopy.current = restoreSavedAnswers(questions, quiz.savedAnswers || [])
  const [answers,  setAnswers]  = useState(() => {
    try {
      const raw = localStorage.getItem(storageAnswersKey) || sessionStorage.getItem(storageAnswersKey)
      const local = remap.keys(raw ? JSON.parse(raw) : {}) || {}
      return Object.keys(local).length ? local : serverCopy.current.answers
    } catch { return serverCopy.current.answers }
  })
  const [cur,      setCur]      = useState(() => {
    const saved = readAttempt(userId, quiz.id, 'cur', null)
    const c = saved == null ? 0 : remap.index(saved)   // only a saved place is moved, not the default
    return Number.isInteger(c) && c >= 0 && c < questions.length ? c : 0
  })
  const [totLeft,  setTotLeft]  = useState(getInitialTotLeft)
  const [confirm,  setConfirm]  = useState(false)
  const [marked,   setMarked]   = useState(() => {
    const local = remap.list(readAttempt(userId, quiz.id, 'marked', null))
    return local ? new Set(local) : new Set(serverCopy.current.marked)
  })
  const [palette,  setPalette]  = useState(false)   // palette drawer on small screens
  // JEE Main CBT rules: a choice counts only once it is saved (Save & Next / Save & Mark for Review /
  // Mark for Review & Next); moving away with Back, Next or the palette leaves the saved answer as it was.
  const [draft,    setDraft]    = useState(() => answers[cur])
  const [qLeft,    setQLeft]    = useState(qLimit)
  const [visited,  setVisited]  = useState(() => {
    const v = remap.list(readAttempt(userId, quiz.id, 'visited', null))
    const s = new Set(Array.isArray(v) ? v : [])
    Object.keys(answers || {}).forEach(k => s.add(Number(k)))
    s.add(cur)
    return s
  })
  const [hint, setHint] = useState('')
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

  const [qTimes,   setQTimes]   = useState(() => remap.keys(readAttempt(userId, quiz.id, 'qtimes', null)) || serverCopy.current.qTimes || {})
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
  useEffect(() => { if (!submittedRef.current) writeAttempt(userId, quiz.id, 'visited', [...visited]) }, [visited]) // eslint-disable-line react-hooks/exhaustive-deps
  // Opening a question: it is "visited", and the choice on screen starts from the saved answer
  useEffect(() => {
    setVisited(v => (v.has(cur) ? v : new Set(v).add(cur)))
    setDraft(answersRef.current[cur])
    setQLeft(qLimit)
    setHint('')
    setNumErrors(prev => { if (!(cur in prev)) return prev; const n = { ...prev }; delete n[cur]; return n })
  }, [cur])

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
      if (holdRef.current) { deadlineMsRef.current += 1000; return }
      // Track per-question time
      setQTimes(prev => {
        const c = curRef.current
        return { ...prev, [c]: (prev[c] || 0) + 1 }
      })
      setTotalSpent(s => s + 1)
      autoMoveRef.current?.()

      // Authoritative overall remaining time against absolute deadline
      const curRemaining = Math.max(0, Math.ceil((deadlineMsRef.current - Date.now()) / 1000))
      setTotLeft(curRemaining)
      if (curRemaining <= 0) {
        doSubmit(true)
      }
    }, 1000)
    return () => clearInterval(t)
  }, [questions.length, doSubmit])

  const isQuestionAnswered = (targetQ, ans) => {
    if (ans === undefined || ans === null) return false
    if (targetQ?.question_type === 'numerical') return typeof ans === 'string' ? ans.trim() !== '' : true
    if (targetQ?.question_type === 'multi_correct') return Array.isArray(ans) ? ans.length > 0 : Boolean(ans)
    return true
  }

  const q        = questions[cur] || {}
  const statusOf = (i) => {
    const a = isQuestionAnswered(questions[i], answers[i])
    const m = marked.has(i)
    if (a && m) return 'ansmark'
    if (m) return 'mark'
    if (a) return 'ans'
    return visited.has(i) ? 'notans' : 'notvisited'
  }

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

  // Per-question clock: count down; at 0 keep the choice on screen (if it is a valid answer) and move on
  const autoMoveRef = useRef(null)
  autoMoveRef.current = () => {
    if (!autoNext || confirm || cur >= questions.length - 1) return
    if (qLeft > 1) { setQLeft(qLeft - 1); return }
    if (isQuestionAnswered(q, draft) && !(isNumerical && numErrors[cur])) {
      setAnswers(prev => ({ ...prev, [cur]: draft }))
    }
    setPalette(false)
    setCur(cur + 1)
  }
  const isLastQ = cur >= questions.length - 1

  const goTo = (i) => { setPalette(false); setCur(Math.max(0, Math.min(questions.length - 1, i))) }
  // On the last question there is no "next": the answer is saved and the student stays here
  const goNext = () => {
    if (cur + 1 < questions.length) { goTo(cur + 1); return }
    setHint('Saved. This is the last question: check the palette, then press SUBMIT.')
  }

  // Save the choice on screen as this question's answer. false = not saved (invalid numerical value)
  const saveDraft = () => {
    if (isNumerical && numErrors[cur]) { setHint(numErrors[cur]); return false }
    const has = isQuestionAnswered(q, draft)
    setAnswers(prev => {
      const next = { ...prev }
      if (has) next[cur] = draft
      else delete next[cur]
      return next
    })
    return true
  }
  const setMark = (on) => setMarked(m => {
    if (m.has(cur) === on) return m
    const n = new Set(m); on ? n.add(cur) : n.delete(cur); return n
  })

  const saveAndNext = () => {
    if (!saveDraft()) return
    setMark(false)
    goNext()
  }
  const saveAndMark = () => {
    if (!isQuestionAnswered(q, draft)) { setHint(`Choose an answer first, or use "${isLastQ ? 'Mark for Review' : 'Mark for Review & Next'}".`); return }
    if (!saveDraft()) return
    setMark(true)
    goNext()
  }
  const markAndNext = () => {
    if (!saveDraft()) return
    setMark(true)
    goNext()
  }
  const clearResponse = () => {
    setHint('')
    setNumErrors(prev => {
      const next = { ...prev }
      delete next[cur]
      return next
    })
    setDraft(undefined)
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
      setDraft(undefined)
      return
    }

    // Check invalid non-numeric characters
    if (/[^0-9.\-+]/.test(val)) {
      setNumErrors(prev => ({
        ...prev,
        [cur]: 'Please enter a valid numeric value without units or letters.',
      }))
      setDraft(val)
      return
    }

    // Check decimal points
    const parts = val.split('.')
    if (parts.length > 2) {
      setNumErrors(prev => ({
        ...prev,
        [cur]: 'Multiple decimal points are not allowed.',
      }))
      setDraft(val)
      return
    }

    if (parts.length === 2 && parts[1].length > 2) {
      setNumErrors(prev => ({
        ...prev,
        [cur]: 'Please enter a value with at most 2 decimal places.',
      }))
      setDraft(val)
      return
    }

    // Valid number with <= 2 decimals
    setNumErrors(prev => {
      const next = { ...prev }
      delete next[cur]
      return next
    })
    setDraft(val)
  }

  const negMarks = Number(q.negative_marks !== undefined ? q.negative_marks : 0)
  const posMarks = q.positive_marks !== undefined ? q.positive_marks : (q.marks !== undefined ? q.marks : 4)
  const typeName = isNumerical ? 'Numerical Value' : isMulti ? 'Multiple Choice Question (one or more correct)' : isMatch ? 'Matching List' : 'Multiple Choice Question'
  const lowTime = totLeft < 300
  const curItems = curSecQuestions.map((x, k) => ({ globalIndex: x.globalIndex, localIndex: k }))
  const stmtImg = !String(q.text || '').trim() && !q.diagram && !isMatch ? (q.question_image || q.qImage) : null
  const figImg = (q.diagram || ((q.question_image || q.qImage) && (String(q.text || '').trim() || isMatch))) ? (q.diagram || q.question_image || q.qImage) : null
  const draftList = Array.isArray(draft) ? draft : []

  const palette_ = (
    <Palette
      userName={userName}
      sectionName={curSecName}
      items={curItems}
      statusOf={statusOf}
      current={cur}
      onJump={goTo}
    />
  )

  return (
    <div className="qa-root cbt-root">
      <Lightbox src={lightbox} onClose={() => setLightbox(null)} />

      {/* ── Header: test name · candidate · time left ── */}
      <div className="cbt-head">
        <div className="cbt-head-title" title={quiz.title}>{quiz.title || 'Test'}</div>
        <div className="cbt-head-right">
          {tabSwitchCount > 0 && (
            <span className="cbt-strikes" title="Times you left the test (3 = auto-submit)">⚠ {tabSwitchCount}/3</span>
          )}
          {onAutosave && (
            <span aria-live="polite" className={`cbt-save cbt-save-${saveState.status}`}
              title="Saved answers are kept on this device at once and on the server every 30 seconds">
              {saveState.status === 'saving' && 'Saving…'}
              {saveState.status === 'saved' && `✓ Saved ${saveState.at ? saveState.at.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' }) : ''}`}
              {saveState.status === 'offline' && '⚠ Offline · saved on device'}
              {saveState.status === 'closed' && 'Time is over: submitting…'}
              {saveState.status === 'idle' && '✓ Saved on device'}
            </span>
          )}
          {screenMode === 'none' && (
            <span className="cbt-save cbt-save-offline" title="This phone did not allow keeping the screen on (Battery Saver?). Tap the screen now and then.">⚠ Screen may sleep</span>
          )}
          {autoNext && <div className={`cbt-time cbt-qtime${!isLastQ && qLeft <= 10 ? ' low' : ''}`}
            title={isLastQ ? 'Last question: no time limit for this question' : `Time for this question (${formatTime(qLimit)} each). At 0 you move to the next question; a choice on screen is saved.`}>
            <span className="cbt-time-l">This Question</span><span className="cbt-time-s" aria-hidden>Q</span>
            <span className="cbt-time-v timer-display">{isLastQ ? '—' : formatTime(qLeft)}</span>
          </div>}
          <div className={`cbt-time${lowTime ? ' low' : ''}`} title="Time left for the whole test">
            <span className="cbt-time-l">Time Left</span>
            <span className="cbt-time-v timer-display">{formatTime(totLeft)}</span>
          </div>
        </div>
      </div>

      {/* ── Section tabs ── */}
      <div className="cbt-tabs">
        <div className="cbt-tabs-scroll">
          {sectionsList.map(sec => (
            <button
              key={sec.name}
              type="button"
              className={`cbt-tab${curSecName === sec.name ? ' on' : ''}`}
              onClick={() => handleSectionSwitch(sec.name)}
              title={`${sec.name}: ${sec.answeredCount} of ${sec.totalCount} answered`}
            >
              {sec.name}
            </button>
          ))}
        </div>
        <button type="button" className="cbt-pal-btn" onClick={() => setPalette(true)} aria-label="Question palette">
          <LayoutGrid size={15} aria-hidden /> Q {localQIndex}/{totalInSec}
        </button>
      </div>

      <div className="cbt-body">
        {/* ── Question ── */}
        <div className="cbt-main">
          <div className="cbt-qinfo">
            <span>Question Type: <b>{typeName}</b></span>
            <span>Marks for correct answer: <b className="pos">{posMarks}</b> | Negative Marks: <b className="neg">{negMarks}</b></span>
          </div>
          <div className="cbt-qno">
            <span>Question No. {localQIndex}</span>
            {marked.has(cur) && <span className="cbt-qno-mark">Marked for Review</span>}
          </div>

          <div className="cbt-qscroll">
            {lockPerm === 'prompt' && (
              <div className="cbt-note cbt-note-ok">
                <span style={{ flex: 1, minWidth: 180 }}>Allow QuiZee to notice a locked screen, so locking your phone is never counted as leaving the test.</span>
                <button type="button" className="btn-sec" style={{ fontSize: 12, padding: '5px 12px' }} onClick={allowLockDetection}>Allow</button>
              </div>
            )}

            {submitError && (
              <div className="cbt-note cbt-note-err">
                <AlertTriangle size={18} color="#dc2626" aria-hidden />
                <span style={{ flex: 1 }}><b>Submission error.</b> {submitError} (Your answers remain safely stored.)</span>
                <button type="button" className="btn-pri" style={{ background: '#dc2626', padding: '6px 14px', fontSize: 12 }}
                  onClick={() => doSubmit(false)} disabled={isSubmitting}>
                  {isSubmitting ? 'Retrying…' : 'Retry Submit'}
                </button>
              </div>
            )}

            {/* Statement (text, or the statement exactly as printed when it is maths / a table) */}
            {stmtImg ? (
              <img src={stmtImg} alt={`Question ${localQIndex}`} className="cbt-stmt-img" onClick={() => setLightbox(stmtImg)} />
            ) : (
              <p className="cbt-stmt">{q.text}</p>
            )}

            {figImg && (
              <div className="cbt-fig">
                {isMatch && <div className="cbt-fig-l"><Table2 size={14} aria-hidden /> Matching table</div>}
                <img src={figImg} alt={isMatch ? 'Matching table' : 'Figure'} onClick={() => setLightbox(figImg)}
                  style={{ maxHeight: isMatch ? 380 : 300 }} />
              </div>
            )}

            {isNumerical ? (
              <div className="cbt-num">
                <label htmlFor="cbt-num-in">Enter your answer:</label>
                <input
                  id="cbt-num-in"
                  type="text"
                  inputMode="decimal"
                  autoComplete="off"
                  value={draft !== undefined && draft !== null ? draft : ''}
                  onChange={handleNumericalInput}
                  className={numErrors[cur] ? 'bad' : ''}
                />
                {numErrors[cur] ? (
                  <div className="cbt-num-err"><AlertTriangle size={14} aria-hidden /> {numErrors[cur]}</div>
                ) : (
                  <div className="cbt-num-help">Integer or decimal, at most 2 decimal places. No units.</div>
                )}
              </div>
            ) : (
              <div className="cbt-opts" role={isMulti ? 'group' : 'radiogroup'}>
                {(q.options || []).map((opt, oi) => {
                  const sel = isMulti ? draftList.includes(oi) : draft === oi
                  const isImg = opt && typeof opt === 'object' && opt.type === 'image'
                  const pick = () => {
                    setHint('')
                    if (!isMulti) { setDraft(oi); return }
                    const next = sel ? draftList.filter(x => x !== oi) : [...draftList, oi].sort((a, b) => a - b)
                    setDraft(next.length ? next : undefined)
                  }
                  return (
                    <label key={oi} className={`cbt-opt${sel ? ' sel' : ''}`}>
                      <input
                        type={isMulti ? 'checkbox' : 'radio'}
                        name={`q-${cur}`}
                        checked={sel}
                        onChange={pick}
                      />
                      <span className="cbt-opt-l">{LABELS[oi]}.</span>
                      {isImg ? (
                        <img src={opt.src} alt={`Option ${LABELS[oi]}`} className="cbt-opt-img"
                          onClick={e => { e.preventDefault(); pick() }}
                          onDoubleClick={e => { e.preventDefault(); setLightbox(opt.src) }} />
                      ) : (
                        <span className="cbt-opt-t">{typeof opt === 'object' ? opt.text : opt}</span>
                      )}
                    </label>
                  )
                })}
              </div>
            )}
            {isMulti && (
              <div className="cbt-multi-help">
                One or more options may be correct. Full marks: all correct options chosen; +1 for each correct option
                when not all are chosen and none is wrong; any wrong option: {negMarks > 0 ? `−${negMarks}` : '0'}.
              </div>
            )}
          </div>

          {/* ── Buttons (same order and colours as the JEE Main CBT) ── */}
          <div className="cbt-actions">
            {hint && <div className="cbt-hint" role="status">{hint}</div>}
            <div className="cbt-row">
              <button type="button" className="cbt-btn green" onClick={saveAndNext}>{isLastQ ? 'SAVE' : <>SAVE &amp; NEXT</>}</button>
              <button type="button" className="cbt-btn white" onClick={clearResponse}>CLEAR</button>
              <button type="button" className="cbt-btn orange" onClick={saveAndMark}>SAVE &amp; MARK FOR REVIEW</button>
              <button type="button" className="cbt-btn blue" onClick={markAndNext}>{isLastQ ? 'MARK FOR REVIEW' : <>MARK FOR REVIEW &amp; NEXT</>}</button>
            </div>
            <div className="cbt-row cbt-row2">
              <button type="button" className="cbt-btn white" onClick={() => goTo(cur - 1)} disabled={cur === 0}>&lt;&lt; BACK</button>
              {!isLastQ && <button type="button" className="cbt-btn white" onClick={() => goTo(cur + 1)}>NEXT &gt;&gt;</button>}
              <button type="button" className="cbt-btn submit" onClick={() => setConfirm(true)} disabled={isSubmitting}>
                {isSubmitting ? 'SUBMITTING…' : 'SUBMIT'}
              </button>
            </div>
          </div>
        </div>

        {/* ── Palette: right column on a computer, a drawer on a phone ── */}
        <aside className="cbt-side">{palette_}</aside>
      </div>

      {palette && (
        <>
          <div className="cbt-drawer-ov" onClick={() => setPalette(false)} />
          <div className="cbt-drawer" role="dialog" aria-label="Question palette">
            <button type="button" className="cbt-drawer-x" onClick={() => setPalette(false)} aria-label="Close"><X size={20} /></button>
            {palette_}
          </div>
        </>
      )}

      {diagOn() && <DiagPanel lockPerm={lockPerm} />}

      {/* ── Confirm submit: section-wise summary, as in the JEE Main CBT ── */}
      {confirm && (() => {
        const rows = sectionsList.map(sec => {
          const c = { ans: 0, notans: 0, notvisited: 0, mark: 0, ansmark: 0 }
          sec.questions.forEach(x => { c[statusOf(x.globalIndex)] += 1 })
          return { name: sec.name, total: sec.totalCount, ...c }
        })
        return (
          <div style={{ position:'fixed',inset:0,background:'rgba(10,10,25,.58)',display:'flex',alignItems:'center',justifyContent:'center',zIndex:400,padding:12 }}>
            <div className="cbt-confirm">
              <div style={{ textAlign:'center', marginBottom:8, color:'#1d4ed8' }}><ClipboardCheck size={34} aria-hidden /></div>
              <h3>Exam Summary</h3>
              <div className="cbt-sum-wrap">
                <table className="cbt-sum">
                  <thead>
                    <tr><th>Section</th><th>Questions</th><th>Answered</th><th>Not Answered</th><th>Marked for Review</th><th>Answered &amp; Marked</th><th>Not Visited</th></tr>
                  </thead>
                  <tbody>
                    {rows.map(r => (
                      <tr key={r.name}><td>{r.name}</td><td>{r.total}</td><td>{r.ans}</td><td>{r.notans}</td><td>{r.mark}</td><td>{r.ansmark}</td><td>{r.notvisited}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="cbt-sum-q">Are you sure you want to submit the test? Answered &amp; Marked for Review questions are evaluated; an unsaved choice is not.</p>
              <div style={{ display:'flex', gap:9, marginTop:14 }}>
                <button className="btn-sec" style={{ flex:1 }} onClick={() => setConfirm(false)} disabled={isSubmitting}>No, go back</button>
                <button className="cbt-btn submit" style={{ flex:1 }} onClick={() => { setConfirm(false); doSubmit(false) }} disabled={isSubmitting}>
                  {isSubmitting ? 'Submitting…' : 'Yes, submit'}
                </button>
              </div>
            </div>
          </div>
        )
      })()}

      {/* ── Tab Switch Warning Modal (Strikes 1, 2, 3) ── */}
      {fsMode && !inFs && !tabWarningModal && !confirm && !submittedRef.current && (
        <div role="alert" style={{ position:'fixed', left:'50%', top:150, transform:'translateX(-50%)', zIndex:450, background:'#111827', color:'#fff', borderRadius:14, padding:'10px 14px', display:'flex', gap:12, alignItems:'center', boxShadow:'0 12px 30px rgba(0,0,0,.3)', width:'min(520px, calc(100% - 24px))', boxSizing:'border-box' }}>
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
