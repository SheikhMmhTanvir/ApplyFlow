import type { AnalyticsSummary } from '@/lib/types'

export const summary: AnalyticsSummary = {
  total_jobs_discovered: 42, open_jobs: 40, duplicates_prevented: 3, jobs_matching_profile: 7, match_threshold: 60,
  average_match_score: 55.5, applications_total: 5, jobs_saved: 5, applications_prepared: 2, applications_submitted: 1,
  responses: 1, interviews: 1, offers: 0, rejections: 0, response_rate: 100, interview_conversion_rate: 100,
  by_status: { saved: 3, interested: 0, preparing: 0, ready_to_apply: 1, applied: 1, assessment: 0, interview: 0, offer: 0, rejected: 0, withdrawn: 0 },
  pending_applications: 4,
}

export const emptyPage = { items: [], total: 0, page: 1, page_size: 20, pages: 0 }

/** Every read endpoint the app shell and dashboard touch, returning empty data. */
export const adminUser = {
  id: 'user-1', email: 'me@example.com', is_admin: true, email_verified: true, created_at: '2026-11-21T00:00:00Z', ai_daily_limit: 20, ai_used_today: 0,
}

export const baseRoutes = {
  '/auth/me': { user: adminUser },
  '/public/config': { app_name: 'ApplyFlow', operator_name: 'ApplyFlow', contact_email: '', allow_signups: true, email_enabled: true, ai_daily_limit: 20, storage: 'local' },
  '/notifications': { ...emptyPage, unread: 0 },
  '/notifications/reminders': [],
  '/analytics/summary': summary,
  '/settings': { match_threshold: 60, automation_level: 1, auto_save_threshold: 70, match_weights: { skills: 45, title: 25, location: 15, experience: 15 }, runtime: {} },
  '/profile': { completeness: 90 },
  '/matches': emptyPage,
  '/jobs': emptyPage,
  '/jobs/sources': [],
  '/jobs/saved-searches': [],
  '/applications': emptyPage,
  '/automation/runs': [],
}
