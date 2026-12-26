export interface QualityAssistantCitation {
  source_id: string
  source_type: string
  title: string
  document_version: number | null
  page_start: number | null
  page_end: number | null
  section_path: string | null
  chunk_ordinal: number | null
}

export interface QualityAssistantResponse {
  sample_number: string
  answer: string
  citations: QualityAssistantCitation[]
  evidence_gaps: string[]
  provider: string
  model: string
  trace_id: string
}

function getCsrfToken(): string {
  const cookie = document.cookie.split('; ').find((item) => item.startsWith('ef_csrf='))
  return cookie ? decodeURIComponent(cookie.substring('ef_csrf='.length)) : ''
}

export async function askQualityAssistant(
  sampleNumber: string,
  question: string,
): Promise<QualityAssistantResponse> {
  const normalizedSampleNumber = sampleNumber.trim()
  const normalizedQuestion = question.trim()
  if (!normalizedSampleNumber) throw new Error('Search for a Sample Number first.')
  if (normalizedQuestion.length < 3 || normalizedQuestion.length > 1200) {
    throw new Error('Enter a question between 3 and 1,200 characters.')
  }

  const response = await fetch('/api/v1/quality/assistant/investigations', {
    method: 'POST',
    credentials: 'include',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      'X-CSRF-Token': getCsrfToken(),
    },
    body: JSON.stringify({ sample_number: normalizedSampleNumber, question: normalizedQuestion }),
  })

  if (!response.ok) {
    const messages: Record<number, string> = {
      401: 'Your session has expired. Sign in with Microsoft again.',
      403: 'You are not authorized to investigate this sample.',
      404: 'Sample Number not found.',
      502: 'The assistant could not complete the investigation.',
      503: 'The assistant or AI provider is not configured.',
      504: 'The assistant request timed out. Please try again.',
    }
    throw new Error(messages[response.status] ?? `Assistant request failed (HTTP ${response.status}).`)
  }
  return (await response.json()) as QualityAssistantResponse
}
