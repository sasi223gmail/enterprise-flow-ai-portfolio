import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import QualityAssistant from './QualityAssistant'
import { askQualityAssistant, QualityApiError } from '../api/quality'
import type { QualityAssistantAnswer } from '../api/quality'

vi.mock('../api/quality', () => ({
  askQualityAssistant: vi.fn(),
  QualityApiError: class QualityApiError extends Error {
    public readonly status: number

    constructor(message: string, status: number) {
      super(message)
      this.name = 'QualityApiError'
      this.status = status
    }
  },
}))

const mockedAskQualityAssistant = vi.mocked(askQualityAssistant)
const sampleNumber = 'SMP-BAT-2026-000125-001'

const groundedAnswer: QualityAssistantAnswer = {
  sample_number: sampleNumber,
  answer: 'The approved procedure describes the inspection criteria [S1].',
  status: 'ANSWERED',
  citations: [
    {
      source_id: 'S1',
      document_id: 'document-1',
      document_title: 'MQT Quality Standard',
      document_version: 2,
      chunk_id: 'chunk-1',
      chunk_set_id: 'chunk-set-1',
      page_start: 4,
      page_end: 5,
      section_path: '3.2 Acceptance criteria',
    },
  ],
  provider: 'gemini',
  model: 'gemini-3.5-flash-lite',
}

beforeEach(() => {
  vi.resetAllMocks()
})

describe('MQT Quality Assistant', () => {
  it('submits a question and renders the grounded answer and source citation', async () => {
    mockedAskQualityAssistant.mockResolvedValue(groundedAnswer)
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Which procedure applies?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Assistant' }))

    expect(await screen.findByText(groundedAnswer.answer)).toBeInTheDocument()
    expect(screen.getByText('[S1] MQT Quality Standard')).toBeInTheDocument()
    expect(screen.getByText('Version 2')).toBeInTheDocument()
    expect(screen.getByText('Pages 4–5')).toBeInTheDocument()
    expect(screen.getByText('3.2 Acceptance criteria')).toBeInTheDocument()
    expect(mockedAskQualityAssistant).toHaveBeenCalledWith(
      sampleNumber,
      'Which procedure applies?',
    )
  })

  it('clearly displays an insufficient-evidence response without citations', async () => {
    mockedAskQualityAssistant.mockResolvedValue({
      ...groundedAnswer,
      answer: 'No approved document evidence is available for this question.',
      status: 'INSUFFICIENT_EVIDENCE',
      citations: [],
      provider: null,
      model: null,
    })
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'What is the required limit?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Assistant' }))

    expect(
      await screen.findByText('INSUFFICIENT EVIDENCE'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('No approved document evidence is available for this question.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Sources' })).not.toBeInTheDocument()
  })

  it('displays authorization and service errors', async () => {
    mockedAskQualityAssistant.mockRejectedValue(
      new QualityApiError('You do not have permission to retrieve approved quality documents for this sample.', 403),
    )
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Which document applies?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Assistant' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'You do not have permission to retrieve approved quality documents',
    )
  })

  it('does not submit a blank question', () => {
    render(<QualityAssistant sampleNumber={sampleNumber} />)
    expect(
      screen.getByRole('button', { name: 'Ask Quality Assistant' }),
    ).toBeDisabled()
  })
})
