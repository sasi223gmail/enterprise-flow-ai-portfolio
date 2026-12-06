import { defineConfig, devices } from '@playwright/test'

const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:5173'

export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  workers: 1,
  reporter: [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]],
  timeout: 45_000,
  expect: { timeout: 10_000 },
  use: { baseURL, trace: 'retain-on-failure', screenshot: 'only-on-failure', video: 'retain-on-failure' },
  projects: [
    { name: 'auth-setup', testMatch: '**/auth.setup.ts', use: { ...devices['Desktop Chrome'], headless: false } },
    { name: 'chromium', testMatch: '**/*.spec.ts', dependencies: ['auth-setup'], use: { ...devices['Desktop Chrome'], storageState: 'playwright/.auth/user.json' } },
  ],
})
