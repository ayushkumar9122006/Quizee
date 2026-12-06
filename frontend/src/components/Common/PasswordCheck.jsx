// Live check under a new-password field: "You cannot use this password: …" or Good / Strong.
import { passwordProblem, passwordStrength } from '../../services/passwordPolicy.js'

const LEVELS = [
  { label: 'Not allowed', color: '#dc2626', width: '33%' },
  { label: 'Good', color: '#d97706', width: '66%' },
  { label: 'Strong', color: '#16a34a', width: '100%' },
]

export default function PasswordCheck({ password, email, name }) {
  if (!password) {
    return <p className="pw-check-hint">At least 8 characters with a letter and a number. Avoid common passwords, your name or email.</p>
  }
  const problem = passwordProblem(password, email, name)
  const lv = LEVELS[passwordStrength(password, email, name)]
  return (
    <div className="pw-check" aria-live="polite">
      <div className="pw-check-bar"><span style={{ width: lv.width, background: lv.color }} /></div>
      <p className="pw-check-text" style={{ color: lv.color }}>{problem || `${lv.label} password`}</p>
    </div>
  )
}
