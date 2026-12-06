
import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { getSession, type AuthenticatedSession } from './api/session'
import {
  generateSampleAISummary,
  getSampleInvestigation,
  QualityApiError,
} from './api/quality'
import type { QualitySampleAISummary } from './api/quality'
import type {
  QualitySampleInvestigation,
  InspectionStatus,
} from './types/quality'
import QualityAssistant from './components/QualityAssistant'
import StandaloneQualityAssistant from './components/StandaloneQualityAssistant'
import './App.css'

function formatDate(value: string | null | undefined): string {
  if (!value) return '—'

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value

  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date)
}

function StatusBadge({ status }: { status: string }) {
  const normalized = status.toLowerCase().replaceAll('_', ' ')

  let style = 'status-neutral'
  if (['passed', 'pass', 'approved', 'released'].includes(normalized)) {
    style = 'status-success'
  } else if (['failed', 'fail', 'rejected', 'scrap'].includes(normalized)) {
    style = 'status-danger'
  } else if (
    ['pending approval', 'under review', 'in progress', 'active'].includes(
      normalized,
    )
  ) {
    style = 'status-warning'
  }

  return <span className={`status-badge ${style}`}>{normalized}</span>
}

function Section({
  title,
  description,
  children,
}: {
  title: string
  description?: string
  children: ReactNode
}) {
  return (
    <section className="panel">
      <div className="section-heading">
        <div>
          <h2>{title}</h2>
          {description && <p>{description}</p>}
        </div>
      </div>
      {children}
    </section>
  )
}

function Detail({
  label,
  value,
}: {
  label: string
  value: ReactNode
}) {
  return (
    <div className="detail">
      <span className="detail-label">{label}</span>
      <span className="detail-value">{value || '—'}</span>
    </div>
  )
}

function Snapshot({
  title,
  value,
}: {
  title: string
  value: Record<string, unknown> | null | undefined
}) {
  if (!value || Object.keys(value).length === 0) return null

  return (
    <details className="snapshot">
      <summary>{title}</summary>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </details>
  )
}

