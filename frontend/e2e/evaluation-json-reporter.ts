import fs from 'node:fs'
import path from 'node:path'
import type { Reporter, TestCase, TestResult } from '@playwright/test/reporter'

interface EvaluationCase {
  case_id: string
  latency_ms: number
  expected_source_ids: string[]
  retrieved_source_ids: string[]
  citations: Array<{ valid: boolean }>
  passed: boolean
  provider_attempted: boolean
  provider_succeeded: null
}

export default class EvaluationJsonReporter implements Reporter {
  private readonly cases: EvaluationCase[] = []

  onTestEnd(test: TestCase, result: TestResult): void {
    const title = test.title.match(/^(QTA|SI)-\d{2}/)?.[0]
    if (!title) return

    this.cases.push({
      case_id: title,
      latency_ms: result.duration,
      expected_source_ids: [],
      retrieved_source_ids: [],
      citations: [],
      passed: result.status === 'passed',
      provider_attempted: false,
      provider_succeeded: null,
    })
  }

  onEnd(): void {
    const outputPath = path.resolve(
      process.env.QUALITY_EVAL_OUTPUT ?? 'test-results/quality-agent-evaluation.json',
    )
    fs.mkdirSync(path.dirname(outputPath), { recursive: true })
    fs.writeFileSync(outputPath, JSON.stringify({
      run_id: `frontend-evaluation-${new Date().toISOString().replace(/[:.]/g, '-')}`,
      evaluation_set_version: 'quality-agent-frontend-v1',
      commit_sha: process.env.GIT_COMMIT_SHA ?? 'unknown',
      run_at: new Date().toISOString(),
      suite_class: 'MOCKED_FRONTEND_REGRESSION',
      cases: this.cases,
    }, null, 2) + '\n', 'utf8')
    console.log(`\nSanitized frontend evaluation results: ${outputPath}`)
  }
}
