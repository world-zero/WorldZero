/** The author's removed comment carries the mod's reason beneath it. */
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, it, expect } from 'vitest'
import '../../../i18n'
import type { CommentOut } from '../../../api/comments'
import { CommentRow } from '../CommentThread'

const COMMENT = {
  id: 7,
  praxis_id: 1,
  task_id: null,
  admin_note: 'Off-topic for this praxis.',
  is_censored: false,
  body_text: 'seedlings along the estuary',
  is_edited: false,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  author: { name_state: 'ok', id: 42, username: 'ada', display_name: 'Ada', avatar_url: '', faction_slug: 'na' },
  mentions: [],
} as CommentOut

const render = (comment: CommentOut) =>
  renderToStaticMarkup(
    <MemoryRouter>
      <CommentRow comment={comment} onEdited={() => {}} onWithdrawn={() => {}} />
    </MemoryRouter>,
  )

describe('CommentRow', () => {
  it('shows the removal reason to the author', () => {
    expect(render(COMMENT)).toContain('A mod removed this comment: Off-topic for this praxis.')
  })

  it('shows no note on an ordinary comment', () => {
    expect(render({ ...COMMENT, admin_note: null })).not.toContain('A mod removed')
  })
})
