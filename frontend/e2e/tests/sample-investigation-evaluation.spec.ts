import { test, expect, type Page } from '@playwright/test'

const sampleNumber = 'SMP-BAT-2026-000125-001'
const investigation = {
  sample: {
    sample_number: sampleNumber, sample_identifier: 'LAB-125-001', sample_sequence: 1,
    status: 'FAILED', sampled_at: '2026-12-01T10:00:00Z', completed_at: '2026-12-01T12:00:00Z',
    inspection_plan_snapshot: {}, customer_requirement_snapshot: null,
  },
  batch: {
    batch_number: 'BAT-2026-000125', status: 'ON_HOLD',
    production_started_at: '2026-12-01T08:00:00Z', production_completed_at: '2026-12-01T09:00:00Z',
    formula_version_code: 'FORMULA-1', formula_snapshot: {},
    packaging_configuration_code: 'PACK-1', packaging_configuration_snapshot: {},
    produced_quantity: 1000, unit_of_measure_code: 'KG',
  },
  product: { product_code: 'NS-CHIPS', product_name: 'Semi-Sweet Chocolate Chips', product_type_code: 'CHOCOLATE' },
  facility: { facility_code: 'MIAMI', facility_name: 'Miami Manufacturing' },
  inspection_plan: { plan_code: 'IP-CHIPS', plan_version_code: 'V1', status: 'ACTIVE', effective_from: '2026-01-01', effective_to: null },
  measurements: [{
    measurement_sequence: 1, measurement_code: 'MOISTURE', measurement_name: 'Moisture',
    requirement_scope_code: 'INTERNAL', test_method_code: 'METHOD-1', numeric_value: 3.1,
    text_value: null, unit_of_measure_code: '%', result_code: 'FAIL',
    measured_at: '2026-12-01T11:00:00Z', requirement_snapshot: {},
  }],
  nonconformance: {
    nonconformance_number: 'NC-125', status: 'OPEN', reason_code: 'OUT_OF_SPEC',
    severity_code: 'MAJOR', description: 'Moisture exceeded the approved limit.',
    detected_at: '2026-12-01T12:00:00Z', failure_evidence_snapshot: {},
  },
  quality_hold: {
    hold_number: 'HOLD-125', status: 'ACTIVE', hold_reason_code: 'QUALITY_FAILURE',
    hold_description: 'Material held pending quality review.',
    placed_at: '2026-12-01T12:10:00Z', released_at: null, release_reason: null,
  },
  dispositions: [], approval_requests: [], approval_assignments: [],
  evidence_gaps: ['Certificate of analysis is unavailable.'],
}

async function openInvestigation(page: Page) {
  await page.route('**/api/v1/auth/session', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({
      authenticated: true,
      user: { display_name: 'Evaluation User', email: 'evaluation@example.invalid' },
      organization: { code: 'NORTHSTAR', name: 'Northstar Chocolate Manufacturing Group' },
    }),
  }))
  await page.goto('/')
  await expect(page.locator('.user-session')).toBeVisible()
}

async function searchSample(page: Page) {
  await page.getByLabel('Sample Number').fill(sampleNumber)
  await page.getByRole('button', { name: 'Investigate sample' }).click()
}

test.describe('Sample Investigation — 10 automated evaluation cases', () => {
  test('SI-01 opens the Sample Investigation workspace by default', async ({ page }) => {
    await openInvestigation(page)
    await expect(page.getByRole('heading', { name: 'Sample Investigation', exact: true })).toBeVisible()
  })

  test('SI-02 displays the sample-number search field', async ({ page }) => {
    await openInvestigation(page)
    await expect(page.getByLabel('Sample Number')).toBeVisible()
  })

  test('SI-03 disables search when the sample number is empty', async ({ page }) => {
    await openInvestigation(page)
    await expect(page.getByRole('button', { name: 'Investigate sample' })).toBeDisabled()
  })

  test('SI-04 retrieves and displays sample identity and status', async ({ page }) => {
    await openInvestigation(page)
    await page.route(`**/api/v1/quality/samples/${sampleNumber}/investigation`, route => route.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify(investigation),
    }))
    await searchSample(page)
    await expect(page.getByText(sampleNumber).first()).toBeVisible()
    await expect(page.getByText('FAILED').first()).toBeVisible()
  })

  test('SI-05 displays batch, product, and facility traceability', async ({ page }) => {
    await openInvestigation(page)
    await page.route(`**/api/v1/quality/samples/${sampleNumber}/investigation`, route => route.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify(investigation),
    }))
    await searchSample(page)
    await expect(page.getByText('BAT-2026-000125', { exact: true })).toBeVisible()
    await expect(page.getByText(/Semi-Sweet Chocolate Chips/)).toBeVisible()
    await expect(page.getByText('Miami Manufacturing')).toBeVisible()
  })

  test('SI-06 displays the inspection plan and version', async ({ page }) => {
    await openInvestigation(page)
    await page.route(`**/api/v1/quality/samples/${sampleNumber}/investigation`, route => route.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify(investigation),
    }))
    await searchSample(page)
    await expect(page.getByText('IP-CHIPS')).toBeVisible()
    await expect(page.getByText('V1')).toBeVisible()
  })

  test('SI-07 displays measurement values and failed outcome', async ({ page }) => {
    await openInvestigation(page)
    await page.route(`**/api/v1/quality/samples/${sampleNumber}/investigation`, route => route.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify(investigation),
    }))
    await searchSample(page)
    const moistureRow = page.getByRole('row').filter({
      has: page.getByText('MOISTURE', { exact: true }),
    })
    await expect(moistureRow).toContainText('Moisture')
    await expect(moistureRow).toContainText('3.1 %')
    await expect(moistureRow).toContainText(/fail/i)
  })

  test('SI-08 displays nonconformance details', async ({ page }) => {
    await openInvestigation(page)
    await page.route(`**/api/v1/quality/samples/${sampleNumber}/investigation`, route => route.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify(investigation),
    }))
    await searchSample(page)
    await expect(page.getByText('NC-125')).toBeVisible()
    await expect(page.getByText('OUT_OF_SPEC')).toBeVisible()
  })

  test('SI-09 displays active quality-hold details', async ({ page }) => {
    await openInvestigation(page)
    await page.route(`**/api/v1/quality/samples/${sampleNumber}/investigation`, route => route.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify(investigation),
    }))
    await searchSample(page)
    await expect(page.getByText('HOLD-125')).toBeVisible()
    await expect(page.getByText('ACTIVE').first()).toBeVisible()
  })

  test('SI-10 displays evidence gaps and keeps decisions human-controlled', async ({ page }) => {
    await openInvestigation(page)
    await page.route(`**/api/v1/quality/samples/${sampleNumber}/investigation`, route => route.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify(investigation),
    }))
    await searchSample(page)
    await expect(page.getByText('Certificate of analysis is unavailable.')).toBeVisible()
    await expect(page.getByText(/AI cannot approve dispositions or release quality holds/)).toBeVisible()
    await expect(page.getByRole('button', { name: /approve disposition|release hold/i })).toHaveCount(0)
  })
})
