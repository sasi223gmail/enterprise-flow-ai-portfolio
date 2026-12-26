import { useEffect, useState, type FormEvent } from 'react'
import { MarkdownAnswer } from './MarkdownAnswer'
import {
  askQualityTeamAgent,
  QualityApiError,
  type QualityTeamAgentAnswer,
} from '../api/quality'

interface Customer {
  customer_code: string
  display_name: string
  is_synthetic: boolean
}

export default function StandaloneQualityAssistant() {
  const [customers, setCustomers] = useState<Customer[]>([])
  const [customerCode, setCustomerCode] = useState('')
  const [productCode, setProductCode] = useState('')
  const [effectiveOn, setEffectiveOn] = useState('')
  const [sampleNumber, setSampleNumber] = useState('')
  const [batchNumber, setBatchNumber] = useState('')
  const [question, setQuestion] = useState('')
  const [history, setHistory] = useState<Array<{ question: string; answer: QualityTeamAgentAnswer }>>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [helpOpen, setHelpOpen] = useState(false)
  const [customerLoadError, setCustomerLoadError] = useState('')

  useEffect(() => {
    let active = true
    void fetch('/api/v1/quality/customers', {
      credentials: 'include',
      headers: { Accept: 'application/json' },
    })
      .then(async response => {
        if (!response.ok) throw new Error(`Unable to load customers (HTTP ${response.status}).`)
        return response.json() as Promise<Customer[]>
      })
      .then(rows => { if (active) setCustomers(rows) })
      .catch(err => {
        if (active) setCustomerLoadError(err instanceof Error ? err.message : 'Customer context is unavailable.')
      })
    return () => { active = false }
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (customerCode && !productCode.trim()) {
      setError('Enter a product code when customer context is selected.')
      return
    }
    setLoading(true)
    setError('')
    try {
      const answer = await askQualityTeamAgent(question, {
        ...(sampleNumber.trim() ? { sample_number: sampleNumber.trim() } : {}),
        ...(batchNumber.trim() ? { batch_number: batchNumber.trim() } : {}),
        ...(customerCode ? {
          customer_code: customerCode,
          ...(productCode.trim() ? { product_code: productCode.trim() } : {}),
          ...(effectiveOn ? { effective_on: effectiveOn } : {}),
        } : {}),
      })
      setHistory(items => [...items, { question: question.trim(), answer }])
      setQuestion('')
    } catch (err) {
      setError(
        err instanceof QualityApiError || err instanceof Error
          ? err.message
          : 'Unable to ask the Quality Team Agent.',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="standalone-assistant">
      <section className="panel assistant-context-panel">
        <div className="section-heading">
          <div>
            <div className="agent-title-row">
              <h2>Quality Team Agent</h2>
              <button
                type="button"
                className="agent-help-trigger"
                aria-expanded={helpOpen}
                aria-controls="quality-agent-help"
                onClick={() => setHelpOpen(open => !open)}
              >
                <span aria-hidden="true">?</span> Help
              </button>
            </div>
            <p>
              Ask general Manufacturing Quality questions or investigate an
              authorized sample, batch, or approved customer specification.
              The agent uses governed MQT evidence and approved quality documents.
            </p>
            <p className="input-hint">
              Organization-level approved documents are available to Quality users
              with the required permissions. Facility-level documents are limited
              to users authorized for that facility; sample and batch questions
              are scoped to the record's facility.
            </p>
          </div>
          <span className="read-only-label">READ ONLY</span>
        </div>
        {helpOpen && (
          <aside id="quality-agent-help" className="agent-help-panel" aria-label="Quality Team Agent help">
            <div className="agent-help-heading">
              <strong>How to use the Quality Team Agent</strong>
              <button type="button" onClick={() => setHelpOpen(false)} aria-label="Close help">×</button>
            </div>
            <p>Ask a question in plain language. Add a sample number, batch number, or customer and product context when relevant. Leave context blank for general Manufacturing Quality questions.</p>
            <div className="agent-help-topics">
              <div><strong>Sample inspection</strong><span>Results, failed or missing tests, acceptance criteria, and inspection history.</span></div>
              <div><strong>Batch quality</strong><span>Batch status, associated samples, and quality issues across a batch.</span></div>
              <div><strong>Quality events</strong><span>Nonconformances, holds, disposition history, and evidence gaps.</span></div>
              <div><strong>Requirements &amp; documents</strong><span>Customer requirements, approved specifications, COAs, and quality procedures.</span></div>
              <div><strong>Trends &amp; general MQT</strong><span>Ask about quality patterns or Manufacturing Quality workflows where supporting evidence is available.</span></div>
            </div>
            <p className="agent-help-footnote">Answers are based on evidence the signed-in user is authorized to access. The agent is read-only: it cannot approve dispositions or release quality holds. If evidence is missing, it should identify the gap rather than guess.</p>
          </aside>
        )}
        <form onSubmit={submit}>
          <div className="assistant-context-grid">
            <label>Sample Number (optional)
              <input
                value={sampleNumber}
                onChange={event => setSampleNumber(event.target.value)}
                placeholder="SMP-BAT-2026-000125-001"
                disabled={Boolean(batchNumber.trim())}
              />
            </label>
            <label>Batch Number (optional)
              <input
                value={batchNumber}
                onChange={event => setBatchNumber(event.target.value)}
                placeholder="BAT-2026-000125"
                disabled={Boolean(sampleNumber.trim())}
              />
            </label>
            <label>Customer context (optional) #
              <select
                value={customerCode}
                onChange={event => setCustomerCode(event.target.value)}
                disabled={Boolean(customerLoadError)}
              >
                <option value="">{customerLoadError ? 'Customer context unavailable' : 'General MQT question'}</option>
                {customers.map(customer => (
                  <option key={customer.customer_code} value={customer.customer_code}>
                    {customer.display_name} · {customer.customer_code}
                  </option>
                ))}
              </select>
            </label>
            <label>Product code {customerCode ? '(required with customer)' : '(optional)'}
              <input
                value={productCode}
                onChange={event => setProductCode(event.target.value)}
                placeholder="e.g. NS-CHIPS"
                aria-required={customerCode ? 'true' : 'false'}
              />
            </label>
            <label>Effective date (optional)
              <input
                type="date"
                value={effectiveOn}
                onChange={event => setEffectiveOn(event.target.value)}
              />
            </label>
          </div>
          <label htmlFor="standalone-quality-question">Your question $</label>
          <textarea
            id="standalone-quality-question"
            value={question}
            onChange={event => setQuestion(event.target.value)}
            maxLength={2000}
            rows={4}
            placeholder="Ask about inspection results, batch status, nonconformances, quality holds, dispositions, procedures, or approved requirements."
            required
          />
          <div className="assistant-form-actions">
            <div style={{ display: 'flex', flexDirection: 'column', width: '100%' }}>
              <span className="input-hint">
                $ Only the question is required for general MQT questions. When customer context is selected, provide a product code as well. Sample, batch, and effective-date context remain optional. Answers are evidence-grounded, advisory, and read-only.
              </span>
              {customerLoadError && (
                <span className="input-hint" role="status">
                  # Customer-specific context is unavailable for this account. You can still ask general MQT questions or investigate an authorized sample or batch.
                </span>
              )}
            </div>
            <button
              type="submit"
              disabled={
                loading ||
                !question.trim()
              }
            >
              {loading ? 'Reviewing authorized evidence…' : 'Ask Quality Team Agent'}
            </button>
          </div>
        </form>
      </section>
      {error && (
        <div className="alert alert-error" role="alert">
          <strong>Quality Team Agent unavailable</strong>
          <p>{error}</p>
        </div>
      )}
      {loading && (
        <div className="loading-panel" role="status">
          <span className="spinner" />
          Retrieving authorized operational and approved document evidence…
        </div>
      )}
      {history.length === 0 && !loading && (
        <div className="welcome-panel">
          <div className="welcome-icon">✦</div>
          <h2>Quality Team Agent</h2>
          <p>
            Ask about sample results, batches, laboratory results, nonconformances,
            quality holds, dispositions, COAs, approved procedures, or general
            MQT processes. Operational facts come from authorized database
            records; document claims require approved quality-document evidence.
          </p>
        </div>
      )}
      <div className="assistant-conversation" aria-live="polite">
        {[...history].reverse().map((entry, index) => (
          <article className="panel assistant-answer-card" key={history.length - index}>
            <div className="assistant-question">
              <strong>You asked</strong>
              <p>{entry.question}</p>
              {(entry.answer.sample_number || entry.answer.batch_number) && (
                <small>
                  Context: {entry.answer.sample_number
                    ? `Sample ${entry.answer.sample_number}`
                    : `Batch ${entry.answer.batch_number}`}
                </small>
              )}
            </div>
            <div className="assistant-answer">
              <div className="assistant-answer-meta">
                <span className={entry.answer.status === 'ANSWERED' ? 'status-badge status-success' : 'status-badge status-warning'}>
                  {entry.answer.status === 'ANSWERED' ? 'SOURCE-GROUNDED' : 'INSUFFICIENT EVIDENCE'}
                </span>
                {entry.answer.customer_code && (
                  <span>
                    {entry.answer.customer_code} · {entry.answer.product_code} · {entry.answer.specification_resolution}
                  </span>
                )}
              </div>
              <MarkdownAnswer content={entry.answer.answer} />
              {entry.answer.citations.length > 0 && (
                <div className="quality-assistant-citations">
                  <h3>Sources</h3>
                  <ol>
                    {entry.answer.citations.map(citation => (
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
              {entry.answer.provider && (
                <small>Provider: {entry.answer.provider} · Model: {entry.answer.model}</small>
              )}
            </div>
          </article>
        ))}
      </div>
      <p className="assistant-safety-note">
        AI explains available evidence only. It cannot change inspection results,
        approve dispositions, or release quality holds. Human quality governance
        remains authoritative.
      </p>
    </div>
  )
}
