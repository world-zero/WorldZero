import { useState, type MouseEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import type { MediaItemOut } from '../api/praxis'
import { useAuth } from '../auth/AuthContext'

/** Every praxis media render goes through this gate. Video/audio are not rendered while blurred, so nothing can play. */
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
      className="relative h-full min-h-24 overflow-hidden rounded-lg bg-[var(--color-bg-surface-alt)]"
    >
      {item.type === 'image' && (
        <div aria-hidden inert className="pointer-events-none h-full blur-xl">
          {children}
        </div>
      )}
      <button
        type="button"
        onClick={reveal}
        className="font-body absolute inset-0 flex min-h-11 w-full cursor-pointer items-center justify-center border-0 bg-[var(--color-surface-scrim)] p-1 text-center text-[var(--color-text-primary)]"
      >
        {t('sensitive.reveal')}
      </button>
    </div>
  )
}
