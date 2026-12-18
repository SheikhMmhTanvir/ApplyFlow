import { useMutation, useQuery, useQueryClient, type QueryKey } from '@tanstack/react-query'
import { toast } from 'sonner'

import { api, errorMessage } from './api'
import type {
  AnalyticsSummary,
  AppDocument,
  AppSettings,
  Application,
  ApplicationDetail,
  ApplicationStatus,
  AutomationRun,
  Job,
  JobDetail,
  Match,
  Notification,
  Page,
  Profile,
  Reminder,
  Resume,
  ResumeDetail,
  SavedSearch,
  Source,
  SourceCatalog,
  SourceStat,
  SyncResult,
  SyncRun,
  WeekActivity,
} from './types'

export type JobQuery = Record<string, string | number | boolean | string[] | undefined>

export const keys = {
  profile: ['profile'] as const,
  resumes: ['resumes'] as const,
  resume: (id: string) => ['resumes', id] as const,
  jobs: (q: JobQuery) => ['jobs', q] as const,
  job: (id: string) => ['job', id] as const,
  sources: ['sources'] as const,
  catalog: ['sources', 'catalog'] as const,
  syncRuns: ['sync-runs'] as const,
  savedSearches: ['saved-searches'] as const,
  matches: (q: JobQuery) => ['matches', q] as const,
  applications: (q: JobQuery) => ['applications', q] as const,
  application: (id: string) => ['application', id] as const,
  automationRuns: ['automation-runs'] as const,
  notifications: (q: JobQuery) => ['notifications', q] as const,
  reminders: ['reminders'] as const,
  summary: ['analytics', 'summary'] as const,
  sourceStats: ['analytics', 'sources'] as const,
  activity: (weeks: number) => ['analytics', 'activity', weeks] as const,
  settings: ['settings'] as const,
}

/** Mutation helper: toast on error/success and invalidate the given query prefixes. */
function useAppMutation<TVars, TResult>(
  fn: (vars: TVars) => Promise<TResult>,
  opts: { invalidate?: QueryKey[]; success?: string | ((r: TResult) => string); silentError?: boolean } = {},
) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: (result) => {
      opts.invalidate?.forEach((k) => qc.invalidateQueries({ queryKey: k }))
      if (opts.success) toast.success(typeof opts.success === 'function' ? opts.success(result) : opts.success)
    },
    onError: (err) => {
      if (!opts.silentError) toast.error(errorMessage(err))
    },
  })
}

const ALL_DATA: QueryKey[] = [['jobs'], ['job'], ['matches'], ['applications'], ['application'], ['analytics'], ['notifications'], ['reminders']]

// ---------------------------------------------------------------- profile & resumes
export const useProfile = () => useQuery({ queryKey: keys.profile, queryFn: () => api.get<Profile>('/profile') })
export const useSaveProfile = () =>
  useAppMutation((body: Partial<Profile>) => api.put<Profile>('/profile', body), {
    invalidate: [keys.profile, ['matches'], ['jobs'], ['job'], ['analytics']],
    success: 'Profile saved',
  })

export const useResumes = () => useQuery({ queryKey: keys.resumes, queryFn: () => api.get<Resume[]>('/resumes') })
export const useResume = (id: string | undefined) =>
  useQuery({ queryKey: keys.resume(id ?? ''), queryFn: () => api.get<ResumeDetail>(`/resumes/${id}`), enabled: !!id })
export const useUploadResume = () =>
  useAppMutation((form: FormData) => api.upload<ResumeDetail>('/resumes/upload', form), { invalidate: [keys.resumes], success: 'Resume uploaded' })
export const useUpdateResume = () =>
  useAppMutation(
    ({ id, ...body }: { id: string; label?: string; parsed_data?: Record<string, unknown>; is_default?: boolean }) =>
      api.patch<ResumeDetail>(`/resumes/${id}`, body),
    { invalidate: [keys.resumes], success: 'Resume updated' },
  )
export const useReparseResume = () =>
  useAppMutation((id: string) => api.post<ResumeDetail>(`/resumes/${id}/parse`), { invalidate: [keys.resumes], success: 'Resume re-parsed' })
export const useDeleteResume = () =>
  useAppMutation((id: string) => api.del<void>(`/resumes/${id}`), { invalidate: [keys.resumes], success: 'Resume deleted' })
export const useApplyResume = () =>
  useAppMutation(
    ({ id, overwrite }: { id: string; overwrite: boolean }) =>
      api.post<{ updated_fields: string[]; added_skills: string[]; rescoring?: boolean }>(`/resumes/${id}/apply-to-profile`, { overwrite }),
    {
      invalidate: [keys.profile, ['matches'], ['jobs'], ['job'], ['analytics']],
      success: (r) => `Profile updated (${r.updated_fields.length} fields, ${r.added_skills.length} new skills)`,
    },
  )

