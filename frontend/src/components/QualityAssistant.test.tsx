import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import QualityAssistant from './QualityAssistant'
import { askQualityTeamAgent, QualityApiError } from '../api/quality'
import type { QualityTeamAgentAnswer } from '../api/quality'

vi.mock('../api/quality', () => ({
  askQualityTeamAgent: vi.fn(),
  QualityApiError: class QualityApiError extends Error {
    public readonly status: number

    constructor(message: string, status: number) {
      super(message)
      this.name = 'QualityApiError'
      this.status = status
    }
  },
}))

const mockedAskAgent = vi.mocked(askQualityTeamAgent)
const sampleNumber = 'SMP-BAT-2026-000125-001'

const answer: QualityTeamAgentAnswer = {
  answer: 'The sample is recorded as PASSED. Its measurements meet the recorded plan criteria.',
  status: 'ANSWERED',
  retrieved_source_ids: ['S1'],
  citations: [{
    source_id: 'S1',
    document_id: 'doc-1',
    document_title: 'MQT Inspection Procedure',
    document_version: 2,
    chunk_id: 'chunk-1',
    chunk_set_id: 'set-1',
    page_start: 4,
    page_end: 4,
    section_path: 'Inspection / Acceptance',
  }],
  provider: 'gemini',
  model: 'gemini-3.5-flash-lite',
  customer_code: null,
  product_code: null,
  specification_resolution: null,
  sample_number: sampleNumber,
  batch_number: 'BAT-2026-000125',
}

beforeEach(() => {
  vi.resetAllMocks()
})

describe('Quality Team Agent sample conversation', () => {
  it('uses the unified agent endpoint with sample context and renders grounded answer', async () => {
    mockedAskAgent.mockResolvedValue(answer)
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Summarize results and applicable requirements.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText(answer.answer)).toBeInTheDocument()
    expect(screen.getByText('MQT Inspection Procedure')).toBeInTheDocument()
    expect(screen.getByText('Version 2')).toBeInTheDocument()
    expect(screen.getByText('Provider: gemini · Model: gemini-3.5-flash-lite')).toBeInTheDocument()
    expect(mockedAskAgent).toHaveBeenCalledWith(
      'Summarize results and applicable requirements.',
      { sample_number: sampleNumber },
    )
  })

  it('shows insufficient-evidence status without inventing citations', async () => {
    mockedAskAgent.mockResolvedValue({
      ...answer,
      status: 'INSUFFICIENT_EVIDENCE',
      answer: 'No approved source was available to verify that requirement.',
      citations: [],
      provider: null,
      model: null,
    })
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'What is the approved customer limit?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText('No approved source was available to verify that requirement.')).toBeInTheDocument()
    expect(screen.getByText('INSUFFICIENT EVIDENCE')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Approved document sources' })).not.toBeInTheDocument()
  })

  it('displays authorization and service errors', async () => {
    mockedAskAgent.mockRejectedValue(
      new QualityApiError('You do not have permission to access the requested quality evidence.', 403),
    )
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Investigate this sample.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'You do not have permission to access the requested quality evidence.',
    )
  })

  it('does not submit a blank question', () => {
    render(<QualityAssistant sampleNumber={sampleNumber} />)
    expect(screen.getByRole('button', { name: 'Ask Quality Team Agent' })).toBeDisabled()
  })

  it('shows a pending state and prevents duplicate submissions', async () => {
    let resolveRequest!: (value: QualityTeamAgentAnswer) => void
    mockedAskAgent.mockReturnValue(
      new Promise((resolve) => {
        resolveRequest = resolve
      }),
    )
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Why is this sample marked passed?' },
    })
    const submitButton = screen.getByRole('button', { name: 'Ask Quality Team Agent' })
    fireEvent.click(submitButton)

    expect(screen.getByRole('status')).toHaveTextContent('Retrieving authorized operational')
    expect(submitButton).toBeDisabled()
    expect(mockedAskAgent).toHaveBeenCalledTimes(1)

    resolveRequest(answer)
    expect(await screen.findByText(answer.answer)).toBeInTheDocument()
    expect(submitButton).toBeEnabled()
  })

  it('allows a retry after a failed request', async () => {
    mockedAskAgent
      .mockRejectedValueOnce(new Error('Temporary provider failure.'))
      .mockResolvedValueOnce(answer)
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Investigate this sample.' },
    })
    const submitButton = screen.getByRole('button', { name: 'Ask Quality Team Agent' })
    fireEvent.click(submitButton)

    expect(await screen.findByRole('alert')).toHaveTextContent('Temporary provider failure.')
    expect(screen.queryByText(answer.answer)).not.toBeInTheDocument()

    fireEvent.click(submitButton)
    expect(await screen.findByText(answer.answer)).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(mockedAskAgent).toHaveBeenCalledTimes(2)
  })
})
