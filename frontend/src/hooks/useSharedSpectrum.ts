import { useLayoutEffect, type RefObject } from 'react'

/** Measures each `.spectrum-rule`'s x in the sheet (#4113) so `.spectrum-shared` can share one
 *  gradient space. Not `background-attachment: fixed`: it repaints on scroll and iOS ignores it. */
export function useSharedSpectrum(anchor: RefObject<HTMLElement | null>): void {
  useLayoutEffect(() => {
    const sheet = anchor.current?.parentElement
    if (!sheet) return
    const sync = () => {
      const left = sheet.getBoundingClientRect().left + sheet.clientLeft
      const marks = [...sheet.querySelectorAll<HTMLElement>('.spectrum-rule')]
      const xs = marks.map((el) => el.getBoundingClientRect().left - left)
      sheet.style.setProperty('--spec-w', `${sheet.clientWidth}px`)
      marks.forEach((el, i) => el.style.setProperty('--spec-x', `${xs[i]}px`))
    }
    sync()
    const ro = new ResizeObserver(sync)
    ro.observe(sheet)
    sheet.querySelectorAll('.spectrum-rule').forEach((el) => ro.observe(el))
    const mo = new MutationObserver(sync)
    mo.observe(sheet, { childList: true, subtree: true })
    return () => {
      ro.disconnect()
      mo.disconnect()
    }
  }, [anchor])
}
