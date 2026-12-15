import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react'

vi.mock('../../services/syllabusService.js', async () => {
  const real = await vi.importActual('../../services/syllabusService.js')
  return { ...real, getMySyllabus: vi.fn(), setMySyllabus: vi.fn(), getStudentSyllabus: vi.fn() }
})
import * as svc from '../../services/syllabusService.js'
import { NextStepsCard, SyllabusBanner, AttemptStrategyPanel, RepeatCheckCard, AskChapters, SyllabusSplit } from './Coach.jsx'
import MySyllabus from './MySyllabus.jsx'

const MAP = {
  coverage_pct: 12.5, is_set: true, suggestions: 1,
  counts: { done: 1, half: 0, not_started: 1, unset: 1 },
  subjects: [
    { subject: 'Physics', coverage_pct: 33.3, chapters: [
      { chapter: 'Kinematics', status: 'done', suggestion: null },
      { chapter: 'Electrostatics', status: 'not_started', suggestion: null },
      { chapter: 'Ray Optics', status: null, suggestion: { status: 'not_started', why: "You tagged 2 questions 'Chapter not studied yet'" } },
    ] },
    { subject: 'Chemistry', coverage_pct: 0, chapters: [] },
    { subject: 'Mathematics', coverage_pct: 0, chapters: [] },
  ],
}

beforeEach(() => {
  vi.clearAllMocks()
  svc.getMySyllabus.mockResolvedValue(MAP)
  svc.setMySyllabus.mockResolvedValue(MAP)
})