// ------------------------------------------------------------------------- jobs
export const useJobs = (q: JobQuery) =>
  useQuery({ queryKey: keys.jobs(q), queryFn: () => api.get<Page<Job>>('/jobs', q), placeholderData: (prev) => prev })
export const useJob = (id: string | undefined) =>
  useQuery({ queryKey: keys.job(id ?? ''), queryFn: () => api.get<JobDetail>(`/jobs/${id}`), enabled: !!id })
export const useSyncJobs = () =>
  useAppMutation((source_ids?: string[]) => api.post<{ results: SyncResult[] }>('/jobs/sync', source_ids ? { source_ids } : {}), {
    invalidate: [...ALL_DATA, keys.sources, keys.syncRuns],
    success: (r) => {
      const created = r.results.reduce((n, x) => n + (x.created ?? 0), 0)
      const failed = r.results.filter((x) => x.status === 'failed').length
      return `Synced ${r.results.length} source(s): ${created} new job(s)${failed ? `, ${failed} failed` : ''}`
    },
  })
export const useMatchJob = () =>
  useAppMutation(
    ({ id, ai }: { id: string; ai?: boolean }) => api.post<Match>(`/jobs/${id}/match`, { include_ai_explanation: !!ai }),
    { invalidate: [['job'], ['matches'], ['jobs']], success: 'Match score updated' },
  )
export const useSavedSearches = () => useQuery({ queryKey: keys.savedSearches, queryFn: () => api.get<SavedSearch[]>('/jobs/saved-searches') })
export const useCreateSavedSearch = () =>
  useAppMutation((body: { name: string; filters: Record<string, unknown> }) => api.post<SavedSearch>('/jobs/saved-searches', body), {
    invalidate: [keys.savedSearches],
    success: 'Search saved',
  })
export const useDeleteSavedSearch = () =>
  useAppMutation((id: string) => api.del<void>(`/jobs/saved-searches/${id}`), { invalidate: [keys.savedSearches], success: 'Search deleted' })

/** The source list is admin-only on the API; pass `enabled = isAdmin` so regular users never request it. */
export const useSources = (enabled = true) => useQuery({ queryKey: keys.sources, queryFn: () => api.get<Source[]>('/jobs/sources'), enabled })
export const useSourceCatalog = () => useQuery({ queryKey: keys.catalog, queryFn: () => api.get<SourceCatalog>('/jobs/sources/catalog') })
export const useSyncRuns = (enabled = true) =>
  useQuery({ queryKey: keys.syncRuns, queryFn: () => api.get<SyncRun[]>('/jobs/sources/runs', { limit: 30 }), enabled })
export const useCreateSource = () =>
  useAppMutation((body: { name: string; source_type: string; config: Record<string, unknown>; enabled: boolean }) => api.post<Source>('/jobs/sources', body), {
    invalidate: [keys.sources],
    success: 'Source added',
  })
export const useUpdateSource = () =>
  useAppMutation(({ id, ...body }: { id: string; enabled?: boolean; name?: string; config?: Record<string, unknown> }) => api.patch<Source>(`/jobs/sources/${id}`, body), {
    invalidate: [keys.sources],
    success: 'Source updated',
  })

// ------------------------------------------------------------------------- matches
export const useMatches = (q: JobQuery) =>
  useQuery({ queryKey: keys.matches(q), queryFn: () => api.get<Page<Match>>('/matches', q), placeholderData: (prev) => prev })

// -------------------------------------------------------------------- applications
export const useApplications = (q: JobQuery = {}) =>
  useQuery({ queryKey: keys.applications(q), queryFn: () => api.get<Page<Application>>('/applications', { page_size: 100, ...q }) })
export const useApplication = (id: string | undefined) =>
  useQuery({ queryKey: keys.application(id ?? ''), queryFn: () => api.get<ApplicationDetail>(`/applications/${id}`), enabled: !!id })
export const useCreateApplication = () =>
  useAppMutation((job_id: string) => api.post<ApplicationDetail>('/applications', { job_id }), {
    invalidate: ALL_DATA,
    success: 'Saved to your application tracker',
  })
/** Unsave a job / remove a not-yet-submitted application from the tracker queue. */
export const useDeleteApplication = () =>
  useAppMutation((id: string) => api.del<void>(`/applications/${id}`), {
    // ['application', id] is left alone: refetching it would only 404 now.
    invalidate: ALL_DATA.filter((k) => k[0] !== 'application'),
    success: 'Removed from your application tracker',
  })
