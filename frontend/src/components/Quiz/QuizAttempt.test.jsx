import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent, waitFor, cleanup, act } from '@testing-library/react'
import QuizAttempt from './QuizAttempt.jsx'
import { writeAttempt } from '../../services/attemptStorage.js'

// Three questions: Maths single choice, Physics single choice, Chemistry numerical
const QUESTIONS = [
  { id: 'qa', section: 'Mathematics', subject: 'Mathematics', text: 'Maths question one', question_type: 'single_correct',
    options: ['m-A', 'm-B', 'm-C', 'm-D'], positive_marks: 4, negative_marks: 1 },
  { id: 'qb', section: 'Physics', subject: 'Physics', text: 'Physics question two', question_type: 'single_correct',
    options: ['p-A', 'p-B', 'p-C', 'p-D'], positive_marks: 4, negative_marks: 1 },
  { id: 'qc', section: 'Chemistry', subject: 'Chemistry', text: 'Chemistry question three', question_type: 'numerical',
    options: [], positive_marks: 4, negative_marks: 0 },
]

function setup(extra = {}) {
  const onSubmit = vi.fn().mockResolvedValue(undefined)
  const quiz = {
    id: 'quiz-1', title: 'Unit test paper', questions: QUESTIONS, savedAnswers: [], savedTabSwitches: 0,
    effectiveDurationSec: 1800, effectiveDeadline: new Date(Date.now() + 1800_000).toISOString(), ...extra,
  }
  render(<QuizAttempt quiz={quiz} userName="Test Student" userId="u1" onSubmit={onSubmit} />)
  return onSubmit
}

const btn = name => screen.getByRole('button', { name })
const option = label => screen.getByLabelText(new RegExp(label))

async function submitAll() {
  fireEvent.click(btn('SUBMIT'))
  fireEvent.click(await screen.findByRole('button', { name: 'Yes, submit' }))
}

describe('exam screen (JEE Main CBT rules)', () => {
  it('a choice counts only after a SAVE button: NEXT leaves it unsaved', async () => {
    const onSubmit = setup()
    expect(screen.getByText('Maths question one')).toBeInTheDocument()
    fireEvent.click(option('m-B'))
    fireEvent.click(btn('NEXT >>'))
    expect(screen.getByText('Physics question two')).toBeInTheDocument()
    fireEvent.click(btn('<< BACK'))
    expect(option('m-B')).not.toBeChecked()          // the unsaved choice is gone
    await submitAll()
    await waitFor(() => expect(onSubmit).toHaveBeenCalled())
    expect(onSubmit.mock.calls[0][0]).toEqual({})    // nothing answered
    expect(onSubmit.mock.calls[0][1]).toBe(false)    // submitted by the student, not automatically
  })

  it('SAVE & NEXT saves the choice and opens the next question', async () => {
    const onSubmit = setup()
    fireEvent.click(option('m-C'))
    fireEvent.click(btn('SAVE & NEXT'))
    expect(screen.getByText('Physics question two')).toBeInTheDocument()
    fireEvent.click(btn('<< BACK'))
    expect(option('m-C')).toBeChecked()
    await submitAll()
    await waitFor(() => expect(onSubmit).toHaveBeenCalled())
    expect(onSubmit.mock.calls[0][0]).toEqual({ 0: 2 })
  })

  it('MARK FOR REVIEW & NEXT keeps the answer and marks the question', async () => {
    const onSubmit = setup()
    fireEvent.click(option('m-A'))
    fireEvent.click(btn('MARK FOR REVIEW & NEXT'))
    expect(screen.getByText('Physics question two')).toBeInTheDocument()
    await submitAll()
    await waitFor(() => expect(onSubmit).toHaveBeenCalled())
    const [answers, , marked] = onSubmit.mock.calls[0]
    expect(answers).toEqual({ 0: 0 })
    expect([...marked]).toEqual([0])
  })

  it('last question: no NEXT button, SAVE keeps you there (no jump back to question 1)', () => {
    setup()
    fireEvent.click(btn('NEXT >>'))
    fireEvent.click(btn('NEXT >>'))
    expect(screen.getByText('Chemistry question three')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'NEXT >>' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'SAVE & NEXT' })).toBeNull()
    fireEvent.change(screen.getByLabelText('Enter your answer:'), { target: { value: '2.5' } })
    fireEvent.click(btn('SAVE'))
    expect(screen.getByText('Chemistry question three')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent(/last question/i)
  })

  it('answers saved on this device follow their question when the order changed', async () => {
    // Saved while the paper was in the order Physics, Maths, Chemistry: position 0 = Physics (answer p-D)
    writeAttempt('u1', 'quiz-1', 'order', ['qb', 'qa', 'qc'])
    writeAttempt('u1', 'quiz-1', 'answers', { 0: 3 })
    const onSubmit = setup()
    expect(screen.getByText('Maths question one')).toBeInTheDocument()   // opens on question 1
    fireEvent.click(btn('NEXT >>'))                  // Physics is now question 2
    expect(option('p-D')).toBeChecked()
    cleanup()
    // The place on screen moves with its question too (saved place 0 = Physics → now question 2)
    writeAttempt('u1', 'quiz-1', 'order', ['qb', 'qa', 'qc'])
    writeAttempt('u1', 'quiz-1', 'answers', { 0: 3 })
    writeAttempt('u1', 'quiz-1', 'cur', 0)
    setup()
    expect(screen.getByText('Physics question two')).toBeInTheDocument()
    cleanup()
    writeAttempt('u1', 'quiz-1', 'order', ['qb', 'qa', 'qc'])
    writeAttempt('u1', 'quiz-1', 'answers', { 0: 3 })
    const onSubmit2 = setup()
    fireEvent.click(btn('NEXT >>'))
    await submitAll()
    await waitFor(() => expect(onSubmit2).toHaveBeenCalled())
    expect(onSubmit2.mock.calls[0][0]).toEqual({ 1: 3 })
    expect(onSubmit).not.toHaveBeenCalled()
  })

  // 1800 s ÷ 3 questions = 600 s per question; the clock moves one second per render
  const tick = async (sec) => { for (let i = 0; i < sec; i++) await act(async () => { vi.advanceTimersByTime(1000) }) }
  it('Auto next on (default): when the question time runs out, the choice on screen is saved and the next question opens', async () => {
    vi.useFakeTimers()
    try {
      const onSubmit = setup()
      expect(screen.getByText('This Question')).toBeInTheDocument()
      fireEvent.click(option('m-D'))
      await tick(601)
      expect(screen.getByText('Physics question two')).toBeInTheDocument()
      vi.useRealTimers()
      await submitAll()
      await waitFor(() => expect(onSubmit).toHaveBeenCalled())
      expect(onSubmit.mock.calls[0][0]).toEqual({ 0: 3 })
    } finally { vi.useRealTimers() }
  })

  it('Auto next off: no question clock and the student stays on the question', async () => {
    vi.useFakeTimers()
    try {
      setup({ autoNext: false })
      expect(screen.queryByText('This Question')).not.toBeInTheDocument()
      expect(screen.getByText('Time Left')).toBeInTheDocument()
      await tick(700)
      expect(screen.getByText('Maths question one')).toBeInTheDocument()
    } finally { vi.useRealTimers() }
  })

  it('does not submit twice when the button is pressed twice', async () => {
    let finish
    const onSubmit = setup()
    onSubmit.mockImplementation(() => new Promise(r => { finish = r }))
    await submitAll()
    fireEvent.click(btn('SUBMITTING…'))
    expect(onSubmit).toHaveBeenCalledTimes(1)
    finish()
  })
})
