import { screen } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import JobDetailPage from '@/pages/JobDetail'
import NotFoundPage from '@/pages/NotFound'
import { baseRoutes } from '@/test/fixtures'
import { mockApi, renderWithProviders } from '@/test/utils'

afterEach(() => vi.unstubAllGlobals())

const detail = (route: string) =>
  renderWithProviders(
    <Routes>
      <Route path="/jobs/:id" element={<JobDetailPage />} />
    </Routes>,
    { route },
  )

describe('Job detail page', () => {
  it('shows "Job not found" for a malformed link instead of a validation error', async () => {
    const invalid = new Response(JSON.stringify({ error: { code: 'validation_error', message: 'Request validation failed' } }), { status: 422 })
    mockApi({ ...baseRoutes, '/jobs/not-a-real-id': invalid })
    detail('/jobs/not-a-real-id')
    expect(await screen.findByRole('heading', { level: 1, name: 'Job not found' })).toBeInTheDocument()
    expect(screen.queryByText('Request validation failed')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /retry/i })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to Job Discovery' })).toHaveAttribute('href', '/jobs')
  })

  it('shows "Job not found" for a job that no longer exists', async () => {
    const missing = new Response(JSON.stringify({ error: { code: 'not_found', message: 'Job not found' } }), { status: 404 })
    mockApi({ ...baseRoutes, '/jobs/00000000-0000-0000-0000-000000000123': missing })
    detail('/jobs/00000000-0000-0000-0000-000000000123')
    expect(await screen.findByRole('heading', { level: 1, name: 'Job not found' })).toBeInTheDocument()
  })
})

describe('Not found page', () => {
  it('has a page heading', () => {
    renderWithProviders(<NotFoundPage />)
    expect(screen.getByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument()
  })
})
