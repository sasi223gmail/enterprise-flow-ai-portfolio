
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  getSampleInvestigation,
  QualityApiError,
  askQualityAssistant,
  runQualityTeamAgentInvestigation,
  askQualityTeamAgent,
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

describe('askQualityAssistant', () => {
  it('posts the trimmed question with session credentials and the CSRF token', async () => {
    document.cookie = 'ef_csrf=stage9-test-token'
    const answer = {
      sample_number: 'SMP-BAT-2026-000125-001',
      answer: 'Moisture must be at most 2.5 percent [S1].',
      status: 'ANSWERED',
      citations: [],
      provider: 'gemini',
      model: 'gemini-3.5-flash-lite',
    }
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => answer,
    })
    vi.stubGlobal('fetch', fetchMock)

    const result = await askQualityAssistant(
      ' SMP-BAT-2026-000125-001 ',
      '  What is the moisture limit?  ',
    )

    expect(result).toEqual(answer)
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/quality/samples/SMP-BAT-2026-000125-001/assistant',
      {
        method: 'POST',
        credentials: 'include',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          'X-CSRF-Token': 'stage9-test-token',
        },
        body: JSON.stringify({ question: 'What is the moisture limit?' }),
      },
    )
    document.cookie = 'ef_csrf=; Max-Age=0'
  })

  it('rejects blank questions without making a request', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)

    await expect(
      askQualityAssistant('SMP-BAT-2026-000125-001', '   '),
    ).rejects.toThrow('Enter a question.')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it.each([
    [401, 'Your session has expired'],
    [403, 'You do not have permission to retrieve approved quality documents'],
    [404, 'Sample Number not found.'],
    [422, 'Enter a valid quality question.'],
    [502, 'The AI provider could not generate a grounded answer.'],
    [503, 'The Quality Assistant is unavailable or not configured.'],
    [504, 'The Quality Assistant request timed out.'],
  ])('translates HTTP %i into a useful assistant error', async (status, message) => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status,
      }),
    )

    await expect(
      askQualityAssistant(
        'SMP-BAT-2026-000125-001',
        'What is the moisture limit?',
      ),
    ).rejects.toThrow(message)
  })
})


describe('runQualityTeamAgentInvestigation', () => {
  const sampleNumber = 'SMP-BAT-2026-000125-001'
  const answer = {
    sample_number: sampleNumber,
    tool_name: 'get_quality_sample_investigation',
    summary: 'The sample failed its recorded pH test.',
    key_findings: ['The pH measurement is recorded as FAIL.'],
    evidence_gaps: ['No approved quality document is available.'],
    investigation: { sample: { sample_number: sampleNumber, status: 'FAILED' } },
    provider: 'gemini',
    model: 'gemini-3.5-flash-lite',
  }

  it('posts the normalized sample and question with session and CSRF protection', async () => {
    document.cookie = 'ef_csrf=agent-test-token'
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => answer,
    })
    vi.stubGlobal('fetch', fetchMock)

    await expect(
      runQualityTeamAgentInvestigation(
        ` ${sampleNumber} `,
        '  Why did this sample fail?  ',
      ),
    ).resolves.toEqual(answer)

    expect(fetchMock).toHaveBeenCalledOnce()
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/quality/agent/investigations',
      {
        method: 'POST',
        credentials: 'include',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          'X-CSRF-Token': 'agent-test-token',
        },
        body: JSON.stringify({
          sample_number: sampleNumber,
          question: 'Why did this sample fail?',
        }),
      },
    )
    document.cookie = 'ef_csrf=; Max-Age=0'
  })

  it.each([
    ['', 'Why did this sample fail?', 'Enter a Sample Number.'],
    [sampleNumber, '   ', 'Enter a question.'],
  ])('rejects invalid input before making a request', async (sample, question, message) => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)

    await expect(
      runQualityTeamAgentInvestigation(sample, question),
    ).rejects.toThrow(message)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it.each([
    [401, 'Your session has expired'],
    [403, 'You do not have permission to investigate this sample'],
    [404, 'Sample Number not found.'],
    [422, 'Enter a valid sample number and quality question.'],
    [502, 'The AI provider could not complete the investigation.'],
    [503, 'The Quality Team Agent is unavailable or not configured.'],
    [504, 'The Quality Team Agent request timed out.'],
  ])('maps HTTP %i to a safe user-facing error', async (status, message) => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, status }),
    )

    await expect(
      runQualityTeamAgentInvestigation(sampleNumber, 'Investigate this sample.'),
    ).rejects.toThrow(message)
  })

  it('retains the HTTP status on QualityApiError', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, status: 403 }),
    )

    await expect(
      runQualityTeamAgentInvestigation(sampleNumber, 'Investigate this sample.'),
    ).rejects.toMatchObject({
      name: 'QualityApiError',
      status: 403,
    })
  })
})


