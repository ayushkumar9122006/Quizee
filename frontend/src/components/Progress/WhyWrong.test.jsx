import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { ReasonChips, REASONS } from './WhyWrong.jsx'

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
