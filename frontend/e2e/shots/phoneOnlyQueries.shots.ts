// #3922: snide hero aside + sticker inset take phone values on touch only; a 700px desktop keeps desktop.
import { test, expect } from '@playwright/test'

import { settle } from './settle'

const OUT = process.env.SHOT_DIR ?? 'test-results/shots'
test.use({ storageState: { cookies: [], origins: [] } })

const cases = [
  { name: 'phone', w: 390, h: 844, touch: true, aside: 'full', inset: '0px' },
  { name: 'desktop-1280', w: 1280, h: 900, touch: false, aside: '196px', inset: '-6px' },
  { name: 'desktop-700', w: 700, h: 900, touch: false, aside: '196px', inset: '-6px' },
]

for (const c of cases) {
  test.describe(c.name, () => {
    test.use({ hasTouch: c.touch, isMobile: c.touch })
    test(`snide hero ${c.name}`, async ({ page }) => {
      test.setTimeout(90_000)
      await page.setViewportSize({ width: c.w, height: c.h })
      await page.route('http://localhost:8000/**', async (route) => {
        const cors = {
          'access-control-allow-origin': route.request().headers().origin ?? '*',
          'access-control-allow-credentials': 'true',
          'access-control-allow-headers': '*',
          'access-control-allow-methods': '*',
        }
        if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers: cors })
        const response = await route.fetch()
        await route.fulfill({ response, headers: { ...response.headers(), ...cors } })
      })
      await page.goto('/factions/snide')
      await settle(page)
      const aside = page.locator('.snide-hero-aside').first()
      await expect(aside).toBeVisible()
      await page.screenshot({ path: `${OUT}/snide-hero-${c.name}.png` })
      const w = await aside.evaluate((el) => getComputedStyle(el).width)
      if (c.aside === 'full') expect(w).not.toBe('196px')
      else expect(w).toBe(c.aside)
      const inset = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--sticker-inset').trim())
      expect(inset).toBe(c.inset)
    })
  })
}
