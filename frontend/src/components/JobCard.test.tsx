import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { JobCard } from '@/components/JobCard'
import { makeApplication, makeJob, mockApi, renderWithProviders } from '@/test/utils'

afterEach(() => vi.unstubAllGlobals())

describe('JobCard', () => {
  it('shows the key job facts and a link to details', () => {
    mockApi({})
    renderWithProviders(<JobCard job={makeJob({ match: { id: 'm', overall_score: 87, skill_score: 90, title_score: 80, location_score: 100, experience_score: 70 } })} />)
    expect(screen.getByRole('link', { name: 'Junior Python Developer' })).toHaveAttribute('href', '/jobs/job-1')
    expect(screen.getByText('Acme (Demo)')).toBeInTheDocument()
    expect(screen.getByText('Dhaka, Bangladesh')).toBeInTheDocument()
    expect(screen.getByText('Hybrid')).toBeInTheDocument()
    expect(screen.getByText('87')).toBeInTheDocument()
    expect(screen.getByText(/Skills: Python, Django/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Posting/ })).toHaveAttribute('rel', expect.stringContaining('noopener'))
  })

  it('saves the job to the tracker', async () => {
    const { calls } = mockApi({ 'POST /applications': { ...makeApplication(), events: [], documents: [] } })
    renderWithProviders(<JobCard job={makeJob()} />)
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url.pathname.endsWith('/applications'))).toBe(true))
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ job_id: 'job-1' })
    expect(await screen.findByText('Saved to your application tracker')).toBeInTheDocument()
  })

  it('shows the status instead of Save when already tracked', () => {
    mockApi({})
    renderWithProviders(<JobCard job={makeJob({ application_id: 'a1', application_status: 'applied' })} />)
    expect(screen.queryByRole('button', { name: 'Save' })).not.toBeInTheDocument()
    expect(screen.getByText('Applied')).toBeInTheDocument()
  })
})
