
import type { QualitySampleInvestigation } from '../types/quality'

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