export const useUpdateApplication = () =>
  useAppMutation(
    ({ id, ...body }: { id: string; status?: ApplicationStatus; note?: string; notes?: string; deadline?: string | null; next_follow_up_at?: string | null; interview_dates?: string[]; board_position?: number }) =>
      api.patch<ApplicationDetail>(`/applications/${id}`, body),
    { invalidate: ALL_DATA, success: 'Application updated' },
  )
export const useGenerateDocument = () =>
  useAppMutation(
    ({ id, kind, body }: { id: string; kind: 'tailor-resume' | 'cover-letter' | 'prepare-answers'; body?: unknown }) =>
      api.post<AppDocument>(`/applications/${id}/${kind}`, body ?? {}),
    { invalidate: [['application'], ['applications'], ['analytics']], success: (d) => `Generated ${d.title} (v${d.version})` },
  )
export const usePrepareApplication = () =>
  useAppMutation(({ id, tone }: { id: string; tone: string }) => api.post<Record<string, string>>(`/applications/${id}/prepare`, { tone }), {
    invalidate: [['application'], ['applications'], ['analytics']],
    success: 'Resume, cover letter and answers generated. Review them before using.',
  })
export const useUpdateDocument = () =>
  useAppMutation(
    ({ id, content, approve }: { id: string; content?: Record<string, unknown>; approve?: boolean }) =>
      api.patch<AppDocument>(`/documents/${id}`, { content, approve }),
    { invalidate: [['application'], ['applications']], success: (d) => (d.status === 'approved' ? 'Approved' : 'Saved') },
  )
export const useAutofill = () =>
  useAppMutation((id: string) => api.post<Record<string, unknown>>(`/applications/${id}/autofill`), {
    invalidate: [['application'], keys.automationRuns],
  })
export const useSubmitApplication = () =>
  useAppMutation(
    ({ id, ...body }: { id: string; mode: 'manual_confirmation' | 'browser' | 'api'; confirm: boolean; reference?: string }) =>
      api.post<Record<string, unknown>>(`/applications/${id}/submit`, body),
    { invalidate: [...ALL_DATA, keys.automationRuns] },
  )

// ---------------------------------------------------------------------- automation
export const useAutomationRuns = () =>
  useQuery({ queryKey: keys.automationRuns, queryFn: () => api.get<AutomationRun[]>('/automation/runs', { limit: 30 }) })
export const useRunAutomation = () =>
  useAppMutation(
    ({ action, level }: { action: 'discover' | 'match' | 'execute'; level?: number }) =>
      api.post<Record<string, unknown>>(`/automation/${action}`, action === 'execute' ? { level } : {}),
    { invalidate: [...ALL_DATA, keys.automationRuns, keys.sources, keys.syncRuns], success: 'Automation finished' },
  )

// ------------------------------------------------------------------- notifications
export const useNotifications = (q: JobQuery = {}) =>
  useQuery({
    queryKey: keys.notifications(q),
    queryFn: () => api.get<Page<Notification> & { unread: number }>('/notifications', q),
    refetchInterval: 60_000,
  })
export const useReminders = () => useQuery({ queryKey: keys.reminders, queryFn: () => api.get<Reminder[]>('/notifications/reminders') })
export const useMarkRead = () =>
  useAppMutation(({ id, read }: { id: string; read: boolean }) => api.patch<Notification>(`/notifications/${id}/read`, { read }), {
    invalidate: [['notifications']],
  })
export const useMarkAllRead = () =>
  useAppMutation(() => api.post<{ updated: number }>('/notifications/read-all'), { invalidate: [['notifications']], success: 'All marked as read' })
export const useProcessReminders = () =>
  useAppMutation(() => api.post<{ delivered: number }>('/notifications/reminders/process'), {
    invalidate: [['notifications'], keys.reminders],
    success: (r) => `${r.delivered} reminder(s) delivered`,
  })

// ----------------------------------------------------------------------- analytics
export const useSummary = () => useQuery({ queryKey: keys.summary, queryFn: () => api.get<AnalyticsSummary>('/analytics/summary') })
export const useSourceStats = (enabled = true) => useQuery({ queryKey: keys.sourceStats, queryFn: () => api.get<SourceStat[]>('/analytics/sources'), enabled })
export const useActivity = (weeks = 12) => useQuery({ queryKey: keys.activity(weeks), queryFn: () => api.get<WeekActivity[]>('/analytics/activity', { weeks }) })

// ------------------------------------------------------------------------ settings
export const useSettings = () => useQuery({ queryKey: keys.settings, queryFn: () => api.get<AppSettings>('/settings') })
export const useUpdateSettings = () =>
  useAppMutation((body: Partial<Omit<AppSettings, 'runtime'>>) => api.patch<AppSettings>('/settings', body), {
    invalidate: [keys.settings, ['matches'], ['jobs'], ['analytics']],
    success: 'Settings saved',
  })
