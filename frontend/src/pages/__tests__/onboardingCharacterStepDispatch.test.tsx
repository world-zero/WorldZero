import { renderToStaticMarkup } from 'react-dom/server'
import { describe, it, expect, vi } from 'vitest'
import '../../i18n'

let slug = ''
vi.mock('../../auth/AuthContext', () => ({ useAuth: () => ({ user: {} }) }))
vi.mock('../characterPaths/useCreateCharacter', () => ({
  useCreateCharacter: () => ({ factionSlug: slug }),
}))
vi.mock('../../factions', () => ({
  surfaceMap: () => ({
    na: ({ leadAction }: { leadAction?: unknown }) => <p>na-form{leadAction ? ' with-lead' : ''}</p>,
    snide: () => <p>snide-form</p>,
  }),
}))

const CharacterStep = (await import('../onboarding/CharacterStep')).default
const render = () => renderToStaticMarkup(<CharacterStep onCreated={async () => {}} onBack={() => {}} />)

describe("the flow's character step", () => {
  it('draws na with Back in the form until a faction is picked', () => {
    slug = ''
    expect(render()).toContain('na-form with-lead')
  })

  it('reskins to the picked faction and keeps Back above it', () => {
    slug = 'snide'
    const html = render()
    expect(html).toContain('snide-form')
    expect(html).toContain('ob-bk')
    expect(html).not.toContain('na-form')
  })
})
