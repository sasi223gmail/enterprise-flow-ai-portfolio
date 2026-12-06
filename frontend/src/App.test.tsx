
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import App from './App'
import {
  generateSampleAISummary,
  getSampleInvestigation,
  askQualityAssistant,
  QualityApiError,
} from './api/quality'
import type { QualitySampleAISummary } from './api/quality'
import type { QualitySampleInvestigation } from './types/quality'
import { getSession } from './api/session'

vi.mock('./api/quality', () => ({
  getSampleInvestigation: vi.fn(),
  generateSampleAISummary: vi.fn(),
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

vi.mock('./api/session', () => ({
  getSession: vi.fn(),
}))

const mockedGetSession = vi.mocked(getSession)
const mockedGetSampleInvestigation = vi.mocked(getSampleInvestigation)
const mockedGenerateSampleAISummary = vi.mocked(generateSampleAISummary)
const mockedAskQualityAssistant = vi.mocked(askQualityAssistant)

const sampleNumber = 'SMP-BAT-2026-000125-001'

const sampleInvestigation: QualitySampleInvestigation = {
  sample: {
    sample_number: sampleNumber,
    sample_identifier: 'LIMS-001',
    sample_sequence: 1,
    status: 'FAILED',
    sampled_at: '2026-12-02T09:00:00Z',
    completed_at: '2026-12-02T09:30:00Z',
    inspection_plan_snapshot: {
      version: '2',
      criteria: 'Applied inspection criteria',
    },
    customer_requirement_snapshot: null,
  },
  batch: {
    batch_number: 'BAT-2026-000125',
    status: 'RELEASED',
    production_started_at: '2026-12-01T08:00:00Z',
    production_completed_at: '2026-12-01T12:00:00Z',
    formula_version_code: 'FORMULA-04',
    formula_snapshot: { formula: 'FORMULA-04' },
    packaging_configuration_code: 'PACK-01',
    packaging_configuration_snapshot: { configuration: 'PACK-01' },
    produced_quantity: 1000,
    unit_of_measure_code: 'LB',
  },
  product: {
    product_code: 'PROD-001',
    product_name: 'Industrial Product',
    product_type_code: 'FINISHED_GOOD',
  },
  facility: {
    facility_code: 'CHI-01',
    facility_name: 'Chicago Manufacturing',
  },
  inspection_plan: {
    plan_code: 'IP-001',
    plan_version_code: 'V2',
    status: 'ACTIVE',
    effective_from: '2026-01-01',
    effective_to: null,
  },
  measurements: [
    {
      measurement_sequence: 1,
      measurement_code: 'VISCOSITY',
      measurement_name: 'Viscosity',
      requirement_scope_code: 'INTERNAL',
      test_method_code: 'METHOD-01',
      numeric_value: 12.4,
      text_value: null,
      unit_of_measure_code: 'CP',
      result_code: 'PASS',
      measured_at: '2026-12-02T09:10:00Z',
      requirement_snapshot: { applied_requirement: 'Test requirement' },
    },
    {
      measurement_sequence: 2,
      measurement_code: 'COLOR',
      measurement_name: 'Color',
      requirement_scope_code: 'CUSTOMER',
      test_method_code: 'METHOD-02',
      numeric_value: 18.2,
      text_value: null,
      unit_of_measure_code: 'UNITS',
      result_code: 'FAIL',
      measured_at: '2026-12-02T09:20:00Z',
      requirement_snapshot: { applied_requirement: 'Customer requirement' },
    },
  ],
  nonconformance: {
    nonconformance_number: 'NC-2026-001',
    status: 'UNDER_REVIEW',
    reason_code: 'OUT_OF_SPEC',
    severity_code: 'MAJOR',
    description: 'Color result outside acceptance criteria.',
    detected_at: '2026-12-02T09:20:00Z',
    failure_evidence_snapshot: { failed_test: 'COLOR' },
  },
  quality_hold: {
    hold_number: 'QH-2026-001',
    status: 'ACTIVE',
    hold_reason_code: 'QUALITY_FAILURE',
    hold_description: 'Batch held for quality review.',
    placed_at: '2026-12-02T09:25:00Z',
    released_at: null,
    release_reason: null,
  },
  dispositions: [
    {
      disposition_code: 'REWORK',
      status: 'PENDING_APPROVAL',
      rationale: 'Rework proposed.',
      evidence_snapshot: { reason: 'Quality review' },
      proposed_at: '2026-12-02T09:40:00Z',
      decided_at: null,
    },
  ],
  approval_requests: [
    {
      request_code: 'APR-2026-001',
      status: 'PENDING',
      request_reason: 'Review rework proposal.',
      submitted_at: '2026-12-02T09:41:00Z',
      completed_at: null,
    },
  ],
  approval_assignments: [
    {
      status: 'PENDING',
      assignment_order: 1,
      assigned_at: '2026-12-02T09:42:00Z',
      completed_at: null,
    },
  ],
  evidence_gaps: [
    'Certificate of Analysis (COA) is not currently available.',
  ],
}

const aiSummaryResponse: QualitySampleAISummary = {
  sample_number: sampleNumber,
  summary:
    'The sample failed the customer color requirement. The viscosity measurement passed. The associated batch is on an active quality hold. Rework is proposed and awaiting approval.',
  provider: 'gemini',
  model: 'gemini-3.5-flash-lite',
}

beforeEach(() => {
  vi.resetAllMocks()
  mockedGetSession.mockResolvedValue(null)
})

describe('Sample Investigation screen', () => {
  it('shows the initial search state', () => {
    mockedGetSession.mockReturnValue(new Promise(() => {}))

    render(<App />)

    expect(
      screen.getByRole('heading', { name: 'Sample Investigation' }),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('heading', { name: 'Start a sample investigation' }),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('button', { name: 'Investigate sample' }),
    ).toBeDisabled()
  })

  it('retrieves and displays the sample investigation', async () => {
    mockedGetSampleInvestigation.mockResolvedValue(sampleInvestigation)

    render(<App />)

    fireEvent.change(screen.getByLabelText('Sample Number'), {
      target: { value: sampleNumber },
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Investigate sample' }),
    )

    expect(
      await screen.findByText('BAT-2026-000125'),
    ).toBeInTheDocument()

    expect(
      screen.getByText('Industrial Product (PROD-001)'),
    ).toBeInTheDocument()
    expect(screen.getByText('Chicago Manufacturing')).toBeInTheDocument()
    expect(screen.getByText('Viscosity')).toBeInTheDocument()
    expect(screen.getByText('Color')).toBeInTheDocument()
    expect(screen.getByText('NC-2026-001')).toBeInTheDocument()
    expect(screen.getByText('QH-2026-001')).toBeInTheDocument()
    expect(screen.getByText('REWORK')).toBeInTheDocument()
    expect(screen.getByText('APR-2026-001')).toBeInTheDocument()
    expect(
      screen.getByText(/Certificate of Analysis \(COA\)/),
    ).toBeInTheDocument()

    expect(mockedGetSampleInvestigation).toHaveBeenCalledWith(sampleNumber)
  })

  it('generates and displays the AI quality summary', async () => {
    mockedGetSampleInvestigation.mockResolvedValue(sampleInvestigation)
    mockedGenerateSampleAISummary.mockResolvedValue(aiSummaryResponse)

    render(<App />)

    fireEvent.change(screen.getByLabelText('Sample Number'), {
      target: { value: sampleNumber },
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Investigate sample' }),
    )

    expect(
      await screen.findByText('BAT-2026-000125'),
    ).toBeInTheDocument()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Generate AI quality summary',
      }),
    )

    expect(
      await screen.findByText(aiSummaryResponse.summary),
    ).toBeInTheDocument()

    expect(screen.getByText(/Provider: gemini/)).toBeInTheDocument()
    expect(
      screen.getByText(/Model: gemini-3.5-flash-lite/),
    ).toBeInTheDocument()

    expect(mockedGenerateSampleAISummary).toHaveBeenCalledWith(sampleNumber)
  })

  it('displays an error when AI summary generation times out', async () => {
    mockedGetSampleInvestigation.mockResolvedValue(sampleInvestigation)
    mockedGenerateSampleAISummary.mockRejectedValue(
      new QualityApiError('The AI summary request timed out.', 504),
    )

    render(<App />)

    fireEvent.change(screen.getByLabelText('Sample Number'), {
      target: { value: sampleNumber },
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Investigate sample' }),
    )

    expect(
      await screen.findByText('BAT-2026-000125'),
    ).toBeInTheDocument()

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Generate AI quality summary',
      }),
    )

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The AI summary request timed out.',
    )
  })

  it('displays empty states when optional quality records are absent', async () => {
    mockedGetSampleInvestigation.mockResolvedValue({
      ...sampleInvestigation,
      nonconformance: null,
      quality_hold: null,
      dispositions: [],
      approval_requests: [],
      approval_assignments: [],
      evidence_gaps: [],
    })

    render(<App />)

    fireEvent.change(screen.getByLabelText('Sample Number'), {
      target: { value: sampleNumber },
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Investigate sample' }),
    )

    expect(
      await screen.findByText(
        'No nonconformance is associated with this sample.',
      ),
    ).toBeInTheDocument()

    expect(
      screen.getByText('No quality hold is associated with this sample.'),
    ).toBeInTheDocument()

    expect(
      screen.getByText('No disposition has been proposed.'),
    ).toBeInTheDocument()

    expect(
      screen.getByText('No approval requests are recorded.'),
    ).toBeInTheDocument()
  })

  it.each([
    [401, 'Your session has expired'],
    [403, 'You do not have permission'],
    [404, 'Sample Number not found.'],
  ])('displays the appropriate HTTP %i error', async (status, message) => {
    mockedGetSampleInvestigation.mockRejectedValue(
      new QualityApiError(message, status),
    )

    render(<App />)

    fireEvent.change(screen.getByLabelText('Sample Number'), {
      target: { value: 'SMP-UNKNOWN' },
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Investigate sample' }),
    )

    expect(await screen.findByRole('alert')).toHaveTextContent(message)

    if (status === 401) {
      expect(
        screen.getByRole('link', { name: 'Sign in with Microsoft' }),
      ).toHaveAttribute('href', '/api/v1/auth/login')
    }
  })

  it('shows a generic error when the API request fails unexpectedly', async () => {
    mockedGetSampleInvestigation.mockRejectedValue(
      new Error('Network connection failed'),
    )

    render(<App />)

    fireEvent.change(screen.getByLabelText('Sample Number'), {
      target: { value: 'SMP-UNKNOWN' },
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Investigate sample' }),
    )

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Network connection failed',
    )
  })

  it('shows a loading state while checking the authenticated session', () => {
    mockedGetSession.mockReturnValue(new Promise(() => {}))

    render(<App />)

    expect(screen.getByText('Checking session…')).toBeInTheDocument()
    expect(
      screen.queryByRole('link', { name: 'Sign in with Microsoft' }),
    ).not.toBeInTheDocument()
  })

  it('displays authenticated user and organization information', async () => {
    mockedGetSession.mockResolvedValue({
      authenticated: true,
      user: {
        display_name: 'Quality Viewer',
        email: 'quality@example.com',
      },
      organization: {
        code: 'NORTHSTAR',
        name: 'Northstar Chocolate Manufacturing Group',
      },
    })

    render(<App />)

    expect(await screen.findByText('Quality Viewer')).toBeInTheDocument()
    expect(screen.getByText('quality@example.com')).toBeInTheDocument()
    expect(
      screen.getByText('Northstar Chocolate Manufacturing Group'),
    ).toBeInTheDocument()

    expect(
      screen.queryByRole('link', { name: 'Sign in with Microsoft' }),
    ).not.toBeInTheDocument()
  })

  it('shows Microsoft sign-in when the session is unauthenticated', async () => {
    mockedGetSession.mockResolvedValue(null)

    render(<App />)

    expect(
      await screen.findByRole('link', { name: 'Sign in with Microsoft' }),
    ).toHaveAttribute('href', '/api/v1/auth/login')
  })

  it('displays an error when session verification fails', async () => {
    mockedGetSession.mockRejectedValue(
      new Error('Unable to verify your sign-in session. Please try again.'),
    )

    render(<App />)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to verify your sign-in session.',
    )
  })

  it('shows a loading state while retrieving investigation data', async () => {
    let resolveRequest!: (value: QualitySampleInvestigation) => void

    mockedGetSampleInvestigation.mockReturnValue(
      new Promise((resolve) => {
        resolveRequest = resolve
      }),
    )

    render(<App />)

    fireEvent.change(screen.getByLabelText('Sample Number'), {
      target: { value: sampleNumber },
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Investigate sample' }),
    )

    expect(screen.getByRole('status')).toHaveTextContent(
      'Retrieving sample evidence',
    )

    resolveRequest(sampleInvestigation)

    await waitFor(() => {
      expect(screen.getByText('BAT-2026-000125')).toBeInTheDocument()
    })
  })

  it('completes the sample investigation to Quality Assistant interaction', async () => {
    mockedGetSampleInvestigation.mockResolvedValue(sampleInvestigation)
    mockedAskQualityAssistant.mockResolvedValue({
      sample_number: sampleNumber,
      answer: 'Revision 2 sets the moisture maximum at 2.3 percent [S1].',
      status: 'ANSWERED',
      citations: [
        {
          source_id: 'S1',
          document_id: 'synthetic-spec',
          document_title: 'Northstar Semi-Sweet Chocolate Chips — Quality Specification',
          document_version: 2,
          chunk_id: 'synthetic-chunk',
          chunk_set_id: 'synthetic-chunk-set',
          page_start: 4,
          page_end: 4,
          section_path: '4.2 Finished-product acceptance criteria — Revision 2',
        },
      ],
      provider: 'gemini',
      model: 'gemini-3.5-flash-lite',
    })

    render(<App />)

    fireEvent.change(screen.getByLabelText('Sample Number'), {
      target: { value: sampleNumber },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Investigate sample' }))

    expect(await screen.findByText('BAT-2026-000125')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Your quality question'), {
      target: { value: 'What is the current moisture maximum?' },
    })
    fireEvent.click(
      screen.getByRole('button', { name: 'Ask Quality Assistant' }),
    )

    expect(
      await screen.findByText(
        'Revision 2 sets the moisture maximum at 2.3 percent [S1].',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        '[S1] Northstar Semi-Sweet Chocolate Chips — Quality Specification',
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('Version 2')).toBeInTheDocument()
    expect(mockedAskQualityAssistant).toHaveBeenCalledWith(
      sampleNumber,
      'What is the current moisture maximum?',
    )
  })

})
