// Urgent notices are shown in full on the student home page (no need to open the Notice Board).
// They stay there until the admin changes the priority, turns the notice off / deletes it, or it expires.
import { useEffect, useState } from 'react'
import { AlertTriangle, Paperclip } from 'lucide-react'
import { getStudentNotices, markNoticesRead } from '../../services/noticeService.js'

export default function UrgentNotices({ refreshKey = 0 }) {
  const [notices, setNotices] = useState([])

  useEffect(() => {
    let alive = true
    getStudentNotices()
      .then(list => {
        if (!alive) return
        const urgent = (list || []).filter(n => n.priority === 'urgent')
        setNotices(urgent)
        const unread = urgent.filter(n => !n.is_read).map(n => n.id)
        if (unread.length) markNoticesRead(unread).catch(() => {})
      })
      .catch(() => {})
    return () => { alive = false }
  }, [refreshKey])

  if (!notices.length) return null

  return (
    <div className="urgent-notices" role="region" aria-label="Urgent notices">
      {notices.map(n => (
        <div key={n.id} className="urgent-notice">
          <div className="urgent-notice-head">
            <AlertTriangle size={18} aria-hidden />
            <span className="urgent-notice-tag">URGENT</span>
            <strong className="urgent-notice-title">{n.title}</strong>
          </div>
          <p className="urgent-notice-body">{n.content}</p>
          <div className="urgent-notice-foot">
            {n.attachment_url && (
              <a href={n.attachment_url} target="_blank" rel="noopener noreferrer" className="urgent-notice-file">
                <Paperclip size={13} aria-hidden /> {n.attachment_name || 'View Attachment'} ↗
              </a>
            )}
            <span className="urgent-notice-date">
              {new Date(n.created_at + (String(n.created_at).endsWith('Z') ? '' : 'Z')).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}
            </span>
          </div>
        </div>
      ))}
    </div>
  )
}
