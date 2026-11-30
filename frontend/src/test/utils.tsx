import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { Toaster } from 'sonner'
import { vi } from 'vitest'

import { ThemeProvider } from '@/hooks/theme'
import type { Application, Job, Page } from '@/lib/types'

export type Handler = (url: URL, init?: RequestInit) => unknown | Promise<unknown>

/** Route table for a mocked `fetch`: the first prefix that matches the API path answers. */
export function mockApi(routes: Record<string, unknown | Handler>) {
  const calls: { method: string; url: URL; body?: unknown }[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost')
    const method = (init?.method ?? 'GET').toUpperCase()
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
    const path = url.pathname.replace(/^\/api\/v1/, '')
    const key = Object.keys(routes)
      .filter((k) => {
        const [m, p] = k.includes(' ') ? k.split(' ') : ['GET', k]
        return m === method && (path === p || path.startsWith(p.endsWith('/') ? p : `${p}/`) || path === p)
      })
      .sort((a, b) => b.length - a.length)[0]
    if (!key) return new Response(JSON.stringify({ error: { code: 'not_found', message: `No mock for ${method} ${path}` } }), { status: 404 })
    const entry = routes[key]
    const value = typeof entry === 'function' ? await (entry as Handler)(url, init) : entry
    if (value instanceof Response) return value
    return new Response(JSON.stringify(value), { status: 200, headers: { 'Content-Type': 'application/json' } })
  })
  vi.stubGlobal('fetch', fetchMock)
  return { fetchMock, calls }
}

export function renderWithProviders(ui: ReactNode, { route = '/' }: { route?: string } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity }, mutations: { retry: false } } })
  return render(
    <ThemeProvider>
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={[route]}>
          {ui}
          <Toaster />
        </MemoryRouter>
      </QueryClientProvider>
    </ThemeProvider>,
  )
}

export const page = <T,>(items: T[]): Page<T> => ({ items, total: items.length, page: 1, page_size: 20, pages: 1 })

export function makeJob(overrides: Partial<Job> = {}): Job {
  return {
    id: 'job-1', source_id: 'src-1', source_name: 'Demo board', source_type: 'demo', external_id: 'x1',
    title: 'Junior Python Developer', company: 'Acme (Demo)', location: 'Dhaka, Bangladesh',
    salary_min: 40000, salary_max: 60000, salary_currency: 'BDT', salary_period: 'month',
    employment_type: 'full_time', experience_level: 'junior', remote_type: 'hybrid', required_years: 1,
    posted_at: '2026-11-20T00:00:00Z', deadline: null, apply_url: 'https://example.com/apply',
    first_discovered_at: '2026-11-21T00:00:00Z', updated_at: '2026-11-21T00:00:00Z', is_active: true, duplicate_of_id: null,
    required_skills: ['Python', 'Django'], preferred_skills: [], match: null, application_id: null, application_status: null,
    ...overrides,
  }
}

export function makeApplication(overrides: Partial<Application> = {}): Application {
  return {
    id: 'app-1', job_id: 'job-1', job_title: 'Junior Python Developer', company: 'Acme (Demo)', location: 'Dhaka',
    apply_url: 'https://example.com/apply', source_name: 'Demo board', status: 'saved', notes: '', match_score: 82,
    applied_at: null, deadline: null, next_follow_up_at: null, interview_dates: [], submission_method: '',
    submission_confirmed: false, submission_reference: '', resume_id: null, board_position: 0, document_count: 0,
    created_at: '2026-11-21T00:00:00Z', updated_at: '2026-11-21T00:00:00Z',
    ...overrides,
  }
}
