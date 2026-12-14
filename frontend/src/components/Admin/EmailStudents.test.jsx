import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'

vi.mock('../../services/emailService.js', () => ({
  getEmailSummary: vi.fn(),
  searchPeople: vi.fn(),
  previewEmail: vi.fn(),
  sendEmail: vi.fn(),
  getEmailHistory: vi.fn(),
  getEmailRun: vi.fn(),
}))
import * as svc from '../../services/emailService.js'
import EmailStudents from './EmailStudents.jsx'

beforeEach(() => {
  vi.clearAllMocks()
  svc.getEmailSummary.mockResolvedValue({ audiences: { all: 12, free: 5, main: 4, advanced: 2, expired: 1 }, opted_out: 1, sent_today: 10, daily_limit: 280 })
  svc.getEmailHistory.mockResolvedValue([])
  svc.searchPeople.mockResolvedValue([{ id: 'u1', name: 'Diya Patel', email: 'diya@x.in', role: 'student', tag: 'main', opted_out: false }])
})

describe('EmailStudents', () => {
  it('shows counts per audience and sends to everyone after a confirm', async () => {
    svc.sendEmail.mockResolvedValue({ id: 'b1', subject: 'Mock 5 is live', audience_label: 'All students', status: 'done', recipients: 12, sent: 11, failed: 0, skipped: 0, opted_out: 1 })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    render(<EmailStudents />)
    expect(await screen.findByRole('radio', { name: 'All students · 12' })).toBeInTheDocument()
    expect(screen.getByText(/10 of 280 emails used today/)).toBeInTheDocument()
    const send = screen.getByRole('button', { name: /Send to 12 people/ })
    expect(send).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Subject'), { target: { value: 'Mock 5 is live' } })
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Open the app and start.' } })
    fireEvent.click(send)
    await waitFor(() => expect(svc.sendEmail).toHaveBeenCalledWith({
      subject: 'Mock 5 is live', message: 'Open the app and start.', audience: 'all', user_ids: [], notice_id: null,
    }))
    expect(await screen.findByTestId('email-run')).toHaveTextContent('11 sent')
  })

  it('picks people for "Choose people" and fills from a notice', async () => {
    render(<EmailStudents notice={{ id: 'n1', title: 'Holiday', content: 'No test on Sunday.' }} />)
    expect(screen.getByLabelText('Subject')).toHaveValue('Holiday')
    fireEvent.click(await screen.findByRole('radio', { name: /Choose people/ }))
    fireEvent.click(await screen.findByRole('checkbox'))
    expect(screen.getByRole('button', { name: /Send to 1 person/ })).toBeEnabled()
    svc.previewEmail.mockResolvedValue({ html: '<p>Hi Diya,</p>', sample_name: 'Diya Patel', recipients: 1, opted_out: 0 })
    fireEvent.click(screen.getByRole('button', { name: /Preview/ }))
    await waitFor(() => expect(svc.previewEmail).toHaveBeenCalledWith(expect.objectContaining({ audience: 'selected', user_ids: ['u1'], notice_id: 'n1' })))
    expect(await screen.findByTitle('Email preview')).toBeInTheDocument()
  })
})
