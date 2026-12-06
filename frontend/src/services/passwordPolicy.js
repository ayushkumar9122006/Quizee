// Same rules as backend/utils/password_policy.py (same list: src/data/common-passwords.json).
import DATA from '../data/common-passwords.json'

const COMMON = new Set(DATA.passwords)
const WORDS = new Set(DATA.words)
export const MIN_LEN = 8

/** null when the password is allowed, else the message to show. */
export function passwordProblem(password, email = '', name = '') {
  const pw = password || ''
  const low = pw.toLowerCase()
  if (pw.length < MIN_LEN) return `You cannot use this password: use at least ${MIN_LEN} characters.`
  if (pw.length > 100) return 'You cannot use this password: use at most 100 characters.'
  if (!/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return 'You cannot use this password: use at least one letter and one number.'
  const letters = low.replace(/[^a-z]/g, '')
  if (COMMON.has(low) || WORDS.has(letters) || new Set(low).size <= 2)
    return 'You cannot use this password: it is too common and easy to guess. Please choose another.'
  const local = (email || '').split('@')[0].toLowerCase()
  const localLetters = local.replace(/[^a-z]/g, '')
  if ((local.length >= 4 && low.includes(local)) || (localLetters.length >= 4 && letters === localLetters))
    return 'You cannot use this password: it is too close to your email. Please choose another.'
  for (const part of (name || '').toLowerCase().split(/\s+/))
    if (part.length >= 4 && letters === part)
      return 'You cannot use this password: it is too close to your name. Please choose another.'
  return null
}

/** 0 = not allowed, 1 = OK, 2 = strong */
export function passwordStrength(password, email, name) {
  if (passwordProblem(password, email, name)) return 0
  const kinds = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter(r => r.test(password)).length
  return password.length >= 12 || (password.length >= 10 && kinds >= 3) || kinds === 4 ? 2 : 1
}
