/**
 * Phone / tablet back (swipe-back gesture, Android back button) inside the app.
 *
 * Screens are plain React state, so without this the browser history had a single entry and
 * "back" closed the installed app. Every screen change now adds a history entry, and back returns
 * to the previous screen. Going Home by a button jumps back to the first entry, so the next
 * back from Home leaves the app as usual.
 *
 *   stay:      screens that back must not leave (the running test); the entry is put back
 *   replaceOn: screens reached from these replace the entry (results replace the test,
 *              so back from results goes to where the test was started, never into the test)
 *   confirm:   {screen: message}: back asks first (unsaved admin work)
 *   skip:      screens that are never a back target (back lands on Home instead)
 */
import { useEffect, useRef } from 'react'

const KEY = 'qzScreen'
const DEPTH = 'qzDepth'

export function useBackNav(screen, setScreen, {
  home = 'home', enabled = true, stay = [], replaceOn = [], confirm = {}, skip = [], scope = 'app',
} = {}) {
  const cur = useRef(screen)
  const prev = useRef(screen)
  const fromPop = useRef(false)
  const opts = useRef({})
  opts.current = { home, stay, confirm, skip, scope, setScreen }

  // first entry of this app part
  useEffect(() => {
    if (!enabled) return
    const st = window.history.state || {}
    if (st[KEY] === undefined || st.qzScope !== scope) {
      window.history.replaceState({ ...st, [KEY]: screen, [DEPTH]: 0, qzScope: scope }, '')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, scope])

  // a screen change by a button → history entry
  useEffect(() => {
    const before = prev.current
    prev.current = screen
    cur.current = screen
    if (!enabled) return
    if (fromPop.current) { fromPop.current = false; return }
    const st = window.history.state || {}
    if (st[KEY] === screen && st.qzScope === scope) return
    const depth = st.qzScope === scope ? (st[DEPTH] || 0) : 0
    if (screen === home) {
      if (depth > 0) { fromPop.current = true; window.history.go(-depth) }
      else window.history.replaceState({ ...st, [KEY]: home, [DEPTH]: 0, qzScope: scope }, '')
      return
    }
    const entry = { [KEY]: screen, qzScope: scope }
    if (replaceOn.includes(before)) window.history.replaceState({ ...entry, [DEPTH]: depth }, '')
    else window.history.pushState({ ...entry, [DEPTH]: depth + 1 }, '')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [screen, enabled])

  useEffect(() => {
    if (!enabled) return
    const onPop = e => {
      const { home, stay, confirm, skip, scope, setScreen } = opts.current
      const now = cur.current
      const st = e.state || {}
      if (stay.includes(now) || (confirm[now] && !window.confirm(confirm[now]))) {
        // put the entry back and stay where we are
        window.history.pushState({ [KEY]: now, [DEPTH]: (st.qzScope === scope ? st[DEPTH] || 0 : 0) + 1, qzScope: scope }, '')
        fromPop.current = false
        return
      }
      if (st.qzScope !== scope || st[KEY] === undefined) return   // before the app's first entry
      let target = st[KEY]
      if (skip.includes(target) || stay.includes(target)) {
        target = home
        window.history.replaceState({ ...st, [KEY]: home }, '')
      }
      if (target === now) { fromPop.current = false; return }
      fromPop.current = true
      setScreen(target)
    }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [enabled])
}
