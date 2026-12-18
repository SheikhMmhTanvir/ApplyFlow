import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import JobsPage, { EMPTY_FILTERS, filtersToQuery } from '@/pages/Jobs'
import { adminUser, baseRoutes } from '@/test/fixtures'
import { makeJob, mockApi, page, renderWithProviders } from '@/test/utils'

afterEach(() => vi.unstubAllGlobals())

const jobRequests = (calls: { method: string; url: URL }[]) => calls.filter((c) => c.method === 'GET' && c.url.pathname === '/api/v1/jobs')

describe('filtersToQuery', () => {
  it('drops empty filters and splits skills', () => {
    expect(filtersToQuery(EMPTY_FILTERS)).toEqual(expect.objectContaining({ q: undefined, remote_type: undefined, sort: 'newest' }))
    const q = filtersToQuery({ ...EMPTY_FILTERS, skills: 'Python, Django', remote_type: ['remote'], source_id: 's1' })
    expect(q.skills).toEqual(['Python', 'Django'])
    expect(q.remote_type).toEqual(['remote'])
    expect(q.source_id).toEqual(['s1'])
  })
})

describe('Job Discovery page', () => {
  it('limits results to Bangladesh with one click', async () => {
    const { calls } = mockApi({ ...baseRoutes, '/jobs': page([makeJob()]) })
    renderWithProviders(<JobsPage />, { route: '/jobs' })
    await screen.findByTestId('job-card')
    expect(jobRequests(calls).at(-1)?.url.searchParams.get('in_bangladesh')).toBeNull()
    const toggle = screen.getByRole('button', { name: /Bangladesh only/ })
    await userEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-pressed', 'true')
    await waitFor(() => expect(jobRequests(calls).at(-1)?.url.searchParams.get('in_bangladesh')).toBe('true'))
    expect(screen.getByRole('link', { name: /Bangladesh Bank/ })).toHaveAttribute('href', 'https://erecruitment.bb.org.bd/')
  })

  it('renders job cards from the API', async () => {
    mockApi({ ...baseRoutes, '/jobs': page([makeJob(), makeJob({ id: 'job-2', title: 'FastAPI Backend Intern' })]) })
    renderWithProviders(<JobsPage />, { route: '/jobs' })
    expect(await screen.findAllByTestId('job-card')).toHaveLength(2)
    expect(screen.getByText('FastAPI Backend Intern')).toBeInTheDocument()
  })

  it('sends the search text and filters to the API', async () => {
    const { calls } = mockApi({ ...baseRoutes, '/jobs': page([makeJob()]) })
    renderWithProviders(<JobsPage />, { route: '/jobs' })
    await screen.findByTestId('job-card')

    await userEvent.type(screen.getByLabelText('Search jobs'), 'FastAPI')
    await userEvent.click(screen.getByRole('button', { name: 'Search' }))
    await waitFor(() => expect(jobRequests(calls).at(-1)?.url.searchParams.get('q')).toBe('FastAPI'))

    const arrangement = screen.getByRole('group', { name: 'Work arrangement' })
    const remote = Array.from(arrangement.querySelectorAll('button')).find((b) => b.textContent === 'Remote')!
    await userEvent.click(remote)
    expect(remote).toHaveAttribute('aria-pressed', 'true')
    await waitFor(() => expect(jobRequests(calls).at(-1)?.url.searchParams.getAll('remote_type')).toEqual(['remote']))

    await userEvent.selectOptions(screen.getByLabelText('Sort by'), 'score')
    await waitFor(() => {
      const last = jobRequests(calls).at(-1)!.url.searchParams
      expect(last.get('sort')).toBe('score')
      expect(last.get('q')).toBe('FastAPI')
    })
  })

  it('shows an empty state when nothing matches', async () => {
    mockApi(baseRoutes)
    renderWithProviders(<JobsPage />, { route: '/jobs' })
    expect(await screen.findByText("No jobs match these filters")).toBeInTheDocument()
  })

  it('links out to Bangladesh job sites with the current search', async () => {
    mockApi({ ...baseRoutes, '/jobs': page([makeJob()]) })
    renderWithProviders(<JobsPage />, { route: '/jobs?q=Django' })
    await screen.findByTestId('job-card')
    const nav = screen.getByRole('navigation', { name: 'Search other job sites' })
    const bdjobs = Array.from(nav.querySelectorAll('a')).find((a) => a.textContent?.includes('Bdjobs'))!
    expect(bdjobs).toHaveAttribute('href', 'https://bdjobs.com/h/jobs?fcatId=8&txtsearch=Django')
    expect(bdjobs).toHaveAttribute('target', '_blank')
    expect(bdjobs).toHaveAttribute('rel', 'noopener noreferrer')
  })
})

describe('job sources are admin-only', () => {
  const regular = { ...baseRoutes, '/auth/me': { user: { ...adminUser, is_admin: false } }, '/jobs': page([makeJob()]) }

  it('hides the source list, filter and badges from regular users', async () => {
    const { calls } = mockApi(regular)
    renderWithProviders(<JobsPage />, { route: '/jobs' })
    await screen.findByTestId('job-card')
    await waitFor(() => expect(calls.some((c) => c.url.pathname === '/api/v1/auth/me')).toBe(true))
    expect(screen.queryByLabelText('Source')).not.toBeInTheDocument()
    expect(screen.queryByText(makeJob().source_name)).not.toBeInTheDocument()
    expect(calls.some((c) => c.url.pathname === '/api/v1/jobs/sources')).toBe(false)
  })

  it('still shows them to admins', async () => {
    const { calls } = mockApi({ ...baseRoutes, '/jobs': page([makeJob()]) })
    renderWithProviders(<JobsPage />, { route: '/jobs' })
    expect(await screen.findByText(makeJob().source_name)).toBeInTheDocument()
    await waitFor(() => expect(calls.some((c) => c.url.pathname === '/api/v1/jobs/sources')).toBe(true))
  })
})
