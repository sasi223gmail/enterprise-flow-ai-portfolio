
import type { QualitySampleInvestigation } from '../types/quality'

export interface QualitySampleAISummary {
  sample_number: string
  summary: string
  provider: string
  model: string
}

export class QualityApiError extends Error {
  public readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'QualityApiError'
    this.status = status
  }
}

export async function getSampleInvestigation(
  sampleNumber: string,
): Promise<QualitySampleInvestigation> {
  const normalizedSampleNumber = sampleNumber.trim()

  if (!normalizedSampleNumber) {
    throw new Error('Enter a Sample Number.')
  }

  const response = await fetch(
    `/api/v1/quality/samples/${encodeURIComponent(normalizedSampleNumber)}/investigation`,
    {
      method: 'GET',
      credentials: 'include',
      headers: {
        Accept: 'application/json',
      },
    },
  )

  if (!response.ok) {
    const messages: Record<number, string> = {
      401: 'Your session has expired or you are not signed in. Please sign in with Microsoft.',
      403: 'You do not have permission to view this sample at its facility.',
      404: 'Sample Number not found.',
      500: 'The quality investigation service encountered an error.',
      503: 'The quality investigation service is currently unavailable.',
    }

    throw new QualityApiError(
      messages[response.status] ??
        `Unable to retrieve sample investigation (HTTP ${response.status}).`,
      response.status,
    )
  }

  return (await response.json()) as QualitySampleInvestigation
}

function getCsrfToken(): string {
  const cookie = document.cookie
    .split('; ')
    .find((item) => item.startsWith('ef_csrf='))

  return cookie ? decodeURIComponent(cookie.substring('ef_csrf='.length)) : ''
}

export async function generateSampleAISummary(
  sampleNumber: string,
): Promise<QualitySampleAISummary> {
  const normalizedSampleNumber = sampleNumber.trim()

  if (!normalizedSampleNumber) {
    throw new Error('Enter a Sample Number.')
  }

  const response = await fetch(
    `/api/v1/quality/samples/${encodeURIComponent(normalizedSampleNumber)}/ai-summary`,
    {
      method: 'POST',
      credentials: 'include',
      headers: {
        Accept: 'application/json',
        'X-CSRF-Token': getCsrfToken(),
      },
    },
  )

  if (!response.ok) {
    const messages: Record<number, string> = {
      401: 'Your session has expired. Please sign in with Microsoft.',
      403: 'You do not have permission to generate a summary for this sample.',
      404: 'Sample Number not found.',
      502: 'The AI provider could not generate the summary.',
      503: 'The AI summary service is unavailable or not configured.',
      504: 'The AI summary request timed out. Please try again.',
    }

    throw new QualityApiError(
      messages[response.status] ??
        `Unable to generate AI summary (HTTP ${response.status}).`,
      response.status,
    )
  }

  return (await response.json()) as QualitySampleAISummary
}


export interface QualityAssistantCitation {
  source_id: string
  document_id: string
  document_title: string
  document_version: number
  chunk_id: string
  chunk_set_id: string
  page_start: number | null
  page_end: number | null
  section_path: string | null
}

export interface QualityAssistantAnswer {
  sample_number: string
  answer: string
  status: 'ANSWERED' | 'INSUFFICIENT_EVIDENCE'
  citations: QualityAssistantCitation[]
  provider: string | null
  model: string | null
}

export async function askQualityAssistant(
  sampleNumber: string,
  question: string,
): Promise<QualityAssistantAnswer> {
  const normalizedSampleNumber = sampleNumber.trim()
  const normalizedQuestion = question.trim()

  if (!normalizedSampleNumber) {
    throw new Error('Enter a Sample Number.')
  }
  if (!normalizedQuestion) {
    throw new Error('Enter a question.')
  }

  const response = await fetch(
    `/api/v1/quality/samples/${encodeURIComponent(normalizedSampleNumber)}/assistant`,
    {
      method: 'POST',
      credentials: 'include',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        'X-CSRF-Token': getCsrfToken(),
      },
      body: JSON.stringify({ question: normalizedQuestion }),
    },
  )

  if (!response.ok) {
    const messages: Record<number, string> = {
      401: 'Your session has expired. Please sign in with Microsoft.',
      403: 'You do not have permission to retrieve approved quality documents for this sample.',
      404: 'Sample Number not found.',
      422: 'Enter a valid quality question.',
      502: 'The AI provider could not generate a grounded answer.',
      503: 'The Quality Assistant is unavailable or not configured.',
      504: 'The Quality Assistant request timed out. Please try again.',
    }

    throw new QualityApiError(
      messages[response.status] ??
        `Unable to ask the Quality Assistant (HTTP ${response.status}).`,
      response.status,
    )
  }

  return (await response.json()) as QualityAssistantAnswer
}

