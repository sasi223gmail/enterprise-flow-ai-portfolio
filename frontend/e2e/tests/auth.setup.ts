
import fs from 'node:fs'
import path from 'node:path'
import { test, expect } from '@playwright/test'

const statePath = path.resolve('playwright/.auth/user.json')
const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:5173'

test('sign in with the designated test Entra identity', async ({ browser }) => {
  test.setTimeout(180_000)

  await fs.promises.mkdir(path.dirname(statePath), { recursive: true })

  // First, check whether an existing saved session is usable.
  if (fs.existsSync(statePath)) {
    const existingContext = await browser.newContext({
      baseURL,	    
      storageState: statePath,
    })
    const existingPage = await existingContext.newPage()

    await existingPage.goto('/')

    const existingSession = existingPage.locator('.user-session')

    if (await existingSession.isVisible().catch(() => false)) {
      await existingContext.close()
      console.log('Reusing existing authenticated Entra session.')
      return
    }

    await existingContext.close()
    console.log('Saved session is not authenticated. Interactive login required.')
  }

  // No usable saved session: perform interactive authentication.
  const context = await browser.newContext({ baseURL })
  const page = await context.newPage()

  await page.goto('/')

  const session = page.locator('.user-session')
  const signIn = page.getByRole('link', {
    name: /sign in with microsoft/i,
  })

  if (await signIn.isVisible().catch(() => false)) {
    await signIn.click()
  }

  await expect(session).toBeVisible({ timeout: 150_000 })

  await context.storageState({ path: statePath })
  await context.close()

  console.log('Authenticated session saved successfully.')
})

