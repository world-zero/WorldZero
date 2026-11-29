// @vitest-environment jsdom
import { describe, it, expect } from 'vitest'
import { renderHook, waitFor, act } from '@testing-library/react'
import { usePagedResource } from '../usePagedResource'

const fetchPage = (filter: string) => (offset: number, limit: number) =>
  Promise.resolve(Array.from({ length: limit }, (_, i) => `${filter}${offset + i}`))

describe('usePagedResource — a filter change drops the old window', () => {
  it('returning to an earlier filter restarts at its first page', async () => {
    const { result, rerender } = renderHook(
      ({ filter }) => usePagedResource(fetchPage(filter), [filter], 2),
      { initialProps: { filter: 'a' } },
    )
    await waitFor(() => expect(result.current.data).toEqual(['a0', 'a1']))
    act(() => result.current.loadMore())
    await waitFor(() => expect(result.current.data).toEqual(['a0', 'a1', 'a2', 'a3']))

    rerender({ filter: 'b' })
    await waitFor(() => expect(result.current.data).toEqual(['b0', 'b1']))
    rerender({ filter: 'a' })
    await waitFor(() => expect(result.current.data).toEqual(['a0', 'a1']))
  })
})
