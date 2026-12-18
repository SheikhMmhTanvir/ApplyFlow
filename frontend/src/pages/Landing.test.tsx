import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from '@/App'
import { baseRoutes } from '@/test/fixtures'
import { mockApi, renderWithProviders } from '@/test/utils'

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
})

const signedOut = () => new Response(JSON.stringify({ error: { code: 'not_authenticated', message: 'Please sign in.' } }), { status: 401 })
const job = (title: string) => ({
  title, company: 'Acme', location: 'Dhaka', remote_type: 'hybrid', employment_type: 'full_time', experience_level: 'junior',
  posted_at: new Date().toISOString(), discovered_at: new Date().toISOString(), skills: ['Python'],
})

describe('landing page', () => {
  it('shows signed-out visitors the hero, about section and real numbers', async () => {
    mockApi({
      ...baseRoutes,
      '/auth/me': signedOut,
      '/public/stats': { active_jobs: 1234, companies: 210, new_this_week: 345, sources: 147 },
      '/public/latest-jobs': { items: [job('Python Developer'), job('Backend Intern'), job('Data Analyst')] },
    })
    renderWithProviders(<App />, { route: '/' })
    expect(await screen.findByRole('heading', { level: 1, name: /Find your next tech job/ })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Built by job seekers, for job seekers' })).toBeInTheDocument()
    expect(await screen.findByText('1,234+')).toBeInTheDocument()
    expect(screen.getByText('345 new jobs added this week')).toBeInTheDocument()
    const latest = screen.getByRole('heading', { name: 'The newest jobs in ApplyFlow' }).closest('section')!
    expect(within(latest).getByText('Python Developer')).toBeInTheDocument()
  })

  it('hides counters while the catalog is still small, and never shows fake numbers', async () => {
    mockApi({ ...baseRoutes, '/auth/me': signedOut, '/public/stats': { active_jobs: 3, companies: 1, new_this_week: 3, sources: 1 }, '/public/latest-jobs': { items: [] } })
    renderWithProviders(<App />, { route: '/' })
    expect(await screen.findByText(/Jobs collected from public job feeds/)).toBeInTheDocument()
    expect(screen.queryByText('open jobs right now')).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'The newest jobs in ApplyFlow' })).not.toBeInTheDocument()
  })

  it('carries the hero email over to the sign-up form', async () => {
    mockApi({ ...baseRoutes, '/auth/me': signedOut })
    renderWithProviders(<App />, { route: '/' })
    await userEvent.type(await screen.findByLabelText('Your email'), 'new@example.com')
    await userEvent.click(screen.getByRole('button', { name: /Get started free/ }))
    expect(await screen.findByRole('heading', { name: 'Create your account' })).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveValue('new@example.com')
  })

  it('still sends signed-out visitors of app pages to sign in', async () => {
    mockApi({ ...baseRoutes, '/auth/me': signedOut })
    renderWithProviders(<App />, { route: '/applications' })
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('shows the landing page at once while a sleeping API is still answering', async () => {
    mockApi({ ...baseRoutes, '/auth/me': () => new Promise(() => {}) })
    renderWithProviders(<App />, { route: '/' })
    expect(await screen.findByRole('heading', { level: 1, name: /Find your next tech job/ })).toBeInTheDocument()
  })

  it('waits for the API instead when this device was signed in before', async () => {
    localStorage.setItem('applyflow-signed-in', '1')
    mockApi({ ...baseRoutes, '/auth/me': () => new Promise(() => {}) })
    renderWithProviders(<App />, { route: '/' })
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByRole('heading', { level: 1, name: /Find your next tech job/ })).not.toBeInTheDocument()
  })

  it('shows signed-in users their dashboard at the root', async () => {
    mockApi(baseRoutes)
    renderWithProviders(<App />, { route: '/' })
    expect(await screen.findByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument()
  })
})
