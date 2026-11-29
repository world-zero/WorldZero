import { ApiError } from '../api/apiError'
import { apiDelete, apiPost } from '../api/client'
import { isIphoneSafari, isStandalone } from './installPrompt'

function keyBytes(b64url: string): Uint8Array<ArrayBuffer> {
  const b64 = b64url.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(b64url.length / 4) * 4, '=')
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))
}

const READY_MS = 8000

/** Is this device already subscribed? Never waits on a service worker that may not exist. */
export async function deviceSubscribed(): Promise<boolean> {
  if (!pushSupported() || Notification.permission !== 'granted') return false
  const reg = await navigator.serviceWorker.getRegistration()
  return !!(reg && (await reg.pushManager.getSubscription()))
}

export function pushSupported(): boolean {
  return 'Notification' in window && 'PushManager' in window && 'serviceWorker' in navigator
}

/**
 * Ask the browser, subscribe, register with the server (#3678's idempotent route).
 * 'denied' = the player said no; 'dismissed' = closed the prompt (ask again later).
 * Rejects when the service worker never comes up, so a tap cannot hang.
 */
export async function subscribePush(
  vapidPublicKey: string,
): Promise<'ok' | 'denied' | 'dismissed' | 'unsupported'> {
  if (!pushSupported()) return 'unsupported'
  const asked = await Notification.requestPermission()
  if (asked === 'denied') return 'denied'
  if (asked !== 'granted') return 'dismissed'
  const reg = await Promise.race([
    navigator.serviceWorker.ready,
    new Promise<never>((_, no) =>
      setTimeout(() => no(new Error('service worker not ready')), READY_MS),
    ),
  ])
  const sub =
    (await reg.pushManager.getSubscription()) ??
    (await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: keyBytes(vapidPublicKey),
    }))
  const { endpoint, keys } = sub.toJSON()
  try {
    await apiPost('/push/subscriptions', {
      body: { endpoint: endpoint!, keys: { p256dh: keys!.p256dh, auth: keys!.auth } },
    })
  } catch (err) {
    if (err instanceof ApiError && err.status === 422) {
      await sub.unsubscribe()
      return 'unsupported'
    }
    throw err
  }
  return 'ok'
}

/** Call before logout: the server delete needs the session. Never blocks sign-out. */
export async function unsubscribePush(): Promise<void> {
  try {
    if (!pushSupported()) return
    const reg = await navigator.serviceWorker.getRegistration()
    const sub = await reg?.pushManager.getSubscription()
    if (!sub) return
    try {
      await apiDelete('/push/subscriptions', { body: { endpoint: sub.endpoint } })
    } finally {
      // Unsubscribe even when the delete fails, or a shared phone keeps this account's pushes.
      await sub.unsubscribe()
    }
  } catch (err) {
    console.warn('push unsubscribe on sign-out failed', err)
  }
}

/** Why push cannot turn on, or ok. Priority: server, then device, then browser. */
export type PushState = 'ok' | 'keys' | 'ios' | 'denied' | 'unsupported'

export function pushBlock(vapidKey: string | null): PushState {
  if (!vapidKey) return 'keys'
  if (isIphoneSafari() && !isStandalone()) return 'ios'
  if (!pushSupported()) return 'unsupported'
  return typeof Notification !== 'undefined' && Notification.permission === 'denied' ? 'denied' : 'ok'
}
