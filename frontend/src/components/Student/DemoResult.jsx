// Result of the built-in demo test (nothing is saved on the server).
import { CheckCircle2, XCircle, MinusCircle, RotateCcw, Home, Info } from 'lucide-react'

const ICON = {
  correct: <CheckCircle2 size={18} color="#16a34a" aria-label="Correct" />,
  wrong: <XCircle size={18} color="#dc2626" aria-label="Wrong" />,
  skipped: <MinusCircle size={18} color="#94a3b8" aria-label="Not answered" />,
}

export default function DemoResult({ result, onHome, onRetry }) {
  const { score, max, correct, wrong, skipped, rows } = result
  return (
    <div className="demo-res">
      <div className="demo-res-card">
        <p className="demo-res-eyebrow">Demo test result</p>
        <div className="demo-res-score">{score} <span>/ {max}</span></div>
        <div className="demo-res-counts">
          <span className="ok">{correct} correct</span>
          <span className="bad">{wrong} wrong</span>
          <span className="skip">{skipped} not answered</span>
        </div>
        <p className="demo-res-note">
          <Info size={14} aria-hidden /> This was practice only: it is not saved, has no rank and does not count in My Progress.
          Real tests use the same screen; JEE Main tests use the same marking (+4 for correct, −1 for a wrong choice, 0 for a wrong number).
        </p>
        <div className="demo-res-btns">
          <button type="button" className="btn-pri" onClick={onHome}><Home size={16} aria-hidden /> Go to my tests</button>
          <button type="button" className="btn-sec" onClick={onRetry}><RotateCcw size={16} aria-hidden /> Try the demo again</button>
        </div>
      </div>

      <h3 className="demo-res-h">Answers</h3>
      {rows.map(r => (
        <div key={r.n} className={`demo-res-q ${r.status}`}>
          <div className="demo-res-q-head">
            {ICON[r.status]} <strong>Q{r.n}</strong> <span className="demo-res-sec">{r.section}</span>
          </div>
          <p className="demo-res-q-text">{r.text}</p>
          <div className="demo-res-q-ans">
            <span>Your answer: <b>{r.yours}</b></span>
            <span>Correct: <b>{r.right}</b></span>
          </div>
          <p className="demo-res-q-exp">{r.explanation}</p>
        </div>
      ))}
    </div>
  )
}
