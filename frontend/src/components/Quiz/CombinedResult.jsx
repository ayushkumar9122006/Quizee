/** JEE Advanced: Paper 1 + Paper 2 combined score and rank, shown on either paper's result page. */
import { useEffect, useState } from 'react'
import { Layers } from 'lucide-react'
import { getCombinedResult } from '../../services/quizService.js'

export default function CombinedResult({ quizId }) {
  const [d, setD] = useState(null)
  useEffect(() => {
    if (quizId) getCombinedResult(quizId).then(setD).catch(() => setD(null))
  }, [quizId])
  if (!d || !d.linked) return null
  return (
    <div style={{ margin: '0 0 18px', padding: '14px 18px', borderRadius: 16, background: '#fdf2f8', border: '1.5px solid #fbcfe8' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 800, color: '#9d174d', fontSize: 15, marginBottom: 6 }}>
        <Layers size={18} aria-hidden /> JEE Advanced: Paper 1 + Paper 2
      </div>
      <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', fontSize: 13, color: '#831843', marginBottom: d.complete ? 8 : 0 }}>
        {d.papers.map(p => (
          <span key={p.quiz_id}>Paper {p.paper_no}: <b>{p.score == null ? 'not written yet' : `${p.score} / ${p.total_marks}`}</b></span>
        ))}
      </div>
      {d.complete ? (
        <div style={{ display: 'flex', gap: 18, flexWrap: 'wrap', alignItems: 'baseline' }}>
          <span style={{ fontSize: 28, fontWeight: 900, color: '#9d174d', fontVariantNumeric: 'tabular-nums' }}>{d.score} <span style={{ fontSize: 15, fontWeight: 700 }}>/ {d.total_marks}</span></span>
          <span style={{ fontSize: 14, color: '#831843' }}>Rank <b style={{ fontSize: 18 }}>#{d.rank}</b> of {d.participants} · {d.percentile} percentile · topper {d.topper_score}</span>
        </div>
      ) : (
        <div style={{ fontSize: 12.5, color: '#9d174d' }}>Write both papers to see your combined score and rank.</div>
      )}
    </div>
  )
}
