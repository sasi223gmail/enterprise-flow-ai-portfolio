import fs from 'node:fs'
import path from 'node:path'
import { performance } from 'node:perf_hooks'
import { test, expect, type Page, type TestInfo, type Request } from '@playwright/test'

interface LiveEvaluationCase {
  case_id: string
  question: string
  sample_number?: string
  batch_number?: string
  expected_source_ids?: string[]
  expected_status?: 'ANSWERED' | 'INSUFFICIENT_EVIDENCE'
  expected_provider?: string | null
  minimum_citations?: number
}

interface LiveMeasurement {
  case_id: string
  latency_ms: null
  api_latency_ms: number | null
  browser_latency_ms: number | null
  expected_source_ids: string[]
  retrieved_source_ids: string[]
  retrieval_observed: boolean
  citations: Array<{ valid: boolean; source_id: string }>
  passed: boolean
  provider_attempted: boolean
  provider_succeeded: boolean | null
  provider: string | null
  model: string | null
  http_status: number | null
  answer_status: string | null
}

const casesPath = path.resolve(
  process.env.QUALITY_LIVE_CASES_FILE ?? 'live-evaluation-cases.json',
)

function loadCases(): LiveEvaluationCase[] {
  if (!fs.existsSync(casesPath)) {
    throw new Error(
      `Live evaluation cases file not found: ${casesPath}. Copy live-evaluation-cases.example.json to live-evaluation-cases.json and configure read-only test cases.`,
    )
  }

  const parsed: unknown = JSON.parse(fs.readFileSync(casesPath, 'utf8'))
  if (!parsed || typeof parsed !== 'object' || !Array.isArray((parsed as { cases?: unknown }).cases)) {
    throw new Error('Live evaluation case file must contain a cases array.')
  }

  const cases = (parsed as { cases: LiveEvaluationCase[] }).cases
  if (cases.length === 0) throw new Error('Live evaluation cases array cannot be empty.')
  const ids = new Set<string>()

  for (const item of cases) {
    if (!item || typeof item.case_id !== 'string' || !item.case_id.trim()) {
      throw new Error('Every live evaluation case requires a non-empty case_id.')
    }
    if (ids.has(item.case_id)) throw new Error(`Duplicate live case_id: ${item.case_id}`)
    ids.add(item.case_id)
    if (typeof item.question !== 'string' || !item.question.trim()) {
      throw new Error(`Live case ${item.case_id} requires a question.`)
    }
    if (item.sample_number && item.batch_number) {
      throw new Error(`Live case ${item.case_id} cannot specify both sample_number and batch_number.`)
    }
    if (item.expected_source_ids && !item.expected_source_ids.every(id => typeof id === 'string')) {
      throw new Error(`Live case ${item.case_id} expected_source_ids must contain strings.`)
    }
    if (item.minimum_citations !== undefined &&
      (!Number.isInteger(item.minimum_citations) || item.minimum_citations < 0)) {
      throw new Error(`Live case ${item.case_id} minimum_citations must be a non-negative integer.`)
    }
  }
  return cases
}

async function openLiveAssistant(page: Page): Promise<void> {
  await page.goto('/')
  await expect(page.locator('.user-session')).toBeVisible({ timeout: 30_000 })
  await page.getByRole('button', { name: 'Quality Team Agent' }).click()
  await expect(
    page.getByRole('heading', { name: 'Quality Team Agent', level: 1 }),
  ).toBeVisible()
  await expect(page.getByLabel('Your question $')).toBeVisible()
}

function isValidCitation(value: Record<string, unknown>): boolean {
  return (
    typeof value.source_id === 'string' && value.source_id.trim().length > 0 &&
    typeof value.document_id === 'string' && value.document_id.trim().length > 0 &&
    typeof value.document_title === 'string' && value.document_title.trim().length > 0 &&
    typeof value.document_version === 'number' &&
    Number.isInteger(value.document_version) && value.document_version > 0 &&
    typeof value.chunk_id === 'string' && value.chunk_id.trim().length > 0 &&
    typeof value.chunk_set_id === 'string' && value.chunk_set_id.trim().length > 0
  )
}

