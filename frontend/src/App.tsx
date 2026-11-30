import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router-dom'

import { AppLayout } from '@/components/layout/AppLayout'
import { LoadingState } from '@/components/ui/states'
import DashboardPage from '@/pages/Dashboard'

const AnalyticsPage = lazy(() => import('@/pages/Analytics'))
const AnswersPage = lazy(() => import('@/pages/Answers'))
const AutomationPage = lazy(() => import('@/pages/Automation'))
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

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="jobs" element={page('jobs', <JobsPage />)} />
        <Route path="jobs/:id" element={page('jobs/:id', <JobDetailPage />)} />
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
        <Route path="*" element={page('*', <NotFoundPage />)} />
      </Route>
    </Routes>
  )
}
