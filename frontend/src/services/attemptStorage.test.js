import { describe, it, expect, vi } from 'vitest'
import { attemptKey, readAttempt, writeAttempt, clearAttempt, resumableSeconds } from './attemptStorage.js'

describe('attemptStorage', () => {
  it('keeps each student and each test apart', () => {
    writeAttempt('u1', 'q1', 'answers', { 0: 2 })
    expect(readAttempt('u1', 'q1', 'answers')).toEqual({ 0: 2 })
    expect(readAttempt('u2', 'q1', 'answers', 'none')).toBe('none')
    expect(readAttempt('u1', 'q2', 'answers', 'none')).toBe('none')
    expect(attemptKey(null, 'q1', 'cur')).toBe('quizee_attempt_anon_q1_cur')
  })
  it('returns the fallback for broken saved data', () => {
    localStorage.setItem(attemptKey('u1', 'q1', 'answers'), '{not json')
    expect(readAttempt('u1', 'q1', 'answers', {})).toEqual({})
  })
  it('clearAttempt removes every field, including visited and order, and old unscoped keys', () => {
    for (const f of ['deadline', 'answers', 'cur', 'marked', 'qtimes', 'spent', 'tab_switches', 'visited', 'order'])
      writeAttempt('u1', 'q1', f, 1)
    localStorage.setItem('quizee_attempt_q1_answers', '{}')
    writeAttempt('u1', 'other', 'answers', { 0: 1 })
    clearAttempt('u1', 'q1')
    expect(Object.keys(localStorage).filter(k => k.includes('_q1_'))).toEqual([])
    expect(readAttempt('u1', 'other', 'answers')).toEqual({ 0: 1 })
  })
  it('resumableSeconds counts down to the saved deadline', () => {
    vi.spyOn(Date, 'now').mockReturnValue(1_000_000)
    expect(resumableSeconds('u1', 'q1')).toBe(0)
    writeAttempt('u1', 'q1', 'deadline', 1_000_000 + 90_500)
    expect(resumableSeconds('u1', 'q1')).toBe(90)
    writeAttempt('u1', 'q1', 'deadline', 999_000)
    expect(resumableSeconds('u1', 'q1')).toBe(0)
  })
})
