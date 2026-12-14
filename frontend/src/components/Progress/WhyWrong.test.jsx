import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { ReasonChips, REASONS, NotStudiedPanel, ReasonSummary } from './WhyWrong.jsx'

const NINE = [
  'Chapter not studied yet', 'Formula not remembered', 'Lack of time', 'Not confident to solve',
  'Fear of the question', 'Could not recall the concept (lack of revision)', 'Calculation mistake',
  'Did not understand the question', 'Misread the question',
]

const chipNames = () => screen.getAllByRole('button').map(b => b.textContent.replace('✓ ', ''))

describe('ReasonChips', () => {
  it('offers the same 9 reasons for a wrong and a skipped question', () => {
    const { unmount } = render(<ReasonChips kind="wrong" onPick={() => {}} />)
    expect(chipNames()).toEqual(NINE)
    unmount()
    render(<ReasonChips kind="skipped" onPick={() => {}} />)
    expect(chipNames()).toEqual(NINE)
  })

  it('does not offer the old "Guessed" reason, but shows it when a question already has it', () => {
    expect(REASONS.find(r => r.key === 'guess').old).toBe(true)
    render(<ReasonChips kind="wrong" value="guess" onPick={() => {}} />)
    expect(chipNames()).toEqual([...NINE, 'Guessed'])
    expect(screen.getByRole('button', { name: /Guessed/ })).toHaveAttribute('aria-pressed', 'true')
  })

  it('sends the key on tap and clears it on a second tap', async () => {
    const onPick = vi.fn().mockResolvedValue()
    const { rerender } = render(<ReasonChips kind="skipped" onPick={onPick} />)
    fireEvent.click(screen.getByRole('button', { name: 'Fear of the question' }))
    await waitFor(() => expect(onPick).toHaveBeenLastCalledWith('fear'))
    rerender(<ReasonChips kind="skipped" value="fear" onPick={onPick} />)
    fireEvent.click(screen.getByRole('button', { name: /Fear of the question/ }))
    await waitFor(() => expect(onPick).toHaveBeenLastCalledWith(null))
  })
})

describe('NotStudiedPanel', () => {
  it('lists open chapters by subject and the ones studied now', () => {
    render(<NotStudiedPanel data={{
      chapters: [
        { subject: 'Physics', chapter: 'Optics', questions: 2, marks_lost: 9, times_marked: 1, quiz_title: 'JEE Main Test 3', date: '2026-12-10T10:00:00' },
        { subject: 'Physics', chapter: 'Waves', questions: 1, marks_lost: 4, times_marked: 2, quiz_title: 'JEE Main Test 3', date: '2026-12-10T10:00:00' },
      ],
      studied_now: [{ subject: 'Mathematics', chapter: 'Matrices', quiz_title: 'JEE Main Test 2', date: '2026-12-08T10:00:00' }],
    }} />)
    expect(screen.getByText('Chapters not studied yet')).toBeInTheDocument()
    expect(screen.getAllByTestId('not-studied-chip')).toHaveLength(2)
    expect(screen.getByText('Optics')).toBeInTheDocument()
    expect(screen.getByText(/2 tests/)).toBeInTheDocument()
    expect(screen.getByText('Studied now')).toBeInTheDocument()
    expect(screen.getByText('Matrices')).toBeInTheDocument()
  })

  it('shows nothing when no chapter was ever marked', () => {
    const { container } = render(<NotStudiedPanel data={{ chapters: [], studied_now: [] }} />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe('ReasonSummary', () => {
  // the chart measures its box; jsdom has no ResizeObserver
  globalThis.ResizeObserver = globalThis.ResizeObserver || class { observe() {} unobserve() {} disconnect() {} }
  const data = {
    tagged: 12, untagged: 2, tagged_tests: 4,
    groups: [
      { key: 'knowledge', label: 'Knowledge gaps', reasons: ['not_studied', 'formula', 'concept'], questions: 2, marks_lost: 8, share_pct: 20, per_test: 2, change: null },
      { key: 'pressure', label: 'Exam pressure', reasons: ['time', 'unsure', 'fear'], questions: 4, marks_lost: 12, share_pct: 30, per_test: 3, change: { earlier_per_test: 1, recent_per_test: 4, earlier_tests: 1, recent_tests: 3, label: 'worse' } },
      { key: 'careless', label: 'Silly mistakes', reasons: ['calculation', 'misread', 'not_understood'], questions: 6, marks_lost: 20, share_pct: 50, per_test: 5, change: { earlier_per_test: 10, recent_per_test: 3.3, earlier_tests: 1, recent_tests: 3, label: 'better' } },
    ],
    per_test: [
      { attempt_id: 'a1', quiz_title: 'JEE Main Test 1', tagged: 3, untagged: 0, groups: { knowledge: 0, pressure: 1, careless: 10 } },
      { attempt_id: 'a2', quiz_title: 'JEE Main Test 2', tagged: 3, untagged: 1, groups: { knowledge: 4, pressure: 4, careless: 3 } },
    ],
    insights: [{ kind: 'better', text: 'Silly mistakes: down from 10 to 3.3 marks lost per test in your last 3 tagged tests.' }],
    rows: [{ reason: 'calculation', label: 'Calculation mistake', group: 'careless', questions: 6, wrong: 6, skipped: 0, marks_lost: 20, tests: 3,
      subjects: { Mathematics: 5, Physics: 1 }, subject_marks: { Mathematics: 17, Physics: 3 },
      top_chapters: [{ subject: 'Mathematics', chapter: 'Integration', questions: 4 }], change: null, action: 'Write every step.' }],
  }

  it('shows the three kinds, the change and the insights', () => {
    render(<ReasonSummary data={data} />)
    expect(screen.getAllByTestId('reason-group')).toHaveLength(3)
    expect(screen.getByText(/getting better/)).toBeInTheDocument()
    expect(screen.getByText(/getting worse/)).toBeInTheDocument()
    expect(screen.getByText(/down from 10 to 3.3/)).toBeInTheDocument()
  })

  it('opens chapters and subjects for a reason', () => {
    render(<ReasonSummary data={data} />)
    expect(screen.queryByText(/Integration 4/)).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /Calculation mistake/ }))
    expect(screen.getByText(/Integration 4/)).toBeInTheDocument()
    expect(screen.getByText(/Mathematics 5 Q/)).toBeInTheDocument()
    expect(screen.getByText('Write every step.')).toBeInTheDocument()
  })
})
