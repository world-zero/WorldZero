/**
 * #1556: `/tasks` is the only home of "Propose a task", on both form factors,
 * gated on `can_propose_task` (hidden, never disabled).
 */
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, it, expect, vi } from 'vitest'
import '../../../i18n'
import i18n from '../../../i18n'
import type { CurrentUser } from '../../../api/auth'
import type { TasksState } from '../useTasks'

const dispatch: { formFactor: 'mobile' | 'desktop' } = { formFactor: 'desktop' }

vi.mock('../../../hooks/useFormFactor', () => ({
  useFormFactor: () => dispatch.formFactor,
}))

const VIEWER: CurrentUser = {
  account_id: 1,
  email: 'wz_pilgrim@example.com',
  provider: 'google',
  character: null,
  is_admin: false,
  is_owner: false,
  permissions: [],
  has_accepted_terms: true,
  can_create_additional_character: false,
  character_creation_banned: false,
  can_start_as_albescent: false,
  albescent_revealed: false,
  albescent_glimpsed: false,
  can_propose_task: true,
  can_propose_metatask: false,
  can_apply_metatask: false,
  can_see_retired_tasks: false,
  can_see_pending_tasks: false,
  can_comment: true,
  can_vote: true,
  vote_lock_reason: null,
  vote_level_required: 1,
  albescent_level_required: 8,
  second_character_level_required: 5,
  era_name: 'Era 1',
  era_id: 1,
  rules_revision: 0,
  level_jump_reach: 0,
  level_jump_available: false,
  task_browse_defaults_to_eligible: false,
  show_sensitive_media: false,
}

const CANNED: TasksState = {
  user: null,
  tasks: [],
  loading: false,
  error: null,
  factions: [{ slug: 'everymen', status: 'visible' }],
  statusFilters: ['All', 'active'],
  taskType: 'standard',
  setTaskType: () => {},
  sort: 'level',
  setSort: () => {},
  status: 'All',
  setStatus: () => {},
  selectedFactions: [],
  setSelectedFactions: () => {},
  canSignUp: false,
  setCanSignUp: () => {},
  query: '',
  setQuery: () => {},
  clearFilters: () => {},
  hasMore: false,
  loadMore: () => {},
  signupMsg: null,
  handleSignup: async () => {},
  displayPointsFor: () => 0,
  displayMultiplierFor: () => 1,
}

const state: { current: TasksState } = { current: CANNED }

vi.mock('../useTasks', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../useTasks')>()),
  useTasks: () => state.current,
}))

import Tasks from '../../Tasks'

const PROPOSE_LABEL = i18n.t('common:actions.proposeTask')

function renderFor(user: CurrentUser | null): string {
  state.current = { ...CANNED, user }
  return renderToStaticMarkup(
    <MemoryRouter>
      <Tasks />
    </MemoryRouter>,
  )
}

const FORM_FACTORS = ['desktop', 'mobile'] as const

describe('the propose entry point lives on /tasks', () => {
  for (const formFactor of FORM_FACTORS) {
    describe(formFactor, () => {
      it('offers the route to a viewer the server would accept', () => {
        dispatch.formFactor = formFactor
        const html = renderFor(VIEWER)
        expect(html, 'route').toContain('href="/propose-task"')
        expect(html, 'label').toContain(PROPOSE_LABEL)
      })

      it('renders nothing at all when the viewer cannot propose', () => {
        dispatch.formFactor = formFactor
        const html = renderFor({ ...VIEWER, can_propose_task: false })
        expect(html, 'route').not.toContain('/propose-task')
        expect(html, 'label').not.toContain(PROPOSE_LABEL)
      })

      it('renders nothing for a signed-out visitor', () => {
        dispatch.formFactor = formFactor
        const html = renderFor(null)
        expect(html).not.toContain('/propose-task')
      })
    })
  }

  it('guard: the label resolves, so the negative assertions are looking at something', () => {
    expect(PROPOSE_LABEL).toBe('Propose a Task')
  })
})