export interface QualityTeamAgentInvestigation {
  sample_number: string
  tool_name: string
  summary: string
  key_findings: string[]
  evidence_gaps: string[]
  investigation: QualitySampleInvestigation
  provider: string
  model: string
}

export async function runQualityTeamAgentInvestigation(
  sampleNumber: string,
  question: string,
): Promise<QualityTeamAgentInvestigation> {
  const normalizedSampleNumber = sampleNumber.trim()
  const normalizedQuestion = question.trim()

  if (!normalizedSampleNumber) {
    throw new Error('Enter a Sample Number.')
  }
  if (!normalizedQuestion) {
    throw new Error('Enter a question.')
  }

  const response = await fetch('/api/v1/quality/agent/investigations', {
    method: 'POST',
    credentials: 'include',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      'X-CSRF-Token': getCsrfToken(),
    },
    body: JSON.stringify({
      sample_number: normalizedSampleNumber,
      question: normalizedQuestion,
    }),
  })

  if (!response.ok) {
    const messages: Record<number, string> = {
      401: 'Your session has expired. Please sign in with Microsoft.',
      403: 'You do not have permission to investigate this sample at its facility.',
      404: 'Sample Number not found.',
      422: 'Enter a valid sample number and quality question.',
      502: 'The AI provider could not complete the investigation.',
      503: 'The Quality Team Agent is unavailable or not configured.',
      504: 'The Quality Team Agent request timed out. Please try again.',
    }

    throw new QualityApiError(
      messages[response.status] ??
        `Unable to run the Quality Team Agent investigation (HTTP ${response.status}).`,
      response.status,
    )
  }

  return (await response.json()) as QualityTeamAgentInvestigation
}



export interface QualityTeamAgentContext {
  sample_number?: string
  batch_number?: string
  customer_code?: string
  product_code?: string
  effective_on?: string
}

export interface QualityTeamAgentAnswer {
  answer: string
  status: 'ANSWERED' | 'INSUFFICIENT_EVIDENCE'
  citations: QualityAssistantCitation[]
  retrieved_source_ids: string[]
  provider: string | null
  model: string | null
  customer_code: string | null
  product_code: string | null
  specification_resolution: string | null
  sample_number: string | null
  batch_number: string | null
}

/**
 * Ask the unified, read-only Quality Team Agent.
 *
 * Context is optional: questions may be general MQT questions, or be scoped
 * to one authorized sample, batch, or governed customer specification.
 */
export async function askQualityTeamAgent(
  question: string,
  context: QualityTeamAgentContext = {},
): Promise<QualityTeamAgentAnswer> {
  const normalizedQuestion = question.trim()
  const normalizedSample = context.sample_number?.trim().toUpperCase()
  const normalizedBatch = context.batch_number?.trim().toUpperCase()

  if (!normalizedQuestion) {
    throw new Error('Enter a question.')
  }
  if (normalizedSample && normalizedBatch) {
    throw new Error('Select a Sample Number or a Batch Number, not both.')
  }

  const payload = {
    question: normalizedQuestion,
    ...(normalizedSample ? { sample_number: normalizedSample } : {}),
    ...(normalizedBatch ? { batch_number: normalizedBatch } : {}),
    ...(context.customer_code ? { customer_code: context.customer_code } : {}),
    ...(context.product_code?.trim()
      ? { product_code: context.product_code.trim() }
      : {}),
    ...(context.effective_on ? { effective_on: context.effective_on } : {}),
  }

  const response = await fetch('/api/v1/quality/assistant', {
    method: 'POST',
    credentials: 'include',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      'X-CSRF-Token': getCsrfToken(),
    },
    body: JSON.stringify(payload),
  })

  if (!response.ok) {
    const messages: Record<number, string> = {
      401: 'Your session has expired. Please sign in with Microsoft.',
      403: 'You do not have permission to access the requested quality evidence.',
      404: 'The requested sample, batch, or customer specification was not found.',
      409: 'The requested context or customer specification is ambiguous or inconsistent.',
      422: 'Enter a valid quality question and context.',
      502: 'The AI provider could not generate an evidence-grounded answer.',
      503: 'The Quality Team Agent is unavailable or not configured.',
      504: 'The Quality Team Agent request timed out. Please try again.',
    }

    let message =
      messages[response.status] ??
      `Quality Team Agent request failed (HTTP ${response.status}).`

    if (response.status === 403) {
      try {
        const body = (await response.json()) as { detail?: unknown }
        if (typeof body.detail === 'string' && body.detail.trim()) {
          message = body.detail
        }
      } catch {
        // Keep the safe, user-facing fallback when the response has no JSON detail.
      }
    }

    throw new QualityApiError(message, response.status)
  }

  return (await response.json()) as QualityTeamAgentAnswer
}
