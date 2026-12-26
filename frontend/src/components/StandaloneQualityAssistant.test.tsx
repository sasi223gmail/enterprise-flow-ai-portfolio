import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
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
  retrieved_source_ids: [],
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
  it('explains organization-level and facility-level document access', () => {
    render(<StandaloneQualityAssistant />)

    expect(screen.getByText(
      /Organization-level approved documents are available to Quality users with the required permissions\./,
    )).toBeInTheDocument()
    expect(screen.getByText(
      /Facility-level documents are limited to users authorized for that facility/,
    )).toBeInTheDocument()
  })

  it('renders source-grounded answers with Markdown formatting in the conversation', async () => {
    const markdownAnswer: QualityTeamAgentAnswer = {
      ...answer,
      answer: [
        'Based on the approved sources:',
        '',
        '* **Defining Quality Document:** *Northstar Semi-Sweet Chocolate Chips — Quality Specification* (Revision 2, Section 4.2) [S1].',
        '* **Approved Quality Requirements:**',
        '  * **Moisture:** Between 0.0 and 2.3 percent inclusive [S1].',
        '  * **Particle size:** Between 15 and 35 micrometers inclusive [S1].',
        '  * **Viscosity:** Between 1200 and 1800 centipoise inclusive [S1].',
        '',
        '*(Note: Revision 2 is the current revision and supersedes revision 1) [S1].*',
      ].join('\n'),
    }
    mockedAskAgent.mockResolvedValue(markdownAnswer)
    render(<StandaloneQualityAssistant />)

    fireEvent.change(screen.getByLabelText('Your question ' + '$'), {
      target: { value: 'What are the approved quality requirements for chocolate chips?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    const documentLabel = await screen.findByText('Defining Quality Document:')
    expect(documentLabel.tagName).toBe('STRONG')
    const documentName = screen.getByText('Northstar Semi-Sweet Chocolate Chips — Quality Specification')
    expect(documentName.tagName).toBe('EM')
    expect(screen.getByText('Moisture:')).toBeInTheDocument()
    expect(screen.getByText('Particle size:')).toBeInTheDocument()
    expect(screen.getByText('Viscosity:')).toBeInTheDocument()
    expect(screen.queryByText(/\*\*/)).not.toBeInTheDocument()
  })
  it('renders Markdown tables with adaptive column widths and aligned cells', async () => {
    mockedAskAgent.mockResolvedValue({
      ...answer,
      answer: [
        '| Parameter     | Minimum | Maximum | Unit        | Source |',
        '|---------------|---------|---------|-------------|--------|',
        '| Moisture      | 0.0     | 2.3     | percent     | [S1]   |',
        '| Particle size | 15      | 35      | micrometers | [S1]   |',
        '| Viscosity     | 1200    | 1800    | centipoise  | [S1]   |',
        '',
        'The approved specification is revision 2 [S1].',
      ].join('\n'),
    })
    render(<StandaloneQualityAssistant />)

    fireEvent.change(screen.getByLabelText('Your question $'), {
      target: { value: 'Show the approved quality requirements in a table.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    const table = await screen.findByRole('table')
    expect(within(table).getAllByRole('columnheader').map(cell => cell.textContent)).toEqual([
      'Parameter', 'Minimum', 'Maximum', 'Unit', 'Source',
    ])
    expect(within(table).getAllByRole('row')).toHaveLength(4)
    expect(within(table).getByText('Particle size')).toBeInTheDocument()
    expect(within(table).getByText('micrometers')).toBeInTheDocument()
    expect(within(table).getByText('1200')).toBeInTheDocument()
    expect(table).toHaveStyle({ tableLayout: 'auto', width: '100%' })
  })

  it('shows the newest answer immediately before older conversation answers', async () => {
    mockedAskAgent
      .mockResolvedValueOnce({ ...answer, answer: 'First answer in history.' })
      .mockResolvedValueOnce({ ...answer, answer: 'Newest answer in history.' })
    render(<StandaloneQualityAssistant />)

    const questionInput = screen.getByLabelText('Your question 
    mockedAskAgent.mockResolvedValue(answer)
    render(<StandaloneQualityAssistant />)

    fireEvent.change(screen.getByLabelText('Your question $'), {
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
    fireEvent.change(screen.getByLabelText('Your question $'), {
      target: { value: 'Summarize batch status and associated quality results.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText(answer.answer)).toBeInTheDocument()
    expect(mockedAskAgent).toHaveBeenCalledWith(
      'Summarize batch status and associated quality results.',
      { batch_number: 'BAT-2026-000125' },
    )
  })

  it('requires a product code when customer context is selected', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [{ customer_code: 'MARS01', display_name: 'Mars Foods', is_synthetic: true }],
    }))
    mockedAskAgent.mockResolvedValue(answer)
    render(<StandaloneQualityAssistant />)
    await screen.findByRole('option', { name: /Mars Foods/ })

    fireEvent.change(screen.getByLabelText('Customer context (optional) #'), {
      target: { value: 'MARS01' },
    })
    fireEvent.change(screen.getByLabelText('Your question $'), {
      target: { value: 'What customer requirements apply?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Enter a product code when customer context is selected.',
    )
    expect(mockedAskAgent).not.toHaveBeenCalled()

    fireEvent.change(screen.getByLabelText(/Product code/), {
      target: { value: 'NS-CHIPS' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText(answer.answer)).toBeInTheDocument()
    expect(mockedAskAgent).toHaveBeenCalledWith(
      'What customer requirements apply?',
      { customer_code: 'MARS01', product_code: 'NS-CHIPS' },
    )
  })

  it('exposes the question and customer reference markers in accessible labels and guidance', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false,
      status: 503,
    }))
    render(<StandaloneQualityAssistant />)

    expect(screen.getByLabelText('Your question $')).toBeInTheDocument()
    expect(screen.getByLabelText('Customer context (optional) #')).toBeInTheDocument()
    expect(screen.getByText(
      '$ Only the question is required for general MQT questions. When customer context is selected, provide a product code as well. Sample, batch, and effective-date context remain optional. Answers are evidence-grounded, advisory, and read-only.',
    )).toBeInTheDocument()
    expect(await screen.findByRole('status')).toHaveTextContent(
      '# Customer-specific context is unavailable for this account. You can still ask general MQT questions or investigate an authorized sample or batch.',
    )
  })
})
)
    fireEvent.change(questionInput, { target: { value: 'First question?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))
    expect(await screen.findByText('First answer in history.')).toBeInTheDocument()

    fireEvent.change(questionInput, { target: { value: 'Second question?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))
    expect(await screen.findByText('Newest answer in history.')).toBeInTheDocument()

    const answerCards = document.querySelectorAll('.assistant-answer-card')
    expect(answerCards).toHaveLength(2)
    expect(answerCards[0]).toHaveTextContent('Second question?')
    expect(answerCards[0]).toHaveTextContent('Newest answer in history.')
    expect(answerCards[1]).toHaveTextContent('First question?')
    expect(answerCards[1]).toHaveTextContent('First answer in history.')
  })

  it('submits a general MQT question without requiring sample or batch context', async () => {
    mockedAskAgent.mockResolvedValue(answer)
    render(<StandaloneQualityAssistant />)

    fireEvent.change(screen.getByLabelText('Your question $'), {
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
    fireEvent.change(screen.getByLabelText('Your question $'), {
      target: { value: 'Summarize batch status and associated quality results.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText(answer.answer)).toBeInTheDocument()
    expect(mockedAskAgent).toHaveBeenCalledWith(
      'Summarize batch status and associated quality results.',
      { batch_number: 'BAT-2026-000125' },
    )
  })

  it('requires a product code when customer context is selected', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [{ customer_code: 'MARS01', display_name: 'Mars Foods', is_synthetic: true }],
    }))
    mockedAskAgent.mockResolvedValue(answer)
    render(<StandaloneQualityAssistant />)
    await screen.findByRole('option', { name: /Mars Foods/ })

    fireEvent.change(screen.getByLabelText('Customer context (optional) #'), {
      target: { value: 'MARS01' },
    })
    fireEvent.change(screen.getByLabelText('Your question $'), {
      target: { value: 'What customer requirements apply?' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Enter a product code when customer context is selected.',
    )
    expect(mockedAskAgent).not.toHaveBeenCalled()

    fireEvent.change(screen.getByLabelText(/Product code/), {
      target: { value: 'NS-CHIPS' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask Quality Team Agent' }))

    expect(await screen.findByText(answer.answer)).toBeInTheDocument()
    expect(mockedAskAgent).toHaveBeenCalledWith(
      'What customer requirements apply?',
      { customer_code: 'MARS01', product_code: 'NS-CHIPS' },
    )
  })

  it('exposes the question and customer reference markers in accessible labels and guidance', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false,
      status: 503,
    }))
    render(<StandaloneQualityAssistant />)

    expect(screen.getByLabelText('Your question $')).toBeInTheDocument()
    expect(screen.getByLabelText('Customer context (optional) #')).toBeInTheDocument()
    expect(screen.getByText(
      '$ Only the question is required for general MQT questions. When customer context is selected, provide a product code as well. Sample, batch, and effective-date context remain optional. Answers are evidence-grounded, advisory, and read-only.',
    )).toBeInTheDocument()
    expect(await screen.findByRole('status')).toHaveTextContent(
      '# Customer-specific context is unavailable for this account. You can still ask general MQT questions or investigate an authorized sample or batch.',
    )
  })
})
