import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import type { MediaItemOut } from '../api/praxis'
import { mediaUrl } from '../utils/media'
import SensitiveMedia from './SensitiveMedia'

interface Props {
  media: MediaItemOut[]
  /** 'column' (default) stacks items; 'grid' uses a responsive minmax(150px,1fr) grid for image specimens. */
  layout?: 'column' | 'grid'
  /** Extra controls under each item (the mod blur toggle). */
  actions?: (item: MediaItemOut) => ReactNode
}

/** Media gallery with rounded images and clean borders (Style Guide §12.5). */
export default function MediaGallery({ media, layout = 'column', actions }: Props) {
  if (media.length === 0) return null

  const sorted = [...media].sort((a, b) => a.display_order - b.display_order || a.id - b.id)

  return (
    // `.user-media` marks the PLAYER's region so a faction flourish (Albescent's wash) stops at it (#1646).
    <div
      className="user-media"
      style={
        layout === 'grid'
          ? { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: 'var(--space-md)' }
          : { display: 'flex', flexDirection: 'column', gap: 'var(--space-md)' }
      }
    >
      {sorted.map((item) => (
        <div key={item.id}>
          <SensitiveMedia item={item}>
            <MediaItemView item={item} maxHeight={layout === 'grid' ? 140 : 384} />
          </SensitiveMedia>
          {actions?.(item)}
        </div>
      ))}
    </div>
  )
}

/** One media item, ungated: wrap it in `SensitiveMedia`. Also drawn inline in a write-up (`media:<id>`). */
export function MediaItemView({ item, maxHeight }: { item: MediaItemOut; maxHeight: number }) {
  const { t } = useTranslation('praxis')
        const src = mediaUrl(item.file_path)
        if (item.type === 'image') {
          // #1896: link to the full file (the browser's viewer beats a lightbox). `alt` is
          // empty (undescribed photos), so the link is named from the catalog.
          return (
            <a
              href={src}
              target="_blank"
              rel="noreferrer"
              aria-label={t('gallery.openImage')}
              style={{ display: 'block' }}
            >
              <img
                src={item.display_path ? mediaUrl(item.display_path) : src}
                alt=""
                loading="lazy"
                decoding="async"
                style={{
                  display: 'block',
                  width: '100%',
                  borderRadius: 8,
                  objectFit: 'cover',
                  maxHeight,
                  border: '1px solid var(--color-border)',
                }}
              />
            </a>
          )
        }
        if (item.type === 'video') {
          return (
            <video
              src={src}
              controls
              style={{
                width: '100%',
                borderRadius: 8,
                border: '1px solid var(--color-border)',
              }}
            />
          )
        }
        if (item.type === 'audio') {
          return (
            <audio
              src={src}
              controls
              className="w-full"
            />
          )
        }
        return null
}
