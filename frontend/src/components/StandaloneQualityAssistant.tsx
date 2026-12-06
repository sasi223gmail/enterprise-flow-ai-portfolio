import { useEffect, useState, type FormEvent } from 'react'

interface Customer { customer_code: string; display_name: string; is_synthetic: boolean }
interface Citation { source_id: string; document_title: string; document_version: number; page_start: number | null; page_end: number | null; section_path: string | null }
interface Answer { answer: string; status: 'ANSWERED' | 'INSUFFICIENT_EVIDENCE'; citations: Citation[]; provider: string | null; model: string | null; customer_code: string | null; product_code: string | null; specification_resolution: string | null; sample_number: string | null; batch_number: string | null }

function csrfToken(): string {
  const cookie = document.cookie.split('; ').find(item => item.startsWith('ef_csrf='))
  return cookie ? decodeURIComponent(cookie.slice('ef_csrf='.length)) : ''
}

export default function StandaloneQualityAssistant() {
  const [customers, setCustomers] = useState<Customer[]>([])
  const [customerCode, setCustomerCode] = useState('')
  const [productCode, setProductCode] = useState('')
  const [effectiveOn, setEffectiveOn] = useState(new Date().toISOString().slice(0, 10))
  const [sampleNumber, setSampleNumber] = useState('')
  const [batchNumber, setBatchNumber] = useState('')
  const [question, setQuestion] = useState('')
  const [history, setHistory] = useState<Array<{ question: string; answer: Answer }>>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    void fetch('/api/v1/quality/customers', { credentials: 'include', headers: { Accept: 'application/json' } })
      .then(async response => {
        if (!response.ok) throw new Error(`Unable to load customers (HTTP ${response.status}).`)
        return response.json() as Promise<Customer[]>
      })
      .then(rows => { if (active) setCustomers(rows) })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : 'Unable to load customers.') })
    return () => { active = false }
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (sampleNumber.trim() && batchNumber.trim()) {
      setError('Enter a Sample Number or a Batch Number, not both.')
      return
    }
    setLoading(true)
    setError('')
    try {
      const response = await fetch('/api/v1/quality/assistant', {
        method: 'POST', credentials: 'include',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken() },
        body: JSON.stringify({
          question: question.trim(),
          ...(sampleNumber.trim() ? { sample_number: sampleNumber.trim() } : {}),
          ...(batchNumber.trim() ? { batch_number: batchNumber.trim() } : {}),
          ...(customerCode ? { customer_code: customerCode, product_code: productCode.trim(), effective_on: effectiveOn } : {}),
        }),
      })
      if (!response.ok) {
        const messages: Record<number, string> = {
          401: 'Your session has expired. Please sign in with Microsoft.',
          403: 'You do not have permission to retrieve approved quality documents.',
          409: 'The specification is ambiguous. Ask a document governor to review it.',
          422: 'Enter a valid question and complete customer/product context.',
          502: 'The AI provider could not generate a grounded answer.',
          503: 'The Quality Team Agent is unavailable or not configured.',
          504: 'The Quality Team Agent request timed out.',
        }
        throw new Error(messages[response.status] ?? `Quality Team Agent request failed (HTTP ${response.status}).`)
      }
      const result = await response.json() as Answer
      setHistory(items => [...items, { question: question.trim(), answer: result }])
      setQuestion('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to ask the Quality Team Agent.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="standalone-assistant">
      <section className="panel assistant-context-panel">
        <div className="section-heading"><div><h2>Quality Team Agent</h2><p>Ask questions about batches, samples, and Manufacturing Quality processes using authorized quality evidence and approved MQT quality documents.</p></div><span className="read-only-label">READ ONLY</span></div>
        <form onSubmit={submit}>
          <div className="assistant-context-grid">
            <label>Sample Number (optional)
              <input value={sampleNumber} onChange={event => setSampleNumber(event.target.value)} placeholder="SMP-BAT-2026-000125-001" disabled={Boolean(batchNumber.trim())} />
            </label>
            <label>Batch Number (optional)
              <input value={batchNumber} onChange={event => setBatchNumber(event.target.value)} placeholder="BAT-2026-000125" disabled={Boolean(sampleNumber.trim())} />
            </label>
            <label>Customer context (optional)
              <select value={customerCode} onChange={event => setCustomerCode(event.target.value)}>
                <option value="">General MQT question</option>
                {customers.map(customer => <option key={customer.customer_code} value={customer.customer_code}>{customer.display_name} · {customer.customer_code}</option>)}
              </select>
            </label>
            <label>Product code
              <input value={productCode} onChange={event => setProductCode(event.target.value)} placeholder="e.g. NS-CHIPS" disabled={!customerCode} />
            </label>
            <label>Effective date
              <input type="date" value={effectiveOn} onChange={event => setEffectiveOn(event.target.value)} disabled={!customerCode} />
            </label>
          </div>
          <label htmlFor="standalone-quality-question">Your quality question</label>
          <textarea id="standalone-quality-question" value={question} onChange={event => setQuestion(event.target.value)} maxLength={2000} rows={4} placeholder="e.g. What is the current status of batch BAT-2026-000125?" required />
          <div className="assistant-form-actions"><span className="input-hint">Ask about batch status, sample results, inspection measurements, nonconformances, quality holds, dispositions, or approved quality procedures. Answers are advisory and read-only.</span><button type="submit" disabled={loading || !question.trim() || (Boolean(customerCode) && !productCode.trim()) || (Boolean(sampleNumber.trim()) && Boolean(batchNumber.trim()))}>{loading ? 'Searching approved evidence…' : 'Ask Quality Team Agent'}</button></div>
        </form>
      </section>
      {error && <div className="alert alert-error" role="alert"><strong>Quality Team Agent unavailable</strong><p>{error}</p></div>}
      {loading && <div className="loading-panel" role="status"><span className="spinner" />Retrieving approved quality evidence…</div>}
      {history.length === 0 && !loading && <div className="welcome-panel"><div className="welcome-icon">✦</div><h2>Quality Team Agent</h2><p>Ask about a sample, batch, laboratory result, COA, or general MQT quality topic. Operational facts are read from authorized database records; COAs require approved document evidence.</p></div>}
      <div className="assistant-conversation" aria-live="polite">
        {history.map((entry, index) => <article className="panel assistant-answer-card" key={index}>
          <div className="assistant-question"><strong>You asked</strong><p>{entry.question}</p>{(entry.answer.sample_number || entry.answer.batch_number) && <small>Context: {entry.answer.sample_number ? `Sample ${entry.answer.sample_number}` : `Batch ${entry.answer.batch_number}`}</small>}</div>
          <div className="assistant-answer">
            <div className="assistant-answer-meta"><span className={entry.answer.status === 'ANSWERED' ? 'status-badge status-success' : 'status-badge status-warning'}>{entry.answer.status === 'ANSWERED' ? 'SOURCE-GROUNDED' : 'INSUFFICIENT EVIDENCE'}</span>{entry.answer.customer_code && <span>{entry.answer.customer_code} · {entry.answer.product_code} · {entry.answer.specification_resolution}</span>}</div>
            <p>{entry.answer.answer}</p>
            {entry.answer.citations.length > 0 && <div className="quality-assistant-citations"><h3>Sources</h3><ol>{entry.answer.citations.map(citation => <li key={citation.source_id}><strong>{citation.document_title}</strong><span>Version {citation.document_version}</span>{citation.page_start != null && <span>Page {citation.page_start}{citation.page_end && citation.page_end !== citation.page_start ? `–${citation.page_end}` : ''}</span>}{citation.section_path && <span>{citation.section_path}</span>}</li>)}</ol></div>}
            {entry.answer.provider && <small>Provider: {entry.answer.provider} · Model: {entry.answer.model}</small>}
          </div>
        </article>)}
      </div>
      <p className="assistant-safety-note">AI explains evidence only. It cannot change inspection results, approve dispositions, or release quality holds.</p>
    </div>
  )
}
