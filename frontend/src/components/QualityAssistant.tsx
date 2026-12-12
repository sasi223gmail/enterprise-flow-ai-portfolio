import { useState, type FormEvent } from 'react'
import {
  askQualityTeamAgent,
  type QualityTeamAgentAnswer,
  QualityApiError,
} from '../api/quality'

interface QualityAssistantProps {
  sampleNumber: string
}

export default function QualityAssistant({
  sampleNumber,
}: QualityAssistantProps) {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<QualityTeamAgentAnswer | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setAnswer(null)

    try {
      const result = await askQualityTeamAgent(question, {
        sample_number: sampleNumber,
      })
      setAnswer(result)
    } catch (err) {
      setError(
        err instanceof QualityApiError || err instanceof Error
          ? err.message
          : 'Unable to complete the quality question.',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="panel quality-assistant-panel" aria-labelledby="quality-assistant-title">
      <div className="section-heading">
        <div>
          <h2 id="quality-assistant-title">Ask Quality Team Agent</h2>
          <p>
            Ask any question about this sample, its batch, recorded quality events,
            or applicable approved procedures. The agent combines authorized
            operational evidence with governed quality-document sources.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="quality-assistant-form">
        <label htmlFor="quality-assistant-question">Your quality question</label>
        <textarea
          id="quality-assistant-question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="e.g. Summarize the sample results, applicable requirements, and any evidence gaps."
          rows={3}
          maxLength={2000}
          required
        />
        <div className="quality-assistant-actions">
          <span className="input-hint">
            Sample context: {sampleNumber}. Answers are evidence-grounded and read-only.
          </span>
          <button type="submit" disabled={loading || !question.trim()}>
            {loading ? 'Reviewing authorized evidence…' : 'Ask Quality Team Agent'}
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
          Retrieving authorized operational and approved document evidence…
        </div>
      )}

      {answer && (
        <div className="quality-assistant-result" aria-live="polite">
          <div className="quality-assistant-result-heading">
            <strong>Quality Team Agent response</strong>
            <span className={answer.status === 'ANSWERED' ? 'assistant-status-answered' : 'status-badge status-warning'}>
              {answer.status === 'ANSWERED' ? 'SOURCE-GROUNDED' : 'INSUFFICIENT EVIDENCE'}
            </span>
          </div>
          <p className="quality-assistant-answer">{answer.answer}</p>

          {answer.citations.length > 0 && (
            <div className="quality-assistant-citations">
              <h3>Approved document sources</h3>
              <ol>
                {answer.citations.map(citation => (
                  <li key={citation.source_id}>
                    <strong>{citation.document_title}</strong>
                    <span>Version {citation.document_version}</span>
                    {citation.page_start != null && (
                      <span>
                        Page {citation.page_start}
                        {citation.page_end && citation.page_end !== citation.page_start
                          ? `–${citation.page_end}`
                          : ''}
                      </span>
                    )}
                    {citation.section_path && <span>{citation.section_path}</span>}
                  </li>
                ))}
              </ol>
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
