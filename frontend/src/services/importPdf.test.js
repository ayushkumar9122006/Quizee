import { describe, it, expect, vi, beforeEach } from 'vitest'

vi.mock('./api.js', () => ({ default: { post: vi.fn(), get: vi.fn() } }))
import api from './api.js'
import { analyzePdfForImport } from './quizService.js'

const file = new File(['%PDF'], 'paper.pdf', { type: 'application/pdf' })

describe('analyzePdfForImport (background job)', () => {
  beforeEach(() => { api.post.mockReset(); api.get.mockReset() })

  it('starts a job, reports the wait, and returns the result when done', async () => {
    api.post.mockResolvedValueOnce({ data: { job_id: 'j1' } })
    api.get
      .mockResolvedValueOnce({ data: { status: 'running', elapsed_sec: 40 } })
      .mockResolvedValueOnce({ data: { status: 'running', elapsed_sec: 80 } })
      .mockResolvedValueOnce({ data: { status: 'done', result: { total_questions: 75, questions: [] } } })
    const onWait = vi.fn()
    const data = await analyzePdfForImport(file, { onWait, pollMs: 1 })
    expect(api.post.mock.calls[0][0]).toBe('/quizzes/import/analyze-pdf/start')
    expect(api.get).toHaveBeenCalledWith('/quizzes/import/jobs/j1', expect.anything())
    expect(onWait.mock.calls.map(c => c[0])).toEqual([40, 80])
    expect(data.total_questions).toBe(75)
  })

  it('passes on the server error of a failed read (e.g. scanned PDF)', async () => {
    api.post.mockResolvedValueOnce({ data: { job_id: 'j2' } })
    const err = Object.assign(new Error('Request failed with status code 422'), { response: { status: 422, data: { detail: 'scanned' } } })
    api.get.mockRejectedValueOnce(err)
    await expect(analyzePdfForImport(file, { pollMs: 1 })).rejects.toBe(err)
  })

  it('falls back to the old one-request upload while the server is not updated yet', async () => {
    api.post
      .mockRejectedValueOnce(Object.assign(new Error('nf'), { response: { status: 404 } }))
      .mockResolvedValueOnce({ data: { total_questions: 3 } })
    const data = await analyzePdfForImport(file, { pollMs: 1 })
    expect(api.post.mock.calls[1][0]).toBe('/quizzes/import/analyze-pdf')
    expect(data.total_questions).toBe(3)
    expect(api.get).not.toHaveBeenCalled()
  })
})
