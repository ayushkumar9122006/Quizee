import { describe, it, expect, vi, afterEach } from 'vitest'
import { render } from '@testing-library/react'
import LoginIntro from './LoginIntro.jsx'

describe('LoginIntro', () => {
  afterEach(() => { delete window.matchMedia })

  it('skips straight to the home page with "reduce motion"', () => {
    window.matchMedia = () => ({ matches: true })
    const done = vi.fn()
    render(<LoginIntro name="Riya Sharma" onDone={done} />)
    expect(done).toHaveBeenCalledTimes(1)
  })

  it('never blocks the app when the browser cannot draw (no canvas)', () => {
    const done = vi.fn()
    render(<LoginIntro name="Riya" onDone={done} />)
    expect(done).toHaveBeenCalledTimes(1)
  })
})
