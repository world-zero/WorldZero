import type { ComponentType, ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { CharacterOut } from '../../api/characters'
import { useCreateCharacter } from '../characterPaths/useCreateCharacter'
import { useAuth } from '../../auth/AuthContext'
import CreationBannedNotice from '../../components/CreationBannedNotice'
import { surfaceMap } from '../../factions'
import { resolveVariant } from '../../utils/factionDispatch'
import { UNAFFILIATED_FACTION_SLUG } from '../../utils/factions'
import './arrival.css'

type Form = ComponentType<{ state: ReturnType<typeof useCreateCharacter>; leadAction?: ReactNode }>

/** Step `character`: the `CreateCharacter` dispatcher's form, reskinned live by the pick; Back sits left of Cancel on na, above the form on a faction skin. */
export default function CharacterStep({ onCreated, onBack }: { onCreated: (c: CharacterOut) => Promise<void>; onBack?: () => void }) {
  const { t } = useTranslation('onboarding')
  const state = useCreateCharacter(onCreated)
  const { user } = useAuth()
  const map = surfaceMap('createCharacter')
  // Only na's form takes `leadAction`; the faction skins ignore it, so they get Back above instead.
  const Archetype = resolveVariant(map, state.factionSlug) as Form
  const inForm = Archetype === (map[UNAFFILIATED_FACTION_SLUG] as Form)
  const back = onBack && (
    <button type="button" className="ob-ghost ob-cap ob-bk" onClick={onBack}>
      {t('flow.back')}
    </button>
  )
  return (
    <section className="ar-create">
      <div className="toss ar-toss">
        {user?.character_creation_banned ? (
          <CreationBannedNotice />
        ) : (
          <>
            {!inForm && back}
            <Archetype state={state} leadAction={inForm ? back : undefined} />
          </>
        )}
      </div>
    </section>
  )
}
