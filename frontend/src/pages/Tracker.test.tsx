import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import TrackerPage from '@/pages/Tracker'
import { baseRoutes } from '@/test/fixtures'
import { makeApplication, mockApi, page, renderWithProviders } from '@/test/utils'

afterEach(() => vi.unstubAllGlobals())

const apps = [
  makeApplication({ id: 'a1', job_title: 'Junior Python Developer', status: 'saved' }),
  makeApplication({ id: 'a2', job_title: 'Django Intern', company: 'Beta (Demo)', status: 'applied', applied_at: '2026-11-25T00:00:00Z' }),
]

describe('Application tracker', () => {
  it('places each application in its status column', async () => {
    mockApi({ ...baseRoutes, '/applications': page(apps) })
    renderWithProviders(<TrackerPage />, { route: '/applications' })
    const saved = await screen.findByTestId('column-saved')
    expect(within(saved).getByText('Junior Python Developer')).toBeInTheDocument()
    expect(within(screen.getByTestId('column-applied')).getByText('Django Intern')).toBeInTheDocument()
    expect(within(screen.getByTestId('column-interview')).queryAllByRole('button')).toHaveLength(0)
  })

  it('filters applications by search text', async () => {
    const { calls } = mockApi({ ...baseRoutes, '/applications': page(apps) })
    renderWithProviders(<TrackerPage />, { route: '/applications' })
    await screen.findByTestId('column-saved')
    await userEvent.type(screen.getByLabelText('Search applications'), 'Django')
    await waitFor(() => expect(calls.some((c) => c.url.pathname === '/api/v1/applications' && c.url.searchParams.get('q') === 'Django')).toBe(true))
  })

  it('blocks moving a submitted application back to a pre-submission stage', async () => {
    const { calls } = mockApi({ ...baseRoutes, '/applications': page(apps) })
    renderWithProviders(<TrackerPage />, { route: '/applications' })
    await screen.findByTestId('column-saved')
    const data = new Map<string, string>()
    const dataTransfer = { setData: (k: string, v: string) => data.set(k, v), getData: (k: string) => data.get(k) ?? '' }
    const { fireEvent } = await import('@testing-library/react')
    fireEvent.dragStart(within(screen.getByTestId('column-applied')).getByRole('button'), { dataTransfer })
    fireEvent.drop(screen.getByTestId('column-saved'), { dataTransfer })
    expect(await screen.findByText(/cannot be moved back/)).toBeInTheDocument()
    expect(calls.some((c) => c.method === 'PATCH')).toBe(false)
  })

  it('moves an application forward by drag and drop', async () => {
    const { calls } = mockApi({ ...baseRoutes, '/applications': page(apps), 'PATCH /applications': { ...apps[0], status: 'interested', events: [], documents: [] } })
    renderWithProviders(<TrackerPage />, { route: '/applications' })
    await screen.findByTestId('column-saved')
    const data = new Map<string, string>()
    const dataTransfer = { setData: (k: string, v: string) => data.set(k, v), getData: (k: string) => data.get(k) ?? '' }
    const { fireEvent } = await import('@testing-library/react')
    fireEvent.dragStart(within(screen.getByTestId('column-saved')).getByRole('button'), { dataTransfer })
    fireEvent.drop(screen.getByTestId('column-interested'), { dataTransfer })
    await waitFor(() => expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({ status: 'interested' }))
    expect(calls.find((c) => c.method === 'PATCH')?.url.pathname).toBe('/api/v1/applications/a1')
  })

  it('shows an empty state with a link to find jobs', async () => {
    mockApi(baseRoutes)
    renderWithProviders(<TrackerPage />, { route: '/applications' })
    expect(await screen.findByText('No applications yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Find jobs' })).toHaveAttribute('href', '/jobs')
  })

  it('removes a pre-submission application from the queue after confirmation', async () => {
    const { calls } = mockApi({
      ...baseRoutes,
      '/applications': page(apps),
      '/applications/a1': { ...apps[0], events: [], documents: [] },
      'DELETE /applications': () => new Response(null, { status: 204 }),
    })
    renderWithProviders(<TrackerPage />, { route: '/applications?focus=a1' })
    await userEvent.click(await screen.findByRole('button', { name: 'Remove from tracker' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(within(dialog).getByText('Remove this application?')).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.url.pathname === '/api/v1/applications/a1')).toBe(true))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('does not offer removal for a submitted application', async () => {
    mockApi({ ...baseRoutes, '/applications': page(apps), '/applications/a2': { ...apps[1], events: [], documents: [] } })
    renderWithProviders(<TrackerPage />, { route: '/applications?focus=a2' })
    expect(await screen.findByText(/Set the status to Withdrawn instead/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Remove from tracker' })).not.toBeInTheDocument()
  })
})
