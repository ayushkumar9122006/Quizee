/**
 * Helpers that keep a test fair on phones:
 *  - Screen Wake Lock: the screen never sleeps while a test is open.
 *  - Locked-screen detection (Idle Detection API, Chrome on Android / desktop):
 *    lets the test page tell "the student locked the phone" apart from
 *    "the student switched to another app". Needs a one-time permission.
 *    Not available on iPhone; there the wake lock keeps the screen on instead.
 */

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
export async function watchScreenLock(onLocked) {
  if ((await lockDetectionState()) !== 'granted') return () => {}
  try {
    const ctrl = new AbortController()
    const detector = new window.IdleDetector()
    detector.addEventListener('change', () => {
      if (detector.screenState === 'locked') onLocked()
    })
    await detector.start({ threshold: 60000, signal: ctrl.signal })
    return () => ctrl.abort()
  } catch {
    return () => {}
  }
}
