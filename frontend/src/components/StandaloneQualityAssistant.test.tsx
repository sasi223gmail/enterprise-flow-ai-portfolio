import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import StandaloneQualityAssistant from './StandaloneQualityAssistant'
import { askQualityTeamAgent } from '../api/quality'
import type { QualityTeamAgentAnswer } from '../api/quality'

vi.mock('../api/quality', () => ({
  askQualityTeamAgent: vi.fn(),
  QualityApiError: class QualityApiError extends Error {
    public readonly status: number
    constructor(message: string, status: number) {
      super(message)
      this.status = status
    }
  },
}))

const mockedAskAgent = vi.mocked(askQualityTeamAgent)

const answer: QualityTeamAgentAnswer = {
  answer: 'The approved MQT procedure requires documented review of active quality holds.',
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

beforeEach(() => {
  vi.resetAllMocks()
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: true,
    json: async () => [],
  }))
})

describe('Standalone Quality Team Agent workspace', () => {
  it('submits a general MQT question without requiring sample or batch context', async () => {
    mockedAskAgent.mockResolvedValue(answer)
    render(<StandaloneQualityAssistant />)

    fireEvent.change(screen.getByLabelText(/Your question/), {
      target: { value: 'Explain the MQT quality hold review process.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText(answer.answer)).toBeInTheDocument()
    expect(mockedAskAgent).toHaveBeenCalledWith(
      'Explain the MQT quality hold review process.',
      {},
    )
  })

  it('submits optional batch context through the shared agent workflow', async () => {
    mockedAskAgent.mockResolvedValue({
      ...answer,
      batch_number: 'BAT-2026-000125',
    })
    render(<StandaloneQualityAssistant />)

    fireEvent.change(screen.getByLabelText('Batch Number (optional)'), {
      target: { value: 'BAT-2026-000125' },
    })
    fireEvent.change(screen.getByLabelText(/Your question/), {
      target: { value: 'Summarize batch status and associated quality results.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText(answer.answer)).toBeInTheDocument()
    expect(mockedAskAgent).toHaveBeenCalledWith(
      'Summarize batch status and associated quality results.',
      { batch_number: 'BAT-2026-000125' },
    )
  })

  it('allows customer context without requiring product code or effective date', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [{ customer_code: 'MARS01', display_name: 'Mars Foods', is_synthetic: true }],
    }))
    render(<StandaloneQualityAssistant />)
    await screen.findByRole('option', { name: /Mars Foods/ })

    fireEvent.change(screen.getByLabelText(/Customer context \(optional\)/), {
      target: { value: 'MARS01' },
    })
    fireEvent.change(screen.getByLabelText(/Your question/), {
      target: { value: 'What customer requirements apply?' },
    })

    mockedAskAgent.mockResolvedValue(answer)
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText(answer.answer)).toBeInTheDocument()
    expect(mockedAskAgent).toHaveBeenCalledWith(
      'What customer requirements apply?',
      { customer_code: 'MARS01' },
    )
  })
})
