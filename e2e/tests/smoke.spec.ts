import { expect, test } from '@playwright/test'

const SONARR = process.env.SONARR_URL ?? 'http://127.0.0.1:18990'
const KEY = process.env.FINALARR_API_KEY ?? ''

test('onboarding to a delivered report', async ({ page, request }) => {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login$/)
  await page.getByLabel('API-Schlüssel').fill(KEY)
  await page.getByRole('button', { name: 'Anmelden' }).click()
  await expect(page.getByRole('heading', { name: 'Übersicht' })).toBeVisible()

  // Step 1: Sonarr
  await page.getByRole('link', { name: 'Einrichtung starten' }).click()
  await page.getByLabel('Sonarr-Adresse').fill(SONARR)
  await page.getByLabel('API-Schlüssel').fill('demo-key')
  await page.getByRole('button', { name: 'Verbindung testen' }).click()
  await expect(page.getByText('Verbunden mit Sonarr 4.0.99-fake.')).toBeVisible()
  await page.getByRole('button', { name: 'Speichern' }).click()
  await expect(page.getByText(/webhook\/sonarr\//)).toBeVisible()
  await page.getByRole('button', { name: 'Weiter' }).click()

  // Step 2: follow (the first sync runs right after the instance was added)
  await expect(async () => {
    await page.getByRole('button', { name: 'Allen folgen' }).click()
    await expect(page.getByText(/Du folgst [1-9]\d* Serien/)).toBeVisible({ timeout: 2_000 })
  }).toPass({ timeout: 30_000 })
  await page.getByRole('button', { name: 'Weiter' }).click()

  // Step 3: a webhook channel pointing at the demo receiver
  await page.getByLabel('Dienst').selectOption('webhook')
  await page.getByRole('textbox', { name: 'URL', exact: true }).fill(`${SONARR}/_hooks`)
  await page.getByRole('button', { name: 'Testnachricht senden' }).click()
  await expect(page.getByText('Testnachricht verschickt.')).toBeVisible()
  await page.getByRole('button', { name: 'Speichern' }).click()
  await expect(page.getByRole('heading', { name: 'Übersicht' })).toBeVisible()

  // Wait until the followed series had their silent baseline, then add files.
  await expect(page.getByText('That Time I Got Reincarnated as a Slime').first()).toBeVisible({
    timeout: 30_000,
  })
  await request.post(`${SONARR}/_control/files`, {
    data: { series: 1, season: 3, files: Array.from({ length: 20 }, (_, i) => i + 1) },
  })
  await page.goto('/settings?tab=sonarr')
  await page.getByRole('button', { name: 'Jetzt abgleichen' }).click()

  // The report shows up in the log and reaches the channel.
  await expect(async () => {
    await page.goto('/events')
    await expect(page.getByText(/S03 E19–E20 verfügbar \(20\/24\)/)).toBeVisible({ timeout: 2_000 })
  }).toPass({ timeout: 40_000 })
  await expect(async () => {
    const hooks = (await (await request.get(`${SONARR}/_hooks`)).json()) as { message: string }[]
    expect(hooks.some((h) => h.message.includes('S03 E19–E20 verfügbar (20/24)'))).toBe(true)
  }).toPass({ timeout: 30_000 })
  await page.reload()
  const row = page.getByRole('listitem').filter({ hasText: /S03 E19–E20 verfügbar/ })
  await expect(row.getByLabel(/Webhook: gesendet/)).toBeVisible()
})

test('mobile navigation and settings fit small screens', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('API-Schlüssel').fill(KEY)
  await page.getByRole('button', { name: 'Anmelden' }).click()
  await expect(page.getByRole('heading', { name: 'Übersicht' })).toBeVisible()
  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 800 })
    await page.goto('/watch')
    await page.getByText('Mehr', { exact: true }).click()
    await page
      .getByRole('navigation', { name: 'Hauptnavigation' })
      .getByRole('link', { name: 'Einstellungen' })
      .click()
    await expect(page.getByRole('heading', { name: 'Einstellungen' })).toBeVisible()
    await page.getByRole('combobox', { name: 'Einstellungen' }).selectOption('media')
    await page.getByText('Trakt verbinden oder erneut anmelden').click()
    await expect(page.getByLabel('Client ID', { exact: true })).toBeVisible()
    await expect(page).toHaveURL(/tab=media/)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
  }
})

test('Trakt previews the account before enabling sync', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('API-Schlüssel').fill(KEY)
  await page.getByRole('button', { name: 'Anmelden' }).click()
  await expect(page.getByRole('heading', { name: 'Übersicht' })).toBeVisible()
  let confirmation: unknown
  await page.route('**/api/v1/media-servers/trakt/*', async (route) => {
    const action = route.request().url().split('/').pop()
    if (action === 'device')
      return route.fulfill({
        json: {
          ticket: 'pending',
          user_code: 'TEST-CODE',
          url: 'https://auth.trakt.tv/activate',
          interval: 0.25,
          expires: Date.now() / 1000 + 120,
        },
      })
    if (action === 'preview')
      return route.fulfill({
        json: {
          ticket: 'approved',
          name: 'Kodi user',
          matched: ['Severance'],
          missing: ['Other'],
          episodes: 10,
          listed: 2,
        },
      })
    if (action === 'confirm') confirmation = route.request().postDataJSON()
    return route.fulfill({ json: {} })
  })
  await page.goto('/settings')
  await expect(page.getByRole('button', { name: 'Einstellungen durchsuchen' })).toBeVisible()
  await page.keyboard.press('Control+k')
  const search = page.getByRole('searchbox')
  await search.fill('Kodi')
  await search.press('Enter')
  await expect(page).toHaveURL(/tab=media/)
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.getByText('Trakt verbinden oder erneut anmelden').click()
  await page.getByLabel('Client ID', { exact: true }).fill('mock')
  await page.getByLabel('Client Secret').fill('mock')
  await page.getByRole('button', { name: 'Gerätecode anfordern' }).click()
  await expect(page.getByText('TEST-CODE')).toBeVisible()
  await expect(page.getByText('Kodi user')).toBeVisible()
  expect(confirmation).toBeUndefined()
  await page.getByRole('button', { name: 'Abgleich aktivieren' }).click()
  await expect(page.getByText(/Verbunden. Der Abgleich läuft/)).toBeVisible()
  expect(confirmation).toEqual({ ticket: 'approved', follow: false })
})

test('library check reports a finding and keeps it ignored', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('API-Schlüssel').fill(KEY)
  await page.getByRole('button', { name: 'Anmelden' }).click()
  await expect(page.getByRole('heading', { name: 'Übersicht' })).toBeVisible()
  await page.getByRole('link', { name: 'Bibliothek', exact: true }).click()
  await page.getByRole('button', { name: 'Jetzt prüfen' }).click({ timeout: 60_000 })
  await expect(page.getByText('Staffel 27: 2 Dateien zu Folgen')).toBeVisible({ timeout: 30_000 })
  await expect(page.getByText('Old Show (2001)')).toBeVisible()
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/library.png`, fullPage: true })
  await page.getByRole('button', { name: 'Ignorieren: Frieren' }).click()
  await expect(page.getByText('Ignoriert · 1')).toBeVisible()
  await page.setViewportSize({ width: 320, height: 800 })
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/library-m.png`, fullPage: true })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await page.reload()
  await expect(page.getByText('Ignoriert · 1')).toBeVisible()
})
