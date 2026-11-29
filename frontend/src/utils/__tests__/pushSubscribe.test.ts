// @vitest-environment jsdom
/** Seam: deviceSubscribed() against stubbed browser push globals. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '../../api/apiError'
import { deviceSubscribed, subscribePush, unsubscribePush } from '../pushSubscribe'

const api = vi.hoisted(() => ({ post: vi.fn(), del: vi.fn() }))
vi.mock('../../api/client', () => ({ apiPost: api.post, apiDelete: api.del }))

function stubBrowser(registration: unknown) {
  vi.stubGlobal('Notification', { permission: 'granted' })
  vi.stubGlobal('PushManager', class {})
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true,
    value: { getRegistration: vi.fn().mockResolvedValue(registration) },
  })
}

beforeEach(() => {
  vi.stubGlobal('Notification', undefined)
})
afterEach(() => {
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'serviceWorker')
})

describe('deviceSubscribed', () => {
  it('is false when there is no service-worker registration', async () => {
    stubBrowser(undefined)
    expect(await deviceSubscribed()).toBe(false)
  })

  it('is false when the registration has no push subscription', async () => {
    stubBrowser({ pushManager: { getSubscription: vi.fn().mockResolvedValue(null) } })
    expect(await deviceSubscribed()).toBe(false)
  })

  it('is true when the registration holds a subscription', async () => {
    stubBrowser({ pushManager: { getSubscription: vi.fn().mockResolvedValue({}) } })
    expect(await deviceSubscribed()).toBe(true)
  })
})

describe('unsubscribePush and a 422 on subscribe', () => {
  function stubSub(sub: unknown) {
    stubBrowser({ pushManager: { getSubscription: vi.fn().mockResolvedValue(sub) } })
  }

  it('deletes the server row and the browser subscription', async () => {
    const unsubscribe = vi.fn().mockResolvedValue(true)
    stubSub({ endpoint: 'https://push/x', unsubscribe })
    await unsubscribePush()
    expect(api.del).toHaveBeenCalledWith('/push/subscriptions', {
      body: { endpoint: 'https://push/x' },
    })
    expect(unsubscribe).toHaveBeenCalled()
  })

  it('never throws when offline, and still drops the browser subscription', async () => {
    api.del.mockRejectedValueOnce(new Error('offline'))
    const unsubscribe = vi.fn().mockResolvedValue(true)
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    stubSub({ endpoint: 'e', unsubscribe })
    await expect(unsubscribePush()).resolves.toBeUndefined()
    expect(unsubscribe).toHaveBeenCalled()
    expect(warn).toHaveBeenCalled()
    warn.mockRestore()
  })

  it('drops the browser subscription when the server answers 422', async () => {
    const unsubscribe = vi.fn().mockResolvedValue(true)
    const sub = { toJSON: () => ({ endpoint: 'e', keys: { p256dh: 'k', auth: 'a' } }), unsubscribe }
    vi.stubGlobal('Notification', { permission: 'granted', requestPermission: async () => 'granted' })
    vi.stubGlobal('PushManager', class {})
    Object.defineProperty(navigator, 'serviceWorker', {
      configurable: true,
      value: { ready: Promise.resolve({ pushManager: { getSubscription: async () => sub } }) },
    })
    api.post.mockRejectedValueOnce(new ApiError(new Response(null, { status: 422 }), undefined))
    expect(await subscribePush('AAAA')).toBe('unsupported')
    expect(unsubscribe).toHaveBeenCalled()
  })
})
