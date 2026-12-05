import { afterEach, describe, expect, it, vi } from 'vitest'
import { askQualityAssistant } from './qualityAssistant'

afterEach(() => {
  vi.unstubAllGlobals()
  document.cookie = 'ef_csrf=; Max-Age=0; path=/'
})

describe('askQualityAssistant', () => {
  it('posts the sample question with session credentials and CSRF protection', async () => {
    document.cookie = 'ef_csrf=csrf-token'
    const payload = {
      sample_number: 'SMP-001',
      answer: 'Recorded failure [I1].',
      citations: [],
      evidence_gaps: [],
      provider: 'fake',
      model: 'fake-model',
      trace_id: 'trace-1',
    }
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => payload,
    })
    vi.stubGlobal('fetch', fetchMock)

    await expect(askQualityAssistant('SMP-001', 'What failed?')).resolves.toEqual(payload)
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/quality/assistant/investigations',
      expect.objectContaining({
        method: 'POST',
        credentials: 'include',
        headers: expect.objectContaining({
          'X-CSRF-Token': 'csrf-token',
          'Content-Type': 'application/json',
        }),
        body: JSON.stringify({ sample_number: 'SMP-001', question: 'What failed?' }),
      }),
    )
  })

  it('rejects blank input without making a request', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    await expect(askQualityAssistant(' ', 'What failed?')).rejects.toThrow('Search for a Sample Number first.')
    await expect(askQualityAssistant('SMP-001', '  ')).rejects.toThrow('Enter a question')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('translates authorization failures into a safe user message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 403 }))
    await expect(askQualityAssistant('SMP-001', 'What failed?')).rejects.toThrow(
      'You are not authorized to investigate this sample.',
    )
  })
})
