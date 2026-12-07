import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import QualityAssistant from './QualityAssistant'
import {
  runQualityTeamAgentInvestigation,
  QualityApiError,
} from '../api/quality'
import type { QualityTeamAgentInvestigation } from '../api/quality'

vi.mock('../api/quality', () => ({
  runQualityTeamAgentInvestigation: vi.fn(),
  QualityApiError: class QualityApiError extends Error {
    public readonly status: number

    constructor(message: string, status: number) {
      super(message)
      this.name = 'QualityApiError'
      this.status = status
    }
  },
}))

const mockedRunAgent = vi.mocked(runQualityTeamAgentInvestigation)
const sampleNumber = 'SMP-BAT-2026-000125-001'

const investigationAnswer: QualityTeamAgentInvestigation = {
  sample_number: sampleNumber,
  tool_name: 'get_quality_sample_investigation',
  summary: 'The sample failed because its recorded pH result is outside the requirement.',
  key_findings: ['The pH measurement is recorded as FAIL.', 'The batch is on quality hold.'],
  evidence_gaps: ['No approved quality document is available.'],
  investigation: {
    sample: {
      sample_number: sampleNumber,
      sample_identifier: null,
      sample_sequence: 1,
      status: 'FAILED',
      sampled_at: '2026-12-01T10:00:00Z',
      completed_at: '2026-12-01T10:30:00Z',
      inspection_plan_snapshot: {},
      customer_requirement_snapshot: null,
    },
    batch: {
      batch_number: 'BAT-2026-000125',
      status: 'QUALITY_HOLD',
      production_started_at: null,
      production_completed_at: null,
      formula_version_code: 'FORMULA-1',
      formula_snapshot: {},
      packaging_configuration_code: 'PACK-1',
      packaging_configuration_snapshot: {},
      produced_quantity: null,
      unit_of_measure_code: null,
    },
    product: {
      product_code: 'NS-CHIPS',
      product_name: 'Semi-Sweet Chocolate Chips',
      product_type_code: 'FINISHED_GOOD',
    },
    facility: {
      facility_code: 'MIAMI',
      facility_name: 'Miami',
    },
    inspection_plan: {
      plan_code: 'QC-PLAN-1',
      plan_version_code: '1',
      status: 'ACTIVE',
      effective_from: null,
      effective_to: null,
    },
    measurements: [],
    nonconformance: null,
    quality_hold: null,
    dispositions: [],
    approval_requests: [],
    approval_assignments: [],
    evidence_gaps: [],
  },
  provider: 'gemini',
  model: 'gemini-3.5-flash-lite',
}

beforeEach(() => {
  vi.resetAllMocks()
})

describe('Quality Team Agent sample conversation', () => {
  it('submits the sample question and renders summary, findings, and evidence gaps', async () => {
    mockedRunAgent.mockResolvedValue(investigationAnswer)
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Why did this sample fail?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText(investigationAnswer.summary)).toBeInTheDocument()
    expect(screen.getByText('The pH measurement is recorded as FAIL.')).toBeInTheDocument()
    expect(screen.getByText('The batch is on quality hold.')).toBeInTheDocument()
    expect(screen.getByText('No approved quality document is available.')).toBeInTheDocument()
    expect(screen.getByText('Provider: gemini · Model: gemini-3.5-flash-lite')).toBeInTheDocument()
    expect(mockedRunAgent).toHaveBeenCalledWith(sampleNumber, 'Why did this sample fail?')
  })

  it('does not render empty findings or evidence-gap sections', async () => {
    mockedRunAgent.mockResolvedValue({
      ...investigationAnswer,
      key_findings: [],
      evidence_gaps: [],
    })
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Summarize this sample.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText(investigationAnswer.summary)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Key findings' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Evidence gaps' })).not.toBeInTheDocument()
  })

  it('displays authorization and service errors', async () => {
    mockedRunAgent.mockRejectedValue(
      new QualityApiError('You do not have permission to investigate this sample at its facility.', 403),
    )
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Investigate this sample.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'You do not have permission to investigate this sample',
    )
  })

  it('does not submit a blank question', () => {
    render(<QualityAssistant sampleNumber={sampleNumber} />)
    expect(screen.getByRole('button', { name: 'Ask Quality Team Agent' })).toBeDisabled()
  })

  it('shows a pending state and prevents duplicate submissions', async () => {
    let resolveRequest!: (value: QualityTeamAgentInvestigation) => void
    mockedRunAgent.mockReturnValue(
      new Promise((resolve) => {
        resolveRequest = resolve
      }),
    )
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Why did this sample fail?' },
    })
    const submitButton = screen.getByRole('button', { name: 'Ask Quality Team Agent' })
    fireEvent.click(submitButton)

    expect(screen.getByRole('status')).toHaveTextContent('Reviewing authorized sample evidence')
    expect(submitButton).toBeDisabled()
    expect(mockedRunAgent).toHaveBeenCalledTimes(1)

    resolveRequest(investigationAnswer)
    expect(await screen.findByText(investigationAnswer.summary)).toBeInTheDocument()
    expect(submitButton).toBeEnabled()
  })

  it('allows a retry after a failed request', async () => {
    mockedRunAgent
      .mockRejectedValueOnce(new Error('Temporary provider failure.'))
      .mockResolvedValueOnce(investigationAnswer)
    render(<QualityAssistant sampleNumber={sampleNumber} />)

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'Investigate this sample.' },
    })
    const submitButton = screen.getByRole('button', { name: 'Ask Quality Team Agent' })
    fireEvent.click(submitButton)

    expect(await screen.findByRole('alert')).toHaveTextContent('Temporary provider failure.')
    expect(screen.queryByText(investigationAnswer.summary)).not.toBeInTheDocument()

    fireEvent.click(submitButton)
    expect(await screen.findByText(investigationAnswer.summary)).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(mockedRunAgent).toHaveBeenCalledTimes(2)
  })
})
