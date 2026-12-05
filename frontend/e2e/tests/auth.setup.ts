import { test, expect } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'

const statePath = path.resolve('playwright/.auth/user.json')

test('sign in with the designated test Entra identity', async ({ page }) => {
  await fs.promises.mkdir(path.dirname(statePath), { recursive: true })
  await page.goto('/')
  const session = page.locator('.user-session')
  const signIn = page.getByRole('link', { name: /sign in with microsoft/i })

  if (await signIn.isVisible().catch(() => false)) {
    await signIn.click()
    await expect(session).toBeVisible({ timeout: 120_000 })
  } else {
    await expect(session).toBeVisible({ timeout: 30_000 })
  }
  await page.context().storageState({ path: statePath })
})
