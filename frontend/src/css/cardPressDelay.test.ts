import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'

it('delays the card press-in so a scroll can cancel it (#4347)', () => {
  const css = readFileSync(new URL('./10-layout-settings-inventory.css', import.meta.url), 'utf8')
  expect(css).toMatch(
    /@media \(pointer: coarse\) \{[^@]*?\[data-form-factor\] > article:has\(a\[data-card-link\]:active\) \{\s*transition-delay: 1\d\d ?ms;/,
  )
})
