import { useState, type FormEvent } from 'react'
import {
  askQualityAssistant,
  type QualityAssistantAnswer,
  QualityApiError,
} from '../api/quality'

interface QualityAssistantProps {
  sampleNumber: string
}

export default function QualityAssistant({
  sampleNumber,
}: QualityAssistantProps) {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<QualityAssistantAnswer | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setAnswer(null)

    try {
      const result = await askQualityAssistant(sampleNumber, question)
      setAnswer(result)
    } catch (err) {
      setError(
        err instanceof QualityApiError || err instanceof Error
          ? err.message
          : 'Unable to answer the quality question.',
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
            Ask questions about this sample and its associated batch using authorized
            inspection evidence and approved MQT quality documents. For broader
            batch-level or general MQT questions, use the Quality Team Agent workspace.
            Answers are advisory and read-only.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="quality-assistant-form">
        <label htmlFor="quality-assistant-question">Your quality question</label>
        <textarea
          id="quality-assistant-question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="e.g. Which approved procedure explains how to investigate this failed test?"
          rows={3}
          maxLength={2000}
          required
        />
        <div className="quality-assistant-actions">
          <span className="input-hint">
            Answers require approved, facility-authorized document evidence.
          </span>
          <button type="submit" disabled={loading || !question.trim()}>
            {loading ? 'Searching approved evidence…' : 'Ask Quality Team Agent'}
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
          Retrieving approved documents and preparing a grounded answer…
        </div>
      )}

      {answer && (
        <div className="quality-assistant-result" aria-live="polite">
          <div className="quality-assistant-result-heading">
            <strong>Answer</strong>
            <span className={answer.status === 'ANSWERED' ? 'assistant-status-answered' : 'assistant-status-abstained'}>
              {answer.status === 'ANSWERED' ? 'SOURCE-GROUNDED' : 'INSUFFICIENT EVIDENCE'}
            </span>
          </div>
          <p className="quality-assistant-answer">{answer.answer}</p>

          {answer.citations.length > 0 && (
            <div className="quality-assistant-citations">
              <h3>Sources</h3>
              <ol>
                {answer.citations.map((citation) => (
                  <li key={citation.source_id}>
                    <strong>[{citation.source_id}] {citation.document_title}</strong>
                    <span>Version {citation.document_version}</span>
                    {citation.page_start != null && (
                      <span>
                        {citation.page_end != null && citation.page_end !== citation.page_start
                          ? `Pages ${citation.page_start}–${citation.page_end}`
                          : `Page ${citation.page_start}`}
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
