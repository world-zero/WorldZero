// @vitest-environment jsdom
/** Seam: ModTotal's refresh key. The phone You badge re-reads the mod queue when the route changes. */
import { act, cleanup, render } from '@testing-library/react'
import { MemoryRouter, useNavigate } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import ModTotal from '../ModTotal'

const useAdminCounts = vi.hoisted(() => vi.fn())
vi.mock('../../../pages/admin/useAdminCounts', () => ({
  useAdminCounts,
  modTotal: () => 0,
}))
afterEach(cleanup)

it('calls the counts hook with a new key after navigation', () => {
  let go: (to: string) => void = () => {}
  const Nav = () => ((go = useNavigate()), null)
  render(
    <MemoryRouter initialEntries={['/']}>
      <Nav />
      <ModTotal onTotal={() => {}} />
    </MemoryRouter>,
  )
  act(() => go('/tasks'))
  const keys = useAdminCounts.mock.calls.map((c) => c[0])
  expect(keys).toContain('/')
  expect(keys).toContain('/tasks')
})