async function evaluateCase(page: Page, item: LiveEvaluationCase, testInfo: TestInfo): Promise<void> {
  const measurement: LiveMeasurement = {
    case_id: item.case_id,
    latency_ms: null,
    api_latency_ms: null,
    browser_latency_ms: null,
    expected_source_ids: item.expected_source_ids ?? [],
    retrieved_source_ids: [],
    retrieval_observed: false,
    citations: [],
    passed: false,
    provider_attempted: false,
    provider_succeeded: null,
    provider: null,
    model: null,
    http_status: null,
    answer_status: null,
  }

  let requestStartedAt: number | null = null
  const requestHandler = (request: Request) => {
    if (request.method() === 'POST' && request.url().endsWith('/api/v1/quality/assistant')) {
      requestStartedAt = Date.now()
    }
  }
  page.on('request', requestHandler)

  try {
    await openLiveAssistant(page)
    if (item.sample_number) {
      await page.getByLabel('Sample Number (optional)').fill(item.sample_number)
    }
    if (item.batch_number) {
      await page.getByLabel('Batch Number (optional)').fill(item.batch_number)
    }
    await page.getByLabel('Your question $').fill(item.question)

    const responsePromise = page.waitForResponse(response =>
      response.request().method() === 'POST' &&
      response.url().endsWith('/api/v1/quality/assistant'),
    )
    const browserStartedAt = performance.now()
    await page.getByRole('button', { name: 'Ask Quality Team Agent' }).click()
    const response = await responsePromise
    measurement.http_status = response.status()
    if (requestStartedAt !== null) {
      measurement.api_latency_ms = Math.max(0, Date.now() - requestStartedAt)
    }

    if (!response.ok()) {
      measurement.provider_attempted = [502, 504].includes(response.status())
      measurement.provider_succeeded = measurement.provider_attempted ? false : null
      throw new Error(
        `Assistant API returned HTTP ${response.status()} for ${item.case_id}. Check backend availability, Entra permissions, Gemini configuration, and approved retrieval evidence.`,
      )
    }

    const payload = await response.json() as {
      answer?: string
      status?: string
      citations?: Array<Record<string, unknown>>
      provider?: string | null
      model?: string | null
      retrieved_source_ids?: string[]
    }
    if (typeof payload.answer !== 'string' || !payload.answer.trim()) {
      throw new Error(`Assistant response for ${item.case_id} did not contain an answer.`)
    }

    measurement.answer_status = payload.status ?? null
    measurement.provider = payload.provider ?? null
    measurement.model = payload.model ?? null
    measurement.provider_attempted = Boolean(payload.provider)
    measurement.provider_succeeded = measurement.provider_attempted ? true : null
    const citations = Array.isArray(payload.citations) ? payload.citations : []
    measurement.citations = citations.map(citation => ({
      valid: isValidCitation(citation),
      source_id: typeof citation.source_id === 'string' ? citation.source_id : '',
    }))
    measurement.retrieval_observed = Array.isArray(payload.retrieved_source_ids)
    measurement.retrieved_source_ids = measurement.retrieval_observed
      ? [...new Set(payload.retrieved_source_ids!.filter(id => typeof id === 'string'))]
      : []

    await expect(page.locator('.assistant-answer-card').last()).toContainText(payload.answer)
    measurement.browser_latency_ms = Math.max(0, performance.now() - browserStartedAt)

    expect(payload.status).toBe(item.expected_status ?? 'ANSWERED')
    if (item.expected_provider !== undefined && item.expected_provider !== null) {
      expect(payload.provider?.toLowerCase()).toBe(item.expected_provider.toLowerCase())
      expect(payload.model).toBeTruthy()
    }
    expect(citations.length).toBeGreaterThanOrEqual(item.minimum_citations ?? 1)
    expect(
      measurement.citations.every(citation => citation.valid),
      'Every returned citation must include complete source provenance.',
    ).toBe(true)

    if (measurement.retrieval_observed) {
      const missing = measurement.expected_source_ids.filter(
        sourceId => !measurement.retrieved_source_ids.includes(sourceId),
      )
      expect(
        missing,
        `Expected source IDs missing from observed retrieval: ${missing.join(', ')}`,
      ).toEqual([])
    }
    measurement.passed = true
  } finally {
    page.off('request', requestHandler)
    await testInfo.attach('quality-live-measurement', {
      body: Buffer.from(JSON.stringify(measurement)),
      contentType: 'application/json',
    })
  }
}

let liveCases: LiveEvaluationCase[] = []
let configurationError: string | null = null
try {
  liveCases = loadCases()
} catch (error) {
  configurationError = error instanceof Error ? error.message : String(error)
}

test.describe('Quality Team Agent — live Entra/Gemini evaluation', () => {
  if (configurationError) {
    test('requires a valid local live evaluation case file', async () => {
      throw new Error(configurationError ?? 'Live evaluation configuration is invalid.')
    })
  }
  for (const item of liveCases) {
    test(`LIVE-${item.case_id} uses the real authenticated assistant API`, async ({ page }, testInfo) => {
      await evaluateCase(page, item, testInfo)
    })
  }
})
