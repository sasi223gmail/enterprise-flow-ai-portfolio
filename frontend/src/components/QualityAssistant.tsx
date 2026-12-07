import { useState, type FormEvent } from 'react'
import {
  runQualityTeamAgentInvestigation,
  type QualityTeamAgentInvestigation,
  QualityApiError,
} from '../api/quality'

interface QualityAssistantProps {
  sampleNumber: string
}

export default function QualityAssistant({
  sampleNumber,
}: QualityAssistantProps) {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<QualityTeamAgentInvestigation | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setAnswer(null)

    try {
      const result = await runQualityTeamAgentInvestigation(sampleNumber, question)
      setAnswer(result)
    } catch (err) {
      setError(
        err instanceof QualityApiError || err instanceof Error
          ? err.message
          : 'Unable to complete the quality investigation.',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="panel quality-assistant-panel" aria-labelledby="quality-assistant-title">
      <div className="section-heading">
        <div>
          <h2 id="quality-assistant-title">Quality Team Agent</h2>
          <p>
            Ask a question about this sample. The agent uses the authorized,
            read-only sample investigation tool and returns a summary of recorded
            quality evidence. Answers are advisory; evidence gaps are shown explicitly.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="quality-assistant-form">
        <label htmlFor="quality-assistant-question">Your quality question</label>
        <textarea
          id="quality-assistant-question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="e.g. Why did this sample fail, and what evidence is missing?"
          rows={3}
          maxLength={2000}
          required
        />
        <div className="quality-assistant-actions">
          <span className="input-hint">
            Investigation is limited to this sample and your authorized facility scope.
          </span>
          <button type="submit" disabled={loading || !question.trim()}>
            {loading ? 'Investigating sample…' : 'Ask Quality Team Agent'}
          </button>
        </div>
      </form>

      {error && (
        <div className="alert alert-error quality-assistant-error" role="alert">
          {error}
        </div>
      )}

      {loading && (
        <div className="loading-panel quality-assistant-loading" role="status">
          <span className="spinner" />
          Reviewing authorized sample evidence and preparing the investigation…
        </div>
      )}

      {answer && (
        <div className="quality-assistant-result" aria-live="polite">
          <div className="quality-assistant-result-heading">
            <strong>Investigation summary</strong>
            <span className="assistant-status-answered">READ-ONLY ANALYSIS</span>
          </div>
          <p className="quality-assistant-answer">{answer.summary}</p>

          {answer.key_findings.length > 0 && (
            <div className="quality-assistant-findings">
              <h3>Key findings</h3>
              <ul>
                {answer.key_findings.map((finding, index) => (
                  <li key={`${index}-${finding}`}>{finding}</li>
                ))}
              </ul>
            </div>
          )}

          {answer.evidence_gaps.length > 0 && (
            <div className="quality-assistant-evidence-gaps">
              <h3>Evidence gaps</h3>
              <ul>
                {answer.evidence_gaps.map((gap, index) => (
                  <li key={`${index}-${gap}`}>{gap}</li>
                ))}
              </ul>
            </div>
          )}

          {answer.provider && answer.model && (
            <div className="ai-summary-meta">
              Provider: {answer.provider} · Model: {answer.model}
            </div>
          )}
        </div>
      )}

      <p className="quality-assistant-disclaimer">
        The agent cannot change inspection results, approve dispositions,
        or release quality holds. Human quality governance remains authoritative.
      </p>
    </section>
  )
}
