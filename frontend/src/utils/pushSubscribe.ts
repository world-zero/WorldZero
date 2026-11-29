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
    // 422: the server won't push to this service, so don't keep a dead subscription.
    if (err instanceof ApiError && err.status === 422) {
      await sub.unsubscribe()
      return 'unsupported'
    }
    throw err
  }
  return 'ok'
}

/**
 * Sign-out: drop this browser's subscription server-side (needs the session, so call
 * before logout) and in the browser, so a shared phone stops getting this account's
 * pushes. Best effort: never blocks signing out.
 */
export async function unsubscribePush(): Promise<void> {
  try {
    if (!pushSupported()) return
    const reg = await navigator.serviceWorker.getRegistration()
    const sub = await reg?.pushManager.getSubscription()
    if (!sub) return
    await apiDelete('/push/subscriptions', { body: { endpoint: sub.endpoint } })
    await sub.unsubscribe()
  } catch {
    // Offline or already gone: the server prunes dead endpoints on send.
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
