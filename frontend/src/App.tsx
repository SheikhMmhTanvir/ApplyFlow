import { lazy, Suspense } from 'react'
import { Route, Routes, useLocation } from 'react-router-dom'

import { AppLayout } from '@/components/layout/AppLayout'
import { LoadingState } from '@/components/ui/states'
import { probablySignedIn, RequireAdmin, RequireAuth, useAuth } from '@/lib/auth'
import { ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage, VerifyEmailPage } from '@/pages/auth/AuthPages'
import DashboardPage from '@/pages/Dashboard'
import LandingPage from '@/pages/Landing'

const AccountPage = lazy(() => import('@/pages/Account'))
const AdminPage = lazy(() => import('@/pages/Admin'))
const AnalyticsPage = lazy(() => import('@/pages/Analytics'))
const PrivacyPage = lazy(() => import('@/pages/Legal').then((m) => ({ default: m.PrivacyPage })))
const TermsPage = lazy(() => import('@/pages/Legal').then((m) => ({ default: m.TermsPage })))
const AnswersPage = lazy(() => import('@/pages/Answers'))
const AutomationPage = lazy(() => import('@/pages/Automation'))
const CompaniesPage = lazy(() => import('@/pages/Companies'))
const CoverLettersPage = lazy(() => import('@/pages/CoverLetters'))
const JobDetailPage = lazy(() => import('@/pages/JobDetail'))
const JobsPage = lazy(() => import('@/pages/Jobs'))
const MatchesPage = lazy(() => import('@/pages/Matches'))
const NotFoundPage = lazy(() => import('@/pages/NotFound'))
const NotificationsPage = lazy(() => import('@/pages/Notifications'))
const ProfilePage = lazy(() => import('@/pages/Profile'))
const ResumesPage = lazy(() => import('@/pages/Resumes'))
const SettingsPage = lazy(() => import('@/pages/Settings'))
const TailoringPage = lazy(() => import('@/pages/Tailoring'))
const TrackerPage = lazy(() => import('@/pages/Tracker'))

// A keyed boundary per route: React then shows the loading state while a route chunk loads, instead of
// keeping the previous page interactive under a new URL.
const page = (key: string, el: React.ReactNode) => <Suspense key={key} fallback={<LoadingState rows={4} />}>{el}</Suspense>

/**
 * Signed-out visitors to "/" see the landing page; every other app page asks them to sign in.
 * A first-time visitor sees it at once, without waiting for the API to say they aren't signed in.
 */
function SignedInApp() {
  const { user, isLoading } = useAuth()
  const { pathname } = useLocation()
  if (pathname === '/' && !user && (!isLoading || !probablySignedIn())) return <LandingPage />
  return <RequireAuth><AppLayout /></RequireAuth>
}

export default function App() {
  return (
    <Routes>
      {/* Public pages */}
      <Route path="about" element={<LandingPage />} />
      <Route path="login" element={<LoginPage />} />
      <Route path="register" element={<RegisterPage />} />
      <Route path="forgot-password" element={<ForgotPasswordPage />} />
      <Route path="reset-password" element={<ResetPasswordPage />} />
      <Route path="verify-email" element={<VerifyEmailPage />} />
      <Route path="privacy" element={page('privacy', <PrivacyPage />)} />
      <Route path="terms" element={page('terms', <TermsPage />)} />
      {/* Everything else needs a signed-in user */}
      <Route element={<SignedInApp />}>
        <Route index element={<DashboardPage />} />
        <Route path="jobs" element={page('jobs', <JobsPage />)} />
        <Route path="jobs/:id" element={page('jobs/:id', <JobDetailPage />)} />
        <Route path="companies" element={page('companies', <CompaniesPage />)} />
        <Route path="matches" element={page('matches', <MatchesPage />)} />
        <Route path="applications" element={page('applications', <TrackerPage />)} />
        <Route path="resumes" element={page('resumes', <ResumesPage />)} />
        <Route path="tailoring" element={page('tailoring', <TailoringPage />)} />
        <Route path="cover-letters" element={page('cover-letters', <CoverLettersPage />)} />
        <Route path="answers" element={page('answers', <AnswersPage />)} />
        <Route path="automation" element={page('automation', <AutomationPage />)} />
        <Route path="notifications" element={page('notifications', <NotificationsPage />)} />
        <Route path="analytics" element={page('analytics', <AnalyticsPage />)} />
        <Route path="profile" element={page('profile', <ProfilePage />)} />
        <Route path="settings" element={page('settings', <SettingsPage />)} />
        <Route path="account" element={page('account', <AccountPage />)} />
        <Route path="admin" element={page('admin', <RequireAdmin><AdminPage /></RequireAdmin>)} />
        <Route path="*" element={page('*', <NotFoundPage />)} />
      </Route>
    </Routes>
  )
}
