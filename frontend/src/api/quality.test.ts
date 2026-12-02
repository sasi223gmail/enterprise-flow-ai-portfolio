
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  getSampleInvestigation,
  QualityApiError,
} from './quality'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('getSampleInvestigation', () => {
  it('requests the encoded Sample Number with session credentials', async () => {
    const investigation = {
      sample: { sample_number: 'SMP-BAT-2026-000125-001' },
    }

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => investigation,
    })

    vi.stubGlobal('fetch', fetchMock)

    const result = await getSampleInvestigation(
      'SMP-BAT-2026-000125-001',
    )

    expect(result).toEqual(investigation)
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/quality/samples/SMP-BAT-2026-000125-001/investigation',
      {
        method: 'GET',
        credentials: 'include',
        headers: {
          Accept: 'application/json',
        },
      },
    )
  })

  it('encodes special characters in the Sample Number', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({}),
    })

    vi.stubGlobal('fetch', fetchMock)

    await getSampleInvestigation('SAMPLE/001')

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/quality/samples/SAMPLE%2F001/investigation',
      expect.any(Object),
    )
  })

  it('rejects a blank Sample Number without calling the API', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)

    await expect(getSampleInvestigation('   ')).rejects.toThrow(
      'Enter a Sample Number.',
    )

    expect(fetchMock).not.toHaveBeenCalled()
  })

  it.each([
    [401, 'Your session has expired'],
    [403, 'You do not have permission'],
    [404, 'Sample Number not found.'],
    [500, 'quality investigation service encountered an error'],
  ])('translates HTTP %i into a useful error', async (status, message) => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status,
      }),
    )

    await expect(
      getSampleInvestigation('SMP-BAT-2026-000125-001'),
    ).rejects.toThrow(message)
  })

  it('preserves the HTTP status on API errors', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 403,
      }),
    )

    try {
      await getSampleInvestigation('SMP-BAT-2026-000125-001')
      throw new Error('Expected API request to fail')
    } catch (error) {
      expect(error).toBeInstanceOf(QualityApiError)
      expect((error as QualityApiError).status).toBe(403)
    }
  })
})
