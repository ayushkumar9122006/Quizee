/**
 * Helpers that keep a test fair on phones:
 *  - Screen Wake Lock: the screen never sleeps while a test is open.
 *  - Locked-screen detection (Idle Detection API, Chrome on Android / desktop):
 *    lets the test page tell "the student locked the phone" apart from
 *    "the student switched to another app". Needs a one-time permission.
 *    Not available on iPhone; there the wake lock keeps the screen on instead.
 */

// 2-second black, silent video. Playing it on a loop keeps the screen on where the
// Wake Lock API is missing or refused (iPhone home-screen app, Battery Saver).
const KEEP_AWAKE_MP4 = 'data:video/mp4;base64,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aHJvbWFfbWU9MSB0cmVsbGlzPTEgOHg4ZGN0PTAgY3FtPTAgZGVhZHpvbmU9MjEsMTEgZmFzdF9wc2tpcD0xIGNocm9tYV9xcF9vZmZzZXQ9LTQgdGhyZWFkcz0xIGxvb2thaGVhZF90aHJlYWRzPTEgc2xpY2VkX3RocmVhZHM9MCBucj0wIGRlY2ltYXRlPTEgaW50ZXJsYWNlZD0wIGJsdXJheV9jb21wYXQ9MCBjb25zdHJhaW5lZF9pbnRyYT0wIGJmcmFtZXM9MCB3ZWlnaHRwPTAga2V5aW50PTI1MCBrZXlpbnRfbWluPTEgc2NlbmVjdXQ9NDAgaW50cmFfcmVmcmVzaD0wIHJjX2xvb2thaGVhZD00MCByYz1jcmYgbWJ0cmVlPTEgY3JmPTIzLjAgcWNvbXA9MC42MCBxcG1pbj0wIHFwbWF4PTY5IHFwc3RlcD00IGlwX3JhdGlvPTEuNDAgYXE9MToxLjIwAIAAAAAPZYiEBfOf//8PRQABV5+AARggBwEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcAAAAHQZo4C+c6gAEYIAcBGCAHARggBwEYIAcBGCAHARggBwEYIAcBGCAH'

export function wakeLockSupported() {
  return typeof navigator !== 'undefined' && 'wakeLock' in navigator
}

/** Ask for a screen wake lock. Resolves to the lock or null. */
export async function requestWakeLock() {
  if (!wakeLockSupported() || document.visibilityState !== 'visible') return null
  try {
    return await navigator.wakeLock.request('screen')
  } catch {
    return null
  }
}

/**
 * Keep the screen on until stop() is called.
 * Tries the Wake Lock API; if that is missing or refused, plays a tiny silent
 * video on a loop. Re-tries whenever the page is shown again or tapped.
 * onMode(mode) reports 'wakelock' | 'video' | 'none' so the page can show it.
 */
export function keepScreenOn(onMode = () => {}) {
  let lock = null
  let video = null
  let stopped = false
  let mode = ''
  const setMode = m => { if (m !== mode) { mode = m; onMode(m) } }

  const startVideo = () => {
    if (!video) {
      video = document.createElement('video')
      video.setAttribute('playsinline', '')
      video.setAttribute('muted', '')
      video.setAttribute('aria-hidden', 'true')
      video.muted = true
      video.loop = true
      video.src = KEEP_AWAKE_MP4
      Object.assign(video.style, { position: 'fixed', left: '0', bottom: '0', width: '2px', height: '2px', opacity: '0.01', pointerEvents: 'none', zIndex: '-1' })
      document.body.appendChild(video)
    }
    const p = video.play()
    if (p && p.then) p.then(() => { if (!lock) setMode('video') }).catch(() => { if (!lock) setMode('none') })
    else if (!lock) setMode('video')
  }

  const acquire = async () => {
    if (stopped || document.visibilityState !== 'visible') return
    if (lock) return
    const l = await requestWakeLock()
    if (stopped) { if (l) l.release().catch(() => {}); return }
    if (l) {
      lock = l
      l.addEventListener('release', () => { if (lock === l) lock = null })
      if (video) video.pause()
      setMode('wakelock')
    } else {
      startVideo()
    }
  }

  const onVis = () => { if (document.visibilityState === 'visible') acquire() }
  // a tap is a user gesture: lets the video start where autoplay was blocked
  const onTap = () => { if (!lock) acquire() }
  document.addEventListener('visibilitychange', onVis)
  document.addEventListener('pointerdown', onTap, true)
  acquire()

  return function stop() {
    stopped = true
    document.removeEventListener('visibilitychange', onVis)
    document.removeEventListener('pointerdown', onTap, true)
    if (lock) lock.release().catch(() => {})
    lock = null
    if (video) { video.pause(); video.remove(); video = null }
  }
}

export function lockDetectionSupported() {
  return typeof window !== 'undefined' && 'IdleDetector' in window
}

/** 'granted' | 'denied' | 'prompt' | 'unsupported' */
export async function lockDetectionState() {
  if (!lockDetectionSupported()) return 'unsupported'
  try {
    const st = await navigator.permissions.query({ name: 'idle-detection' })
    return st.state
  } catch {
    return 'unsupported'
  }
}

/** Must be called from a click. Resolves to 'granted' | 'denied' | 'unsupported'. */
export async function requestLockDetection() {
  if (!lockDetectionSupported()) return 'unsupported'
  try {
    return await window.IdleDetector.requestPermission()
  } catch {
    return 'denied'
  }
}

/**
 * Calls onLocked() each time the screen locks. Returns a stop() function.
 * Does nothing (and never prompts) unless permission was already granted.
 */
export async function watchScreenLock(onLocked, onChange = null) {
  if ((await lockDetectionState()) !== 'granted') return () => {}
  try {
    const ctrl = new AbortController()
    const detector = new window.IdleDetector()
    let last = null
    detector.addEventListener('change', () => {
      // "locked" is the signal; "unlocked" after a lock also proves the screen was locked
      // (on some phones the "locked" event is held back until the screen comes on again)
      onChange?.(detector.screenState, detector.userState)
      if (detector.screenState === 'locked' || (last === 'locked' && detector.screenState === 'unlocked')) onLocked()
      last = detector.screenState
    })
    await detector.start({ threshold: 60000, signal: ctrl.signal })
    last = detector.screenState
    return () => ctrl.abort()
  } catch {
    return () => {}
  }
}
