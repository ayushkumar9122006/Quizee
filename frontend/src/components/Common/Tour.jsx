// Guided tour: dims the page, highlights one element at a time and explains it.
// steps: [{ target: CSS selector or null (centred card), title, text }]
// Steps whose target is not on the page (e.g. a button hidden on phones) are skipped.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'

const PAD = 8

function findTarget(sel) {
  if (!sel) return null
  for (const s of [].concat(sel)) {
    const el = Array.from(document.querySelectorAll(s)).find(e => {
      const r = e.getBoundingClientRect()
      return r.width > 0 && r.height > 0
    })
    if (el) return el
  }
  return null
}

export default function Tour({ steps, onClose, startLabel = null }) {
  const usable = steps.filter(s => !s.target || findTarget(s.target))
  const [i, setI] = useState(0)
  const [rect, setRect] = useState(null)
  const cardRef = useRef(null)
  const [cardPos, setCardPos] = useState({ top: 0, left: 0 })
  const step = usable[i]
  const last = i === usable.length - 1

  const measure = useCallback(() => {
    const el = step && findTarget(step.target)
    if (!el) { setRect(null); return }
    const r = el.getBoundingClientRect()
    setRect({ top: r.top - PAD, left: r.left - PAD, width: r.width + PAD * 2, height: r.height + PAD * 2 })
  }, [step])

  // Bring the element into view, then measure it
  useEffect(() => {
    const el = step && findTarget(step.target)
    if (el) {
      const r = el.getBoundingClientRect()
      if (r.top < 70 || r.bottom > window.innerHeight - 200) el.scrollIntoView({ block: 'center', behavior: 'instant' })
    }
    measure()
    const t = setTimeout(measure, 120)
    window.addEventListener('resize', measure)
    window.addEventListener('scroll', measure, true)
    return () => { clearTimeout(t); window.removeEventListener('resize', measure); window.removeEventListener('scroll', measure, true) }
  }, [step, measure])

  // Place the text card below the element, else above, else centred
  useLayoutEffect(() => {
    const card = cardRef.current
    if (!card) return
    const vw = window.innerWidth, vh = window.innerHeight
    const cw = card.offsetWidth, ch = card.offsetHeight
    if (!rect) { setCardPos({ top: Math.max(16, (vh - ch) / 2), left: Math.max(16, (vw - cw) / 2) }); return }
    let top = rect.top + rect.height + 12
    if (top + ch > vh - 12) top = rect.top - ch - 12
    if (top < 12) top = Math.max(12, Math.min(vh - ch - 12, rect.top + rect.height / 2 - ch / 2))
    const left = Math.min(vw - cw - 12, Math.max(12, rect.left + rect.width / 2 - cw / 2))
    setCardPos({ top, left })
  }, [rect, i])

  useEffect(() => {
    const onKey = e => {
      if (e.key === 'Escape') onClose('skip')
      if (e.key === 'ArrowRight') last ? onClose('done') : setI(n => n + 1)
      if (e.key === 'ArrowLeft') setI(n => Math.max(0, n - 1))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [last, onClose])

  useEffect(() => { cardRef.current?.querySelector('.tour-next')?.focus() }, [i])

  if (!step) return null
  return (
    <div className="tour" role="dialog" aria-modal="true" aria-labelledby="tour-title">
      {rect
        ? <div className="tour-hole" style={{ top: rect.top, left: rect.left, width: rect.width, height: rect.height }} />
        : <div className="tour-dim" />}
      <div className="tour-block" onClick={e => e.stopPropagation()} />
      <div ref={cardRef} className="tour-card" style={{ top: cardPos.top, left: cardPos.left }}>
        <button type="button" className="tour-x" aria-label="Close the tour" onClick={() => onClose('skip')}><X size={16} /></button>
        <div className="tour-count">{i + 1} of {usable.length}</div>
        <h3 id="tour-title" className="tour-title">{step.title}</h3>
        <p className="tour-text">{step.text}</p>
        <div className="tour-btns">
          {i === 0
            ? <button type="button" className="btn-ghost" onClick={() => onClose('skip')}>Skip tour</button>
            : <button type="button" className="btn-sec tour-back" onClick={() => setI(i - 1)}>Back</button>}
          <button type="button" className="btn-pri tour-next" onClick={() => (last ? onClose('done') : setI(i + 1))}>
            {last ? (startLabel || 'Finish') : 'Next'}
          </button>
        </div>
      </div>
    </div>
  )
}

/** Has this student already seen this tour? (kept on this device) */
export function tourSeen(name, userId) {
  try { return localStorage.getItem(`quizee_tour_${name}_${userId || 'anon'}`) === '1' } catch { return true }
}
export function markTourSeen(name, userId) {
  try { localStorage.setItem(`quizee_tour_${name}_${userId || 'anon'}`, '1') } catch {}
}
