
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
