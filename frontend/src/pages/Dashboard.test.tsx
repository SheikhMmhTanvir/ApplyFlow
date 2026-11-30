import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import DashboardPage from '@/pages/Dashboard'
import { baseRoutes } from '@/test/fixtures'
import { makeJob, mockApi, page, renderWithProviders } from '@/test/utils'

afterEach(() => vi.unstubAllGlobals())

describe('Dashboard', () => {
  it('shows a loading state, then statistics and empty sections', async () => {
    let release: () => void = () => {}
    const gate = new Promise<void>((r) => (release = r))
    mockApi({ ...baseRoutes, '/analytics/summary': async () => (await gate, baseRoutes['/analytics/summary']) })
    renderWithProviders(<DashboardPage />)
    expect(screen.getByRole('status', { name: 'Loading statistics' })).toBeInTheDocument()
    release()
    expect(await screen.findByText('Jobs discovered')).toBeInTheDocument()
    expect(screen.getByText('42')).toBeInTheDocument()
    expect(await screen.findByText('No strong matches yet')).toBeInTheDocument()
    expect(screen.queryByRole('status', { name: 'Loading statistics' })).not.toBeInTheDocument()
  })

  it('lists newly discovered jobs', async () => {
    mockApi({ ...baseRoutes, '/jobs': page([makeJob({ title: 'Django Intern' })]) })
    renderWithProviders(<DashboardPage />)
    expect(await screen.findByRole('link', { name: 'Django Intern' })).toHaveAttribute('href', '/jobs/job-1')
  })

  it('shows an error with retry when the API fails, and recovers', async () => {
    let fail = true
    mockApi({
      ...baseRoutes,
      '/analytics/summary': () =>
        fail ? new Response(JSON.stringify({ error: { code: 'internal_error', message: 'Database unavailable' } }), { status: 500 }) : baseRoutes['/analytics/summary'],
    })
    renderWithProviders(<DashboardPage />)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Could not load this data')
    expect(alert).toHaveTextContent('Database unavailable')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Jobs discovered')).toBeInTheDocument()
  })
})
