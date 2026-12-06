// Question palette in the style of the JEE Main computer-based test:
// legend with counts + numbered buttons whose shape / colour show the status.

export const STATUS_LABELS = {
  notvisited: 'Not Visited',
  notans: 'Not Answered',
  ans: 'Answered',
  mark: 'Marked for Review',
  ansmark: 'Answered & Marked for Review (will be considered for evaluation)',
}

export function StatusBadge({ status, children, current = false, onClick, title, size = 'md' }) {
  const Tag = onClick ? 'button' : 'span'
  return (
    <Tag
      type={onClick ? 'button' : undefined}
      className={`cbt-st cbt-st-${status} cbt-st-${size}${current ? ' cbt-st-cur' : ''}`}
      onClick={onClick}
      title={title}
      aria-label={title}
    >
      {children}
      {status === 'ansmark' && <span className="cbt-st-tick" aria-hidden>✓</span>}
    </Tag>
  )
}

/**
 * questions: [{ globalIndex, localIndex }] of the current section
 * statusOf(globalIndex) → 'notvisited' | 'notans' | 'ans' | 'mark' | 'ansmark'
 */
export default function Palette({ userName, sectionName, items, statusOf, current, onJump }) {
  const counts = { ans: 0, notans: 0, notvisited: 0, mark: 0, ansmark: 0 }
  items.forEach(it => { counts[statusOf(it.globalIndex)] += 1 })
  const initial = (userName || 'S').trim().charAt(0).toUpperCase()

  return (
    <div className="cbt-pal">
      <div className="cbt-cand">
        <div className="cbt-cand-photo" aria-hidden>{initial}</div>
        <div className="cbt-cand-name">{userName || 'Candidate'}</div>
      </div>

      <div className="cbt-legend">
        <div><StatusBadge status="ans" size="sm">{counts.ans}</StatusBadge><span>Answered</span></div>
        <div><StatusBadge status="notans" size="sm">{counts.notans}</StatusBadge><span>Not Answered</span></div>
        <div><StatusBadge status="notvisited" size="sm">{counts.notvisited}</StatusBadge><span>Not Visited</span></div>
        <div><StatusBadge status="mark" size="sm">{counts.mark}</StatusBadge><span>Marked for Review</span></div>
        <div className="cbt-legend-wide">
          <StatusBadge status="ansmark" size="sm">{counts.ansmark}</StatusBadge>
          <span>Answered &amp; Marked for Review (will be considered for evaluation)</span>
        </div>
      </div>

      <div className="cbt-pal-title">{sectionName}</div>
      <div className="cbt-pal-sub">Choose a Question</div>
      <div className="cbt-pal-grid">
        {items.map(it => {
          const st = statusOf(it.globalIndex)
          return (
            <StatusBadge
              key={it.globalIndex}
              status={st}
              current={it.globalIndex === current}
              onClick={() => onJump(it.globalIndex)}
              title={`Question ${it.localIndex + 1}: ${STATUS_LABELS[st]}`}
            >
              {it.localIndex + 1}
            </StatusBadge>
          )
        })}
      </div>
    </div>
  )
}
