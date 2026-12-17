import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from '@/App'
import { ADMIN_NAV, NAV } from '@/components/layout/AppLayout'
import { adminUser, baseRoutes } from '@/test/fixtures'
import { mockApi, renderWithProviders } from '@/test/utils'

afterEach(() => vi.unstubAllGlobals())

describe('navigation', () => {
  it('lists every page in the sidebar, plus Admin for admins', async () => {
    mockApi(baseRoutes)
    renderWithProviders(<App />)
    const nav = (await screen.findAllByRole('navigation', { name: 'Main' }))[0]
    for (const item of [...NAV, ADMIN_NAV]) expect(within(nav).getByRole('link', { name: new RegExp(item.label) })).toHaveAttribute('href', item.to)
    expect(NAV).toHaveLength(14)
  })

  it('hides admin pages and catalog sync from regular users', async () => {
    mockApi({ ...baseRoutes, '/auth/me': { user: { ...adminUser, is_admin: false, email_verified: false } } })
    renderWithProviders(<App />)
    const nav = (await screen.findAllByRole('navigation', { name: 'Main' }))[0]
    expect(within(nav).queryByRole('link', { name: 'Admin' })).not.toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /sync jobs now/i })).not.toBeInTheDocument()
    expect(screen.getByText(/confirm your email/i)).toBeInTheDocument()
  })

  it('sends signed-out visitors to the sign-in page', async () => {
    mockApi({ ...baseRoutes, '/auth/me': new Response(JSON.stringify({ error: { code: 'not_authenticated', message: 'Please sign in.' } }), { status: 401 }) })
    renderWithProviders(<App />, { route: '/applications' })
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('navigates between pages and marks the active link', async () => {
    mockApi(baseRoutes)
    renderWithProviders(<App />)
    expect(await screen.findByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument()
    const nav = screen.getAllByRole('navigation', { name: 'Main' })[0]
    await userEvent.click(within(nav).getByRole('link', { name: 'Application Tracker' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Application Tracker' })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: 'Application Tracker' })).toHaveAttribute('aria-current', 'page')
  })

  it('shows the unread notification count', async () => {
    mockApi({ ...baseRoutes, '/notifications': { items: [], total: 3, page: 1, page_size: 1, pages: 3, unread: 3 } })
    renderWithProviders(<App />)
    expect((await screen.findAllByLabelText('3 unread'))[0]).toHaveTextContent('3')
  })

  it('renders a not-found page for unknown routes', async () => {
    mockApi(baseRoutes)
    renderWithProviders(<App />, { route: '/does-not-exist' })
    expect(await screen.findByText(/not found/i)).toBeInTheDocument()
  })
})