describe('askQualityTeamAgent', () => {
  it('supports a general MQT question without sample or batch context', async () => {
    document.cookie = 'ef_csrf=general-agent-token'
    const answer = {
      answer: 'The approved procedure describes the quality hold review process.',
      status: 'ANSWERED',
      citations: [],
      provider: 'gemini',
      model: 'gemini-3.5-flash-lite',
      customer_code: null,
      product_code: null,
      specification_resolution: null,
      sample_number: null,
      batch_number: null,
    }
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => answer,
    })
    vi.stubGlobal('fetch', fetchMock)

    await expect(
      askQualityTeamAgent('Explain the MQT quality hold review process.'),
    ).resolves.toEqual(answer)

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/quality/assistant',
      expect.objectContaining({
        method: 'POST',
        credentials: 'include',
        headers: expect.objectContaining({
          'X-CSRF-Token': 'general-agent-token',
        }),
        body: JSON.stringify({
          question: 'Explain the MQT quality hold review process.',
        }),
      }),
    )
    document.cookie = 'ef_csrf=; Max-Age=0'
  })

  it('supports batch context and customer specification context', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        answer: 'Batch evidence reviewed.',
        status: 'ANSWERED',
        citations: [],
      }),
    })
    vi.stubGlobal('fetch', fetchMock)

    await askQualityTeamAgent('Summarize batch quality status.', {
      batch_number: ' bat-2026-000125 ',
      customer_code: 'CUSTOMER-1',
      product_code: ' NS-CHIPS ',
      effective_on: '2026-12-06',
    })

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/quality/assistant',
      expect.objectContaining({
        body: JSON.stringify({
          question: 'Summarize batch quality status.',
          batch_number: 'BAT-2026-000125',
          customer_code: 'CUSTOMER-1',
          product_code: 'NS-CHIPS',
          effective_on: '2026-12-06',
        }),
      }),
    )
  })

  it('allows customer, product, and effective date context independently', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ answer: 'Reviewed available evidence.', status: 'ANSWERED', citations: [] }),
    })
    vi.stubGlobal('fetch', fetchMock)

    await askQualityTeamAgent('What requirements are available?', {
      customer_code: 'CUSTOMER-1',
    })
    expect(fetchMock.mock.calls[0][1]).toEqual(expect.objectContaining({
      body: JSON.stringify({
        question: 'What requirements are available?',
        customer_code: 'CUSTOMER-1',
      }),
    }))

    await askQualityTeamAgent('What does this product require?', {
      product_code: 'NS-CHIPS',
    })
    expect(fetchMock.mock.calls[1][1]).toEqual(expect.objectContaining({
      body: JSON.stringify({
        question: 'What does this product require?',
        product_code: 'NS-CHIPS',
      }),
    }))

    await askQualityTeamAgent('What was the effective date?', {
      effective_on: '2026-12-06',
    })
    expect(fetchMock.mock.calls[2][1]).toEqual(expect.objectContaining({
      body: JSON.stringify({
        question: 'What was the effective date?',
        effective_on: '2026-12-06',
      }),
    }))
  })

  it('rejects conflicting sample and batch context before calling the API', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)

    await expect(
      askQualityTeamAgent('Investigate the batch.', {
        sample_number: 'SMP-BAT-2026-000125-001',
        batch_number: 'BAT-2026-000125',
      }),
    ).rejects.toThrow('Select a Sample Number or a Batch Number, not both.')

    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('maps API errors to safe Quality Team Agent messages', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, status: 502 }),
    )

    await expect(
      askQualityTeamAgent('Explain the quality process.'),
    ).rejects.toThrow('The AI provider could not generate an evidence-grounded answer.')
  })

  it('surfaces the backend authorization reason when quality evidence access is denied', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 403,
        json: async () => ({
          detail: 'The membership lacks documents.rag.retrieve permission.',
        }),
      }),
    )

    await expect(
      askQualityTeamAgent('Explain the quality process.'),
    ).rejects.toMatchObject({
      name: 'QualityApiError',
      status: 403,
      message: 'The membership lacks documents.rag.retrieve permission.',
    })
  })
})
