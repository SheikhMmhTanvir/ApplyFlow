/** Signed-in user state, guards for protected and admin-only pages, and account API hooks. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'

import { LoadingState } from '@/components/ui/states'

import { api, ApiError, UNAUTHORIZED_EVENT } from './api'

export interface User {
  id: string
  email: string
  is_admin: boolean
  email_verified: boolean
  created_at: string | null
  ai_daily_limit: number
  ai_used_today: number
}

export interface PublicConfig {
  app_name: string
  operator_name: string
  contact_email: string
  allow_signups: boolean
  email_enabled: boolean
  ai_daily_limit: number
  verify_email_to_sign_in?: boolean
  storage: string
}

export const authKeys = { me: ['auth', 'me'] as const, config: ['public', 'config'] as const }

/**
 * Remembers on this device whether someone was signed in, so the landing page can show at once for
 * visitors instead of waiting for the API (a sleeping free-tier server can take close to a minute).
 */
const SIGNED_IN_HINT = 'applyflow-signed-in'
function rememberSignedIn(user: User | null) {
  try {
    if (user) localStorage.setItem(SIGNED_IN_HINT, '1')
    else localStorage.removeItem(SIGNED_IN_HINT)
  } catch { /* storage blocked: the hint is only an optimisation */ }
}
export function probablySignedIn(): boolean {
  try {
    return localStorage.getItem(SIGNED_IN_HINT) === '1'
  } catch {
    return false
  }
}

async function fetchMe(): Promise<User | null> {
  try {
    const user = (await api.get<{ user: User }>('/auth/me')).user
    rememberSignedIn(user)
    return user
  } catch (err) {
    if (err instanceof ApiError && (err.status === 401 || err.status === 404)) {
      rememberSignedIn(null)
      return null
    }
    throw err
  }
}

export function useAuth() {
  const query = useQuery({ queryKey: authKeys.me, queryFn: fetchMe, staleTime: 60_000, retry: false })
  const user = query.data ?? null
  return { user, isLoading: query.isLoading, isAdmin: !!user?.is_admin, refetch: query.refetch, error: query.error }
}

export const usePublicConfig = () =>
  useQuery({ queryKey: authKeys.config, queryFn: () => api.get<PublicConfig>('/public/config'), staleTime: 5 * 60_000, retry: false })

/** When any API call answers 401 (session expired / signed out elsewhere), forget the cached user. */
export function useSessionWatcher() {
  const qc = useQueryClient()
  useEffect(() => {
    const onUnauthorized = () => {
      rememberSignedIn(null)
      qc.setQueryData(authKeys.me, null)
    }
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [qc])
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, isLoading } = useAuth()
  const location = useLocation()
  useSessionWatcher()
  if (isLoading) return <div className="p-6"><LoadingState rows={4} /></div>
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />
  return <>{children}</>
}

export function RequireAdmin({ children }: { children: ReactNode }) {
  const { isAdmin, isLoading } = useAuth()
  if (isLoading) return <LoadingState rows={3} />
  if (!isAdmin) return <Navigate to="/" replace />
  return <>{children}</>
}

/** Only allow redirects to paths inside this app (no open redirects). */
export function safeNext(next: string | null): string {
  if (!next || !next.startsWith('/') || next.startsWith('//') || next.startsWith('/\\')) return '/'
  return next
}

function useSetUser() {
  const qc = useQueryClient()
  return (user: User | null) => {
    rememberSignedIn(user)
    qc.clear() // never show a previous user's cached data
    qc.setQueryData(authKeys.me, user)
  }
}

export function useLogin() {
  const setUser = useSetUser()
  return useMutation({
    mutationFn: (body: { email: string; password: string }) => api.post<{ user: User }>('/auth/login', body),
    onSuccess: (r) => setUser(r.user),
  })
}

export interface RegisterResult {
  user: User
  /** true: no session yet, the account works once the emailed link is opened. */
  verification_required?: boolean
}

export function useRegister() {
  const setUser = useSetUser()
  return useMutation({
    mutationFn: (body: { email: string; password: string; accept_terms: boolean }) => api.post<RegisterResult>('/auth/register', body),
    onSuccess: (r) => {
      if (!r.verification_required) setUser(r.user)
    },
  })
}

/** Sign-in page: send a new confirmation link to an account that has not confirmed its email. */
export const useResendVerificationForLogin = () =>
  useMutation({ mutationFn: (body: { email: string; password: string }) => api.post<{ sent: boolean }>('/auth/login/resend-verification', body) })

export const isEmailNotVerified = (err: unknown) => err instanceof ApiError && err.code === 'email_not_verified'

export function useLogout() {
  const setUser = useSetUser()
  return useMutation({ mutationFn: () => api.post<void>('/auth/logout'), onSettled: () => setUser(null) })
}

export const useForgotPassword = () =>
  useMutation({ mutationFn: (email: string) => api.post<{ message: string }>('/auth/forgot-password', { email }) })

export function useResetPassword() {
  const setUser = useSetUser()
  return useMutation({
    mutationFn: (body: { token: string; password: string }) => api.post<{ user: User }>('/auth/reset-password', body),
    onSuccess: (r) => setUser(r.user),
  })
}

export function useVerifyEmail() {
  const setUser = useSetUser()
  return useMutation({
    mutationFn: (token: string) => api.post<{ user: User }>('/auth/verify-email', { token }),
    onSuccess: (r) => setUser(r.user), // opening the link also signs you in
  })
}

export const useResendVerification = () =>
  useMutation({ mutationFn: () => api.post<{ sent: boolean; already_verified: boolean }>('/auth/resend-verification') })

export const useChangePassword = () =>
  useMutation({ mutationFn: (body: { current_password: string; new_password: string }) => api.post<void>('/auth/change-password', body) })

export function useDeleteAccount() {
  const setUser = useSetUser()
  return useMutation({
    mutationFn: (body: { password: string; confirm: string }) => api.delWithBody<{ deleted: boolean }>('/account', body),
    onSuccess: () => setUser(null),
  })
}
