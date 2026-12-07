import { test, expect } from '@playwright/test'

const session = {
  authenticated: true,
  user: { display_name: 'Stage 10 Test User', email: 'stage10@example.invalid' },
  organization: { code: 'NORTHSTAR', name: 'Northstar Chocolate Manufacturing Group' },
}
const customers = [
  { customer_code: 'MARS01', display_name: 'Mars', is_synthetic: true },
  { customer_code: 'THEH01', display_name: 'The Hershey Company', is_synthetic: true },
]

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/auth/session', route => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify(session),
  }))
  await page.route('**/api/v1/quality/customers', route => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify(customers),
  }))
  await page.goto('/')
  await expect(page.locator('.user-session')).toBeVisible()
  await page.getByRole('button', { name: 'Quality Team Agent' }).click()
  await expect(page.getByRole('heading', { name: 'Quality Team Agent', level: 1 })).toBeVisible()
})

test('standalone workspace asks a general question without a sample number', async ({ page }) => {
  await expect(page.getByLabel('Sample Number (optional)')).toBeVisible()
  await page.context().addCookies([{ name: 'ef_csrf', value: 'pw-csrf', url: 'http://127.0.0.1:5173' }])
  await page.route('**/api/v1/quality/assistant', async route => {
    expect(route.request().method()).toBe('POST')
    const csrfToken = route.request().headers()['x-csrf-token']
    expect(csrfToken).toBeTruthy()
    expect(JSON.parse(route.request().postData() ?? '{}')).toEqual({
      question: 'What is the approved moisture limit?',
    })
    await route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({
        answer: 'The approved requirement is recorded in [S1].',
        status: 'ANSWERED',
        citations: [{
          source_id: 'S1', document_id: 'doc-1', document_title: 'Northstar Quality Specification',
          document_version: 2, chunk_id: 'chunk-1', chunk_set_id: 'set-1',
          page_start: 4, page_end: 4, section_path: '4.2 Moisture',
        }],
        provider: 'gemini', model: 'gemini-test', customer_code: null,
        product_code: null, specification_resolution: null,
      }),
    })
  })
  await page.getByLabel('Your question').fill('What is the approved moisture limit?')
  await page.getByRole('button', { name: 'Ask Quality Team Agent' }).click()
  await expect(page.getByText('The approved requirement is recorded in [S1].')).toBeVisible()
  await expect(page.getByText('Northstar Quality Specification')).toBeVisible()
})

test('customer context includes selected ID, product and effective date', async ({ page }) => {
  await page.context().addCookies([{ name: 'ef_csrf', value: 'pw-csrf', url: 'http://127.0.0.1:5173' }])
  await page.route('**/api/v1/quality/assistant', async route => {
    const body = JSON.parse(route.request().postData() ?? '{}')
    expect(body.customer_code).toBe('THEH01')
    expect(body.product_code).toBe('NS-CHIPS')
    expect(body.effective_on).toMatch(/^\d{4}-\d{2}-\d{2}$/)
    await route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({
        answer: 'No approved customer requirement is available for this date.',
        status: 'INSUFFICIENT_EVIDENCE', citations: [], provider: null, model: null,
        customer_code: 'THEH01', product_code: 'NS-CHIPS',
        specification_resolution: 'NORTHSTAR_PRODUCT',
      }),
    })
  })
  await page.getByLabel('Customer context (optional)').selectOption('THEH01')
  await page.getByLabel('Product code').fill('NS-CHIPS')
  await page.getByLabel('Effective date (optional)').fill('2026-12-07')
  await page.getByLabel('Your question').fill('What does this customer require?')
  await page.getByRole('button', { name: 'Ask Quality Team Agent' }).click()
  await expect(page.getByText('INSUFFICIENT EVIDENCE')).toBeVisible()
})


test('batch context sends a batch number for database-backed evidence', async ({ page }) => {
  await page.context().addCookies([{ name: 'ef_csrf', value: 'pw-csrf', url: 'http://127.0.0.1:5173' }])
  await page.route('**/api/v1/quality/assistant', async route => {
    const body = JSON.parse(route.request().postData() ?? '{}')
    expect(body.batch_number).toBe('BAT-2026-000125')
    expect(body.sample_number).toBeUndefined()
    await route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({
        answer: 'Batch BAT-2026-000125 has two recorded samples.',
        status: 'ANSWERED', citations: [], provider: 'gemini', model: 'gemini-test',
        customer_code: null, product_code: null, specification_resolution: null,
        sample_number: null, batch_number: 'BAT-2026-000125',
      }),
    })
  })
  await page.getByLabel('Batch Number (optional)').fill('BAT-2026-000125')
  await page.getByLabel('Your question').fill('Summarize this batch and its tests.')
  await page.getByRole('button', { name: 'Ask Quality Team Agent' }).click()
  await expect(page.getByText('Batch BAT-2026-000125 has two recorded samples.')).toBeVisible()
  await expect(page.getByText('Context: Batch BAT-2026-000125')).toBeVisible()
})
