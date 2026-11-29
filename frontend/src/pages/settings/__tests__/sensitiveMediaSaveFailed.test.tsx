// @vitest-environment jsdom
/** Seam: the Account "always show sensitive media" row says so when the save fails, and reverts. */
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

const h = vi.hoisted(() => ({ applyUser: vi.fn() }))
const user = { account_id: 1, email: 'a@b.c', provider: 'google', character: null, show_sensitive_media: false }

vi.mock('../../../auth/AuthContext', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../auth/AuthContext')>()),
  useAuth: () => ({ user, signOut: vi.fn(), applyUser: h.applyUser }),
}))
vi.mock('../../../api/auth', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../api/auth')>()),
  saveMediaPrefs: vi.fn().mockRejectedValue(new Error('nope')),
}))

import '../../../i18n'
import AccountSection from '../sections/AccountSection'

afterEach(cleanup)

describe('Account sensitive-media switch', () => {
  it('shows an error and restores the user when the save fails', async () => {
    render(<MemoryRouter><AccountSection sectionId="account" /></MemoryRouter>)
    fireEvent.click(screen.getByTestId('settings-sensitive-media'))
    expect(await screen.findByText('Could not save that setting.')).toBeTruthy()
    await waitFor(() => expect(h.applyUser).toHaveBeenLastCalledWith(user))
  })
})
