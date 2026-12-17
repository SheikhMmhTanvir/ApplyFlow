import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from '@/App'
import { safeNext } from '@/lib/auth'
import { adminUser, baseRoutes } from '@/test/fixtures'
import { mockApi, renderWithProviders } from '@/test/utils'

afterEach(() => vi.unstubAllGlobals())

const signedOut = () => new Response(JSON.stringify({ error: { code: 'not_authenticated', message: 'Please sign in.' } }), { status: 401 })

describe('auth pages', () => {
  it('signs in and returns to the page the user wanted', async () => {
    let signedIn = false
    const { calls } = mockApi({
      ...baseRoutes,
      '/auth/me': () => (signedIn ? { user: adminUser } : signedOut()),
      'POST /auth/login': () => {
        signedIn = true
        return { user: adminUser }
      },
    })
    renderWithProviders(<App />, { route: '/login?next=%2Fapplications' })
    await userEvent.type(await screen.findByLabelText('Email'), 'me@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'correct horse battery')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Application Tracker' })).toBeInTheDocument()
    const login = calls.find((c) => c.url.pathname.endsWith('/auth/login'))
    expect(login?.body).toEqual({ email: 'me@example.com', password: 'correct horse battery' })
  })

  it('shows the server error on a wrong password', async () => {
    mockApi({
      ...baseRoutes,
      '/auth/me': signedOut,
      'POST /auth/login': () => new Response(JSON.stringify({ error: { code: 'not_authenticated', message: 'Wrong email or password.' } }), { status: 401 }),
    })
    renderWithProviders(<App />, { route: '/login' })
    await userEvent.type(await screen.findByLabelText('Email'), 'me@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'nope-nope')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong email or password.')
  })

  it('checks the sign-up form before sending it', async () => {
    const { calls } = mockApi({ ...baseRoutes, '/auth/me': signedOut, 'POST /auth/register': { user: adminUser } })
    renderWithProviders(<App />, { route: '/register' })
    await userEvent.type(await screen.findByLabelText('Email'), 'new@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'long enough pass')
    await userEvent.type(screen.getByLabelText('Repeat password'), 'different pass')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('do not match')
    await userEvent.clear(screen.getByLabelText('Repeat password'))
    await userEvent.type(screen.getByLabelText('Repeat password'), 'long enough pass')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('accept the terms')
    expect(calls.some((c) => c.url.pathname.endsWith('/auth/register'))).toBe(false)
    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    await vi.waitFor(() => expect(calls.find((c) => c.url.pathname.endsWith('/auth/register'))?.body).toEqual({ email: 'new@example.com', password: 'long enough pass', accept_terms: true }))
  })

  it('shows the privacy policy without signing in', async () => {
    mockApi({ ...baseRoutes, '/auth/me': signedOut })
    renderWithProviders(<App />, { route: '/privacy' })
    expect(await screen.findByRole('heading', { name: 'Privacy policy' })).toBeInTheDocument()
  })

  it('only redirects inside the app after sign-in', () => {
    expect(safeNext('/jobs?q=x')).toBe('/jobs?q=x')
    expect(safeNext('//evil.example')).toBe('/')
    expect(safeNext('https://evil.example')).toBe('/')
    expect(safeNext(null)).toBe('/')
  })
})
