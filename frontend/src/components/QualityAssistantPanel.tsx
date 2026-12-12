import { useState, type FormEvent } from 'react'
import { askQualityAssistant, type QualityAssistantResponse } from '../api/qualityAssistant'
import { MarkdownAnswer } from './MarkdownAnswer'

export function QualityAssistantPanel({ sampleNumber }: { sampleNumber: string }) {
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState<QualityAssistantResponse | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setResult(null)
    try {
      setResult(await askQualityAssistant(sampleNumber, question))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Assistant request failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="panel quality-assistant-panel" aria-labelledby="quality-assistant-title">
      <div className="section-heading">
        <div>
          <h2 id="quality-assistant-title">Quality Team Assistant</h2>
          <p>Ask a question about this sample using authorized investigation data and approved MQT quality documents.</p>
        </div>
      </div>
      <form onSubmit={submit}>
        <label className="assistant-question-label" htmlFor="assistant-question">Question</label>
        <textarea
          id="assistant-question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          maxLength={1200}
          rows={3}
          placeholder="What failed, and which approved specification applies?"
          required
        />
        <div className="assistant-actions">
          <span>{question.length}/1,200 characters</span>
          <button type="submit" disabled={loading || question.trim().length < 3}>
            {loading ? 'Investigating…' : 'Ask assistant'}
          </button>
        </div>
      </form>
      {error && <div className="alert alert-error" role="alert">{error}</div>}
      {loading && <div className="loading-panel" role="status">Reviewing authorized evidence…</div>}
      {result && (
        <div className="assistant-result" aria-live="polite">
          <div className="ai-summary-meta">Provider: {result.provider} · Model: {result.model} · Trace: {result.trace_id}</div>
          <MarkdownAnswer content={result.answer} />
          <h3>Sources</h3>
          {result.citations.length === 0 ? <p className="empty-state">No source citations were returned.</p> : (
            <ol className="assistant-citations">
              {result.citations.map((source) => (
                <li key={source.source_id}>
                  <strong>[{source.source_id}] {source.title}</strong>
                  {source.document_version !== null && <span> · Version {source.document_version}</span>}
                  {source.page_start !== null && <span> · Page {source.page_start}{source.page_end && source.page_end !== source.page_start ? `–${source.page_end}` : ''}</span>}
                  {source.section_path && <span> · {source.section_path}</span>}
                  {source.chunk_ordinal !== null && <span> · Chunk {source.chunk_ordinal}</span>}
                </li>
              ))}
            </ol>
          )}
          {result.evidence_gaps.length > 0 && (
            <>
              <h3>Evidence gaps</h3>
              <ul className="evidence-gaps">{result.evidence_gaps.map((gap, index) => <li key={index}>{gap}</li>)}</ul>
            </>
          )}
          <p className="assistant-disclaimer">Decision support only. An authorized human reviewer remains responsible for disposition and hold-release decisions.</p>
        </div>
      )}
    </section>
  )
}
