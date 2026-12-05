import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { QualityAssistantPanel } from './QualityAssistantPanel'
import { askQualityAssistant } from '../api/qualityAssistant'

vi.mock('../api/qualityAssistant', () => ({ askQualityAssistant: vi.fn() }))

describe('QualityAssistantPanel', () => {
  it('submits the current sample question and renders citations', async () => {
    vi.mocked(askQualityAssistant).mockResolvedValue({
      sample_number: 'SMP-001',
      answer: 'The inspection failed [I1].',
      citations: [{
        source_id: 'I1', source_type: 'QUALITY_INVESTIGATION',
        title: 'Sample investigation SMP-001', document_version: null,
        page_start: null, page_end: null, section_path: null, chunk_ordinal: null,
      }],
      evidence_gaps: [], provider: 'test', model: 'fake', trace_id: 'trace-1',
    })
    render(<QualityAssistantPanel sampleNumber="SMP-001" />)
    fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'What failed?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask assistant' }))
    await waitFor(() => expect(askQualityAssistant).toHaveBeenCalledWith('SMP-001', 'What failed?'))
    expect(await screen.findByText(/The inspection failed/)).toBeInTheDocument()
    expect(screen.getByText(/Sample investigation SMP-001/)).toBeInTheDocument()
  })
})
