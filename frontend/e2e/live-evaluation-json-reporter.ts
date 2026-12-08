import fs from 'node:fs'
import path from 'node:path'
import type { Reporter, TestCase, TestResult } from '@playwright/test/reporter'

interface LiveEvaluationCase {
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

export default class LiveEvaluationJsonReporter implements Reporter {
  private readonly cases: LiveEvaluationCase[] = []

  onTestEnd(_test: TestCase, result: TestResult): void {
    const attachment = result.attachments.find(
      item => item.name === 'quality-live-measurement' && item.body,
    )
    if (!attachment?.body) return

    try {
      const measurement = JSON.parse(attachment.body.toString()) as LiveEvaluationCase
      measurement.passed = result.status === 'passed' && measurement.passed
      this.cases.push(measurement)
    } catch (error) {
      console.error('Unable to parse live evaluation measurement attachment:', error)
    }
  }

  onEnd(): void {
    const outputPath = path.resolve(
      process.env.QUALITY_LIVE_EVAL_OUTPUT ??
        'test-results/quality-agent-live-evaluation.json',
    )
    fs.mkdirSync(path.dirname(outputPath), { recursive: true })
    const payload = {
      run_id: `live-quality-evaluation-${new Date().toISOString().replace(/[:.]/g, '-')}`,
      evaluation_set_version: process.env.QUALITY_LIVE_EVALUATION_SET_VERSION ??
        'mqt-quality-live-v1',
      commit_sha: process.env.GIT_COMMIT_SHA ?? 'unknown',
      run_at: new Date().toISOString(),
      suite_class: 'LIVE_ENTRA_GEMINI_EVALUATION',
      authentication: 'REAL_ENTRA_STORAGE_STATE',
      backend_mode: 'LIVE_API_NO_ROUTE_MOCKS',
      cases: this.cases,
    }
    fs.writeFileSync(outputPath, JSON.stringify(payload, null, 2) + '\n', 'utf8')
    console.log(`\nSanitized live evaluation results: ${outputPath}`)
  }
}