function InvestigationView({
  data,
}: {
  data: QualitySampleInvestigation
}) {
  const sampleStatus: InspectionStatus = data.sample.status

  return (
    <div className="investigation">
      <Section title="Sample overview" description="Sample identity and inspection context">
        <div className="detail-grid">
          <Detail label="Sample Number" value={data.sample.sample_number} />
          <Detail label="Sample status" value={<StatusBadge status={sampleStatus} />} />
          <Detail label="Sample sequence" value={data.sample.sample_sequence} />
          <Detail label="External sample ID" value={data.sample.sample_identifier} />
          <Detail label="Sampled at" value={formatDate(data.sample.sampled_at)} />
          <Detail label="Completed at" value={formatDate(data.sample.completed_at)} />
        </div>
      </Section>

      <Section title="Manufacturing context" description="Batch, product and facility traceability">
        <div className="detail-grid">
          <Detail label="Batch Number" value={data.batch.batch_number} />
          <Detail label="Batch status" value={<StatusBadge status={data.batch.status} />} />
          <Detail label="Product" value={`${data.product.product_name} (${data.product.product_code})`} />
          <Detail label="Product type" value={data.product.product_type_code} />
          <Detail label="Facility" value={data.facility.facility_name} />
          <Detail label="Facility code" value={data.facility.facility_code} />
          <Detail label="Formula version" value={data.batch.formula_version_code} />
          <Detail label="Packaging configuration" value={data.batch.packaging_configuration_code} />
          <Detail
            label="Produced quantity"
            value={
              data.batch.produced_quantity == null
                ? '—'
                : `${data.batch.produced_quantity} ${data.batch.unit_of_measure_code ?? ''}`
            }
          />
          <Detail label="Production started" value={formatDate(data.batch.production_started_at)} />
          <Detail label="Production completed" value={formatDate(data.batch.production_completed_at)} />
        </div>
        <Snapshot title="Formula snapshot" value={data.batch.formula_snapshot} />
        <Snapshot
          title="Packaging configuration snapshot"
          value={data.batch.packaging_configuration_snapshot}
        />
      </Section>

      <Section title="Inspection plan" description="Plan version and effective dates">
        <div className="detail-grid">
          <Detail label="Plan code" value={data.inspection_plan.plan_code} />
          <Detail label="Plan version" value={data.inspection_plan.plan_version_code} />
          <Detail label="Plan status" value={<StatusBadge status={data.inspection_plan.status} />} />
          <Detail label="Effective from" value={data.inspection_plan.effective_from} />
          <Detail label="Effective to" value={data.inspection_plan.effective_to} />
        </div>
        <Snapshot
          title="Applied inspection criteria snapshot"
          value={data.sample.inspection_plan_snapshot}
        />
        <Snapshot
          title="Customer requirement snapshot"
          value={data.sample.customer_requirement_snapshot}
        />
      </Section>

      <Section
        title="Measurement results"
        description={`${data.measurements.length} recorded measurement(s)`}
      >
        {data.measurements.length === 0 ? (
          <p className="empty-state">No measurements are recorded for this sample.</p>
        ) : (
          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Test</th>
                  <th>Scope</th>
                  <th>Actual result</th>
                  <th>Outcome</th>
                  <th>Test method</th>
                  <th>Measured at</th>
                </tr>
              </thead>
              <tbody>
                {data.measurements.map((measurement) => (
                  <tr key={measurement.measurement_sequence}>
                    <td>
                      <strong>{measurement.measurement_name}</strong>
                      <small>{measurement.measurement_code}</small>
                    </td>
                    <td>{measurement.requirement_scope_code}</td>
                    <td>
                      {measurement.numeric_value ?? measurement.text_value ?? '—'}
                      {measurement.numeric_value != null &&
                        measurement.unit_of_measure_code &&
                        ` ${measurement.unit_of_measure_code}`}
                    </td>
                    <td><StatusBadge status={measurement.result_code} /></td>
                    <td>{measurement.test_method_code ?? '—'}</td>
                    <td>{formatDate(measurement.measured_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data.measurements.map((measurement) => (
          <Snapshot
            key={measurement.measurement_sequence}
            title={`${measurement.measurement_name} — applied requirement`}
            value={measurement.requirement_snapshot}
          />
        ))}
      </Section>

      <Section title="Nonconformance" description="Recorded quality failure, if any">
        {!data.nonconformance ? (
          <p className="empty-state">No nonconformance is associated with this sample.</p>
        ) : (
          <>
            <div className="detail-grid">
              <Detail label="Nonconformance Number" value={data.nonconformance.nonconformance_number} />
              <Detail label="Status" value={<StatusBadge status={data.nonconformance.status} />} />
              <Detail label="Reason" value={data.nonconformance.reason_code} />
              <Detail label="Severity" value={data.nonconformance.severity_code} />
              <Detail label="Detected at" value={formatDate(data.nonconformance.detected_at)} />
              <Detail label="Description" value={data.nonconformance.description} />
            </div>
            <Snapshot
              title="Failure evidence snapshot"
              value={data.nonconformance.failure_evidence_snapshot}
            />
          </>
        )}
      </Section>

      <Section title="Quality hold" description="Material control and release status">
        {!data.quality_hold ? (
          <p className="empty-state">No quality hold is associated with this sample.</p>
        ) : (
          <div className="detail-grid">
            <Detail label="Hold Number" value={data.quality_hold.hold_number} />
            <Detail label="Status" value={<StatusBadge status={data.quality_hold.status} />} />
            <Detail label="Reason" value={data.quality_hold.hold_reason_code} />
            <Detail label="Description" value={data.quality_hold.hold_description} />
            <Detail label="Placed at" value={formatDate(data.quality_hold.placed_at)} />
            <Detail label="Released at" value={formatDate(data.quality_hold.released_at)} />
            <Detail label="Release reason" value={data.quality_hold.release_reason} />
          </div>
        )}
      </Section>

      <Section title="Disposition history" description="Quality disposition proposals and decisions">
        {data.dispositions.length === 0 ? (
          <p className="empty-state">No disposition has been proposed.</p>
        ) : (
          <div className="history-list">
            {data.dispositions.map((item, index) => (
              <article className="history-item" key={`${item.disposition_code}-${item.proposed_at}-${index}`}>
                <div className="history-title">
                  <strong>{item.disposition_code.replaceAll('_', ' ')}</strong>
                  <StatusBadge status={item.status} />
                </div>
                <p>{item.rationale}</p>
                <small>Proposed: {formatDate(item.proposed_at)}</small>
                <small>Decided: {formatDate(item.decided_at)}</small>
                <Snapshot title="Disposition evidence" value={item.evidence_snapshot} />
              </article>
            ))}
          </div>
        )}
      </Section>

      <Section title="Approval history" description="Approval requests and reviewer assignments">
        <h3>Approval requests</h3>
        {data.approval_requests.length === 0 ? (
          <p className="empty-state">No approval requests are recorded.</p>
        ) : (
          <div className="history-list">
            {data.approval_requests.map((request, index) => (
              <article className="history-item" key={`${request.request_code}-${index}`}>
                <div className="history-title">
                  <strong>{request.request_code}</strong>
                  <StatusBadge status={request.status} />
                </div>
                <p>{request.request_reason}</p>
                <small>Submitted: {formatDate(request.submitted_at)}</small>
                <small>Completed: {formatDate(request.completed_at)}</small>
              </article>
            ))}
          </div>
        )}

        <h3>Reviewer assignments</h3>
        {data.approval_assignments.length === 0 ? (
          <p className="empty-state">No reviewer assignments are recorded.</p>
        ) : (
          <div className="history-list">
            {data.approval_assignments.map((assignment, index) => (
              <article className="history-item" key={`${assignment.assignment_order}-${index}`}>
                <div className="history-title">
                  <strong>Assignment {assignment.assignment_order}</strong>
                  <StatusBadge status={assignment.status} />
                </div>
                <small>Assigned: {formatDate(assignment.assigned_at)}</small>
                <small>Completed: {formatDate(assignment.completed_at)}</small>
              </article>
            ))}
          </div>
        )}
      </Section>

      <Section title="Evidence gaps" description="Evidence not currently available in the investigation">
        {data.evidence_gaps.length === 0 ? (
          <p className="empty-state">No evidence gaps were reported by the service.</p>
        ) : (
          <ul className="evidence-gaps">
            {data.evidence_gaps.map((gap, index) => (
              <li key={`${gap}-${index}`}>{gap}</li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  )
}

function App() {
  const [activeWorkspace, setActiveWorkspace] = useState<'investigation' | 'assistant'>('investigation')
  const [sampleNumber, setSampleNumber] = useState('')
  const [investigation, setInvestigation] =
    useState<QualitySampleInvestigation | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [session, setSession] = useState<AuthenticatedSession | null>(null)
  const [sessionLoading, setSessionLoading] = useState(true)
  const [sessionError, setSessionError] = useState('')
  const [aiSummary, setAiSummary] =
  useState<QualitySampleAISummary | null>(null)
  const [aiLoading, setAiLoading] = useState(false)
  const [aiError, setAiError] = useState('')

  useEffect(() => {
    let active = true

    async function loadSession() {
      try {
        const result = await getSession()
        if (active) {
          setSession(result)
          setSessionError('')
        }
      } catch (err) {
        if (active) {
          setSessionError(
            err instanceof Error
              ? err.message
              : 'Unable to verify your sign-in session.',
          )
        }
      } finally {
        if (active) {
          setSessionLoading(false)
        }
      }
    }

    void loadSession()

    return () => {
      active = false
    }
  }, [])

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setInvestigation(null)
    setAiSummary(null)
    setAiError('')

    try {
      const result = await getSampleInvestigation(sampleNumber)
      setInvestigation(result)
    } catch (err) {
      setError(
        err instanceof QualityApiError || err instanceof Error
          ? err.message
          : 'An unexpected error occurred.',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="/">
          <span className="brand-mark">EF</span>
          <span>EnterpriseFlow <strong>AI</strong></span>
        </a>
	<nav className="workspace-nav" aria-label="Quality workspaces">
          <button type="button" className={activeWorkspace === 'investigation' ? 'active' : ''} onClick={() => setActiveWorkspace('investigation')}>Sample Investigation</button>
          <button type="button" className={activeWorkspace === 'assistant' ? 'active' : ''} onClick={() => setActiveWorkspace('assistant')}>MQT Quality Assistant</button>
        </nav>
        <div className="topbar-right">
          <span className="environment-label">Manufacturing intelligence</span>
          {sessionLoading ? (
            <span className="session-label">Checking session…</span>
          ) : session ? (
            <div className="user-session" aria-label="Authenticated user">
              <span className="user-session-name">{session.user.display_name}</span>
              <span className="user-session-detail">{session.user.email}</span>
              <span className="user-session-detail">{session.organization.name}</span>
            </div>
          ) : (
            <a className="sign-in-link" href="/api/v1/auth/login">
              Sign in with Microsoft
            </a>
          )}
        </div>
      </header>
      {sessionError && (
        <div className="session-error" role="alert">
          {sessionError}
        </div>
      )}

      <main className="main-content">
        <div className="page-heading">
          <div>
            <span className="eyebrow">MQT · QUALITY OPERATIONS</span>
            <h1>{activeWorkspace === 'investigation' ? 'Sample Investigation' : 'MQT Quality Assistant'}</h1>
            <p>
              {activeWorkspace === 'investigation'
                ? 'Investigate sample results, manufacturing context, quality events and supporting evidence.'
                : 'Ask general MQT questions or investigate authorized samples, batches, laboratory results and linked COAs.'}
            </p>
          </div>
          <span className="read-only-label">READ ONLY</span>
        </div>

        {activeWorkspace === "investigation" && <section className="search-panel">
          <form onSubmit={handleSearch}>
            <label htmlFor="sample-number">Sample Number</label>
            <div className="search-controls">
              <input
                id="sample-number"
                name="sampleNumber"
                value={sampleNumber}
                onChange={(event) => setSampleNumber(event.target.value)}
                placeholder="e.g. SMP-BAT-2026-000125-001"
                autoComplete="off"
                required
              />
              <button type="submit" disabled={loading || !sampleNumber.trim()}>
                {loading ? 'Searching…' : 'Investigate sample'}
              </button>
            </div>
            <span className="input-hint">
              Enter the Sample Number generated by EnterpriseFlow AI.
            </span>
          </form>
        </section>}

        {activeWorkspace === "investigation" && error && (
          <div className="alert alert-error" role="alert">
            <strong>Investigation unavailable</strong>
            <p>{error}</p>
            {error.toLowerCase().includes('sign in') && (
              <a href="/api/v1/auth/login">Sign in with Microsoft</a>
            )}
          </div>
        )}

        {activeWorkspace === "investigation" && loading && (
          <div className="loading-panel" role="status">
            <span className="spinner" />
            Retrieving sample evidence…
          </div>
        )}

        {activeWorkspace === "investigation" && !investigation && !loading && !error && (
          <div className="welcome-panel">
            <div className="welcome-icon">⌕</div>
            <h2>Start a sample investigation</h2>
            <p>
              Search using a Sample Number to view its inspection results,
              batch traceability, nonconformance, hold and approval evidence.
            </p>
          </div>
        )}

	        {activeWorkspace === "investigation" && investigation && (
          <section className="panel ai-summary-panel">
            <div className="section-heading">
              <div>
                <h2>AI Quality Investigation Summary</h2>
                <p>
                  Evidence-grounded analysis for human quality review.
                  AI cannot approve dispositions or release quality holds.
                </p>
              </div>
            </div>

            <button
              type="button"
              className="ai-summary-button"
              onClick={handleGenerateAISummary}
              disabled={aiLoading}
            >
              {aiLoading ? 'Generating summary…' : 'Generate AI quality summary'}
            </button>

            {aiError && (
              <div className="alert alert-error" role="alert">
                {aiError}
              </div>
            )}

            {aiLoading && (
              <div className="loading-panel" role="status">
                <span className="spinner" />
                Gemini is analyzing authorized investigation evidence…
              </div>
            )}

            {aiSummary && (
              <div className="ai-summary-result">
                <div className="ai-summary-meta">
                  Provider: {aiSummary.provider} · Model: {aiSummary.model}
                </div>
                <pre>{aiSummary.summary}</pre>
              </div>
            )}
          </section>
        )}
        {activeWorkspace === "investigation" && investigation && (
          <QualityAssistant sampleNumber={investigation.sample.sample_number} />
        )}
        {activeWorkspace === "assistant" && <StandaloneQualityAssistant />}
        {activeWorkspace === "investigation" && investigation && <InvestigationView data={investigation} />}
      </main>

      <footer className="footer">
        <span>EnterpriseFlow AI · Quality Operations</span>
        <span>Evidence is retrieved from the authorized backend API.</span>
      </footer>
    </div>
  )

  async function handleGenerateAISummary() {
    setAiLoading(true)
    setAiError('')
    setAiSummary(null)

    try {
      const result = await generateSampleAISummary(sampleNumber)
      setAiSummary(result)
    } catch (err) {
      setAiError(
        err instanceof Error
          ? err.message
          : 'Unable to generate the AI quality summary.',
      )
    } finally {
      setAiLoading(false)
    }
   }
}

export default App
