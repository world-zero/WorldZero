// @vitest-environment jsdom
/**
 * Seam: every surface that renders praxis media. Each is mounted with one
 * sensitive item; a render that bypasses `SensitiveMedia` fails here.
 */
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import type { ReactElement } from 'react'
import { afterEach, describe, expect, it } from 'vitest'
import '../../i18n'
import { AuthContext } from '../../auth/AuthContext'
import type { MediaItemOut } from '../../api/praxis'
import { aCurrentUser, aPraxisCard } from '../../test/fixtures'
import MediaGallery from '../MediaGallery'
import { PraxisMediaGallery } from '../praxisCard/shared'
import MarkdownPreview, { mediaRef } from '../../pages/editPraxis/blocks/MarkdownPreview'

afterEach(cleanup)

const item = (over: Partial<MediaItemOut>): MediaItemOut => ({
  id: 1,
  praxis_id: 1,
  type: 'image',
  file_path: 'a.png',
  display_path: null,
  display_order: 0,
  sensitive: true,
  created_at: '2026-01-03T00:00:00Z',
  ...over,
})

const asViewer = (ui: ReactElement, show: boolean | null) =>
  render(
    <AuthContext.Provider
      value={{
        user: show === null ? null : aCurrentUser({ show_sensitive_media: show }),
        loading: false,
        refetch: async () => {},
        applyUser: () => {},
        signOut: async () => {},
      }}
    >
      {ui}
    </AuthContext.Provider>,
  )

const SURFACES: Record<string, (media: MediaItemOut[]) => ReactElement> = {
  'praxis detail gallery': (media) => <MediaGallery media={media} />,
  'feed card tiles': (media) => (
    <PraxisMediaGallery praxis={aPraxisCard({ media_items: media })} accent="var(--color-accent)" />
  ),
  'inline in a write-up': (media) => (
    <MarkdownPreview source={`Look:\n\n${media.map((m) => mediaRef(m.id)).join('\n\n')}`} media={media} />
  ),
}

describe.each(Object.entries(SURFACES))('%s', (_name, surface) => {
  it('blurs a sensitive image for a logged-out viewer and reveals on tap', () => {
    asViewer(surface([item({})]), null)
    expect(screen.getByTestId('sensitive-media')).toBeTruthy()
    const button = screen.getByRole('button')
    expect(button.tagName).toBe('BUTTON')
    fireEvent.click(button)
    expect(screen.queryByTestId('sensitive-media')).toBeNull()
    expect(document.querySelector('img')).toBeTruthy()
  })

  it('does not blur for a viewer who opted in', () => {
    asViewer(surface([item({})]), true)
    expect(screen.queryByTestId('sensitive-media')).toBeNull()
  })

  it('never blurs unmarked media', () => {
    asViewer(surface([item({ sensitive: false })]), false)
    expect(screen.queryByTestId('sensitive-media')).toBeNull()
  })

  it('renders no playable video or audio while blurred', () => {
    asViewer(surface([item({ type: 'video', file_path: 'a.mp4' }), item({ id: 2, type: 'audio', file_path: 'a.mp3' })]), false)
    expect(document.querySelector('video, audio')).toBeNull()
    expect(screen.getAllByRole('button').length).toBe(2)
  })
})
