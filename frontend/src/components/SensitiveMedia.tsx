import { useState, type MouseEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import type { MediaItemOut } from '../api/praxis'
import { useAuth } from '../auth/AuthContext'

/**
 * The one gate every praxis media render goes through, so no surface can show a
 * sensitive item unblurred by accident. The reveal lives in local state: it lasts
 * for this item on this page view and is never persisted.
 *
 * Images stay in the DOM (the blur needs them) but inert and hidden from the
 * accessibility tree. Video and audio are NOT rendered while blurred, so nothing
 * can autoplay, preload or be played.
 */
export default function SensitiveMedia({
  item,
  children,
}: {
  item: Pick<MediaItemOut, 'sensitive' | 'type'>
  children: ReactNode
}) {
  const { t } = useTranslation('praxis')
  const { user } = useAuth()
  const [revealed, setRevealed] = useState(false)

  if (!item.sensitive || user?.show_sensitive_media || revealed) return <>{children}</>

  const reveal = (event: MouseEvent) => {
    // The tile can sit inside a card link or a full-size image link.
    event.preventDefault()
    event.stopPropagation()
    setRevealed(true)
  }

  return (
    <div
      data-testid="sensitive-media"
      style={{
        position: 'relative',
        overflow: 'hidden',
        borderRadius: 8,
        minHeight: 96,
        height: '100%',
        background: 'var(--color-bg-surface-alt)',
      }}
    >
      {item.type === 'image' && (
        <div aria-hidden inert style={{ filter: 'blur(24px)', pointerEvents: 'none', height: '100%' }}>
          {children}
        </div>
      )}
      <button
        type="button"
        onClick={reveal}
        className="font-body"
        style={{
          position: 'absolute',
          inset: 0,
          width: '100%',
          minHeight: 44,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: 'var(--space-xs)',
          border: 0,
          background: 'color-mix(in srgb, var(--color-bg-surface) 40%, transparent)',
          color: 'var(--color-text-primary)',
          fontSize: 'var(--text-md)',
          textAlign: 'center',
          cursor: 'pointer',
        }}
      >
        {t('sensitive.reveal')}
      </button>
    </div>
  )
}