describe('NextStepsCard', () => {
  const data = { syllabus_set: true, items: [
    { kind: 'repeat', subject: 'Mathematics', chapter: 'Probability', title: 'Fix a repeat mistake: Probability', detail: 'Wrong in 5 tests', action: 'notebook', action_label: 'Re-solve in notebook', questions: [{ question_id: 'q1', number: 6, quiz_title: 'Mock 1' }] },
    { kind: 'leak', subject: 'Physics', chapter: 'Rotational Motion', title: 'Revise Rotational Motion', detail: '−12 marks', action: 'practice', action_label: 'Practise this chapter' },
    { kind: 'rule', title: 'Never leave a no-negative question blank', detail: 'A wrong answer costs nothing', action: null },
  ] }

  it('shows at most three steps and the buttons open the notebook / practice', () => {
    const nb = vi.fn(), pr = vi.fn()
    render(<NextStepsCard data={data} onNotebook={nb} onPractice={pr} />)
    expect(screen.getByRole('heading', { name: 'Before your next test' })).toBeInTheDocument()
    expect(screen.getByText('Q6 (Mock 1)')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Re-solve in notebook/ }))
    fireEvent.click(screen.getByRole('button', { name: /Practise this chapter/ }))
    expect(nb).toHaveBeenCalledTimes(1)
    expect(pr).toHaveBeenCalledTimes(1)
  })

  it('has no action buttons in the admin view and nothing when there are no steps', () => {
    const { container, rerender } = render(<NextStepsCard data={data} adminView onNotebook={vi.fn()} />)
    expect(screen.getByRole('heading', { name: 'Before their next test' })).toBeInTheDocument()
    expect(screen.queryByRole('button')).toBeNull()
    rerender(<NextStepsCard data={{ items: [] }} />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe('syllabus blocks', () => {
  it('asks to set up the syllabus, then shows the on-syllabus summary', () => {
    const open = vi.fn()
    const { rerender } = render(<SyllabusBanner syllabus={{ is_set: false }} onSyllabus={open} />)
    fireEvent.click(screen.getByRole('button', { name: 'Set up' }))
    expect(open).toHaveBeenCalled()
    rerender(<SyllabusBanner syllabus={{ is_set: true, average_score_pct: 61.5, outside_marks_per_test: 8 }} onSyllabus={open} />)
    expect(screen.getByText(/On your syllabus: 61.5%/)).toBeInTheDocument()
    expect(screen.getByText(/About 8 marks per test came from chapters not started yet/)).toBeInTheDocument()
  })

  it('splits one test into overall and on-syllabus', () => {
    render(<SyllabusSplit score={20} total={32} syllabus={{ coverage_pct: 87.5,
      on_syllabus: { score: 20, max: 28, score_pct: 71.4, accuracy: 60 },
      outside: { questions: 1, max: 4, attempted: 1, net: -1, chapters: [{ chapter: 'Electrostatics' }] } }} />)
    expect(screen.getByText('20/28')).toBeInTheDocument()
    expect(screen.getByText('87.5%')).toBeInTheDocument()
    expect(screen.getByText(/Guessing on them cost you marks/)).toBeInTheDocument()
  })

  it('marks a chapter left in the test as not started with one tap', async () => {
    const changed = vi.fn()
    render(<AskChapters chapters={[{ subject: 'Physics', chapter: 'Electrostatics', questions: 3 }]} onChanged={changed} />)
    fireEvent.click(screen.getByRole('button', { name: 'Not started yet' }))
    await waitFor(() => expect(svc.setMySyllabus).toHaveBeenCalledWith([{ subject: 'Physics', chapter: 'Electrostatics', status: 'not_started' }], 'after_test'))
    await waitFor(() => expect(changed).toHaveBeenCalled())
    expect(screen.queryByText('Electrostatics')).toBeNull()
  })
})

describe('strategy and repeat check', () => {
  it('shows a verdict per subject and question type', () => {
    render(<AttemptStrategyPanel st={{ tests: 5, rules: [{ kind: 'negative_type', title: 'Mathematics single-correct: attempt only when sure', detail: 'You lose 1 mark per attempt' }],
      types: [{ subject: 'Mathematics', question_type: 'single_correct', label: 'single-correct', attempted: 10, accuracy: 0, marks_per_attempt: -1, break_even_accuracy: 20, minus: 1, verdict: 'skip', text: 'x' }],
      free_blanks: { per_test: 1, types: ['numerical'] } }} />)
    expect(screen.getByText('Only when sure')).toBeInTheDocument()
    expect(screen.getByText('-1')).toBeInTheDocument()
    expect(screen.getByText(/attempt only when sure/)).toBeInTheDocument()
  })

  it('lists last test\'s mistake chapters as repeated or fixed', () => {
    render(<RepeatCheckCard rc={{ previous_title: 'Mock 3', repeated: 1, fixed: 1, rows: [
      { subject: 'Mathematics', chapter: 'Probability', status: 'repeated', before_wrong: 2, now_wrong: 2, now_correct: 0 },
      { subject: 'Physics', chapter: 'Rotational Motion', status: 'fixed', before_wrong: 1, now_wrong: 0, now_correct: 2 }] }} />)
    expect(screen.getByText('Mistakes from Mock 3')).toBeInTheDocument()
    expect(within(screen.getByText('Probability').closest('div')).getByText('Repeated')).toBeInTheDocument()
    expect(within(screen.getByText('Rotational Motion').closest('div')).getByText('Fixed')).toBeInTheDocument()
  })
})

describe('MySyllabus', () => {
  it('saves a tap, clears on a second tap and applies all suggestions', async () => {
    render(<MySyllabus onBack={() => {}} />)
    expect(await screen.findByText('Kinematics')).toBeInTheDocument()
    expect(screen.getByText('12.5%')).toBeInTheDocument()
    const row = screen.getByRole('group', { name: 'Ray Optics status' })
    fireEvent.click(within(row).getByRole('button', { name: 'Half' }))
    await waitFor(() => expect(svc.setMySyllabus).toHaveBeenCalledWith([{ subject: 'Physics', chapter: 'Ray Optics', status: 'half' }], 'student'))
    const kin = screen.getByRole('group', { name: 'Kinematics status' })
    fireEvent.click(within(kin).getByRole('button', { name: /Done/ }))
    await waitFor(() => expect(svc.setMySyllabus).toHaveBeenLastCalledWith([{ subject: 'Physics', chapter: 'Kinematics', status: 'unset' }], 'student'))
    fireEvent.click(screen.getByRole('button', { name: 'Apply all' }))
    await waitFor(() => expect(svc.setMySyllabus).toHaveBeenLastCalledWith([{ subject: 'Physics', chapter: 'Ray Optics', status: 'not_started' }], 'suggestion'))
  })

  it('is read only for the admin', async () => {
    svc.getStudentSyllabus.mockResolvedValue(MAP)
    render(<MySyllabus studentId="s1" />)
    expect(await screen.findByText('Syllabus map')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Kinematics status' })).getByRole('button', { name: /Done/ })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Apply all' })).toBeNull()
  })
})
