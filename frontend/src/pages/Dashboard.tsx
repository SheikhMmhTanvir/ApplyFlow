import { Bot, BriefcaseBusiness, CalendarClock, RefreshCw, Send, Target, Trophy, Users } from 'lucide-react'
import { Link } from 'react-router-dom'

import { PageHeader, ScoreBadge, StatCard, StatusBadge } from '@/components/common'
import { RemoveApplicationButton } from '@/components/RemoveApplicationButton'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { EmptyState, ErrorState, LoadingState, Progress } from '@/components/ui/states'
import { useAuth } from '@/lib/auth'
import { useApplications, useAutomationRuns, useJobs, useMatches, useProfile, useReminders, useSettings, useSummary, useSyncJobs } from '@/lib/queries'
import { formatDate, label, relativeTime } from '@/lib/utils'

export default function DashboardPage() {
  const summary = useSummary()
  const settings = useSettings()
  const profile = useProfile()
  const threshold = settings.data?.match_threshold ?? 60
  const top = useMatches({ min_score: threshold, page_size: 5 })
  const newest = useJobs({ sort: 'discovered', page_size: 5 })
  const pending = useApplications({ status: ['saved', 'interested', 'preparing', 'ready_to_apply'], page_size: 6 })
  const interviews = useApplications({ status: ['interview'], page_size: 6 })
  const reminders = useReminders()
  const runs = useAutomationRuns()
  const sync = useSyncJobs()
  const { isAdmin } = useAuth()

  if (summary.isError) return <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
  const s = summary.data

  return (
    <div className="grid gap-6">
      <PageHeader
        title="Dashboard"
        description="Your job search at a glance."
        actions={
          <>
            <Button variant="outline" asChild>
              <Link to="/automation">
                <Bot /> Automation
              </Link>
            </Button>
            {isAdmin && (
              <Button onClick={() => sync.mutate(undefined)} loading={sync.isPending}>
                <RefreshCw /> Sync jobs now
              </Button>
            )}
          </>
        }
      />

      {profile.data && profile.data.completeness < 70 && (
        <Card className="border-primary/40 bg-accent/40">
          <CardContent className="flex flex-col gap-3 pt-5 sm:flex-row sm:items-center">
            <div className="flex-1">
              <p className="font-medium">Your profile is {profile.data.completeness}% complete</p>
              <p className="text-sm text-muted-foreground">Matching and document generation only use what you enter or import from your CV.</p>
              <Progress value={profile.data.completeness} className="mt-2 max-w-sm" />
            </div>
            <div className="flex gap-2">
              <Button variant="outline" asChild>
                <Link to="/resumes">Import a CV</Link>
              </Button>
              <Button asChild>
                <Link to="/profile">Complete profile</Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {!s ? (
        <LoadingState rows={2} label="Loading statistics" />
      ) : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <StatCard label="Jobs discovered" value={s.total_jobs_discovered} hint={`${s.open_jobs} open`} icon={<BriefcaseBusiness className="size-4" />} />
          <StatCard label="Matching jobs" value={s.jobs_matching_profile} hint={`score ≥ ${s.match_threshold}`} icon={<Target className="size-4" />} />
          <StatCard label="Pending" value={s.pending_applications} hint="not yet submitted" />
          <StatCard label="Submitted" value={s.applications_submitted} icon={<Send className="size-4" />} />
          <StatCard label="Interviews" value={s.interviews} icon={<Users className="size-4" />} />
          <StatCard label="Offers" value={s.offers} icon={<Trophy className="size-4" />} />
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>High-scoring opportunities</CardTitle>
            <CardDescription>Active jobs scoring at least {threshold}</CardDescription>
          </CardHeader>
          <CardContent>
            {top.isLoading ? (
              <LoadingState />
            ) : top.isError ? (
              <ErrorState error={top.error} onRetry={() => top.refetch()} />
            ) : !top.data?.items.length ? (
              <EmptyState title="No strong matches yet" description="Sync jobs and complete your profile (skills, preferred titles and locations) to see matches." />
            ) : (
              <ul className="divide-y">
                {top.data.items.map((m) => (
                  <li key={m.id} className="flex items-center gap-3 py-2.5">
                    <ScoreBadge score={m.overall_score} />
                    <div className="min-w-0 flex-1">
                      <Link to={`/jobs/${m.job_id}`} className="block truncate font-medium hover:underline">
                        {m.job_title}
                      </Link>
                      <p className="truncate text-xs text-muted-foreground">
                        {m.company} · {m.location || label(m.remote_type)}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Newly discovered jobs</CardTitle>
            <CardDescription>Most recently found across your sources</CardDescription>
          </CardHeader>
          <CardContent>
            {newest.isLoading ? (
              <LoadingState />
            ) : !newest.data?.items.length ? (
              <EmptyState title="No jobs yet" description="New jobs appear here after the next scheduled sync of the shared job catalog." />
            ) : (
              <ul className="divide-y">
                {newest.data.items.map((j) => (
                  <li key={j.id} className="flex items-center gap-3 py-2.5">
                    <ScoreBadge score={j.match?.overall_score} />
                    <div className="min-w-0 flex-1">
                      <Link to={`/jobs/${j.id}`} className="block truncate font-medium hover:underline">
                        {j.title}
                      </Link>
                      <p className="truncate text-xs text-muted-foreground">
                        {j.company} · found {relativeTime(j.first_discovered_at)}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Pending applications</CardTitle>
            <CardDescription>Saved or in preparation</CardDescription>
          </CardHeader>
          <CardContent>
            {!pending.data?.items.length ? (
              <EmptyState title="Nothing pending" description="Save jobs from Job Discovery to start tracking them." />
            ) : (
              <ul className="divide-y">
                {pending.data.items.map((a) => (
                  <li key={a.id} className="flex items-center gap-3 py-2.5">
                    <div className="min-w-0 flex-1">
                      <Link to={`/applications?focus=${a.id}`} className="block truncate font-medium hover:underline">
                        {a.job_title}
                      </Link>
                      <p className="truncate text-xs text-muted-foreground">
                        {a.company}
                        {a.deadline ? ` · deadline ${formatDate(a.deadline)}` : ''}
                      </p>
                    </div>
                    <StatusBadge status={a.status} />
                    <RemoveApplicationButton applicationId={a.id} jobTitle={a.job_title} mode="remove" iconOnly />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CalendarClock className="size-4" /> Upcoming deadlines & interviews
            </CardTitle>
            <CardDescription>Pending reminders</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3">
            {interviews.data?.items.map((a) => (
              <div key={a.id} className="flex items-center justify-between gap-2 rounded-md border p-2 text-sm">
                <span className="truncate">
                  Interview stage: <strong>{a.job_title}</strong> at {a.company}
                </span>
                <Badge>{a.interview_dates.length ? formatDate(a.interview_dates[a.interview_dates.length - 1], true) : 'no date set'}</Badge>
              </div>
            ))}
            {!reminders.data?.length && !interviews.data?.items.length ? (
              <EmptyState title="No upcoming reminders" description="Add deadlines, follow-ups or interview dates in the tracker." />
            ) : (
              <ul className="divide-y">
                {reminders.data?.slice(0, 6).map((r) => (
                  <li key={r.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                    <span className="truncate">{r.message}</span>
                    <Badge>{label(r.kind)} · {relativeTime(r.due_at)}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent automation activity</CardTitle>
        </CardHeader>
        <CardContent>
          {!runs.data?.length ? (
            <EmptyState title="No automation runs yet" />
          ) : (
            <ul className="divide-y">
              {runs.data.slice(0, 6).map((r) => (
                <li key={r.id} className="flex items-center gap-3 py-2 text-sm">
                  <Badge>{label(r.kind)}</Badge>
                  <span className={r.status === 'success' ? 'text-emerald-600 dark:text-emerald-400' : r.status === 'failed' ? 'text-destructive' : 'text-amber-600'}>{label(r.status)}</span>
                  <span className="truncate text-muted-foreground">{r.error_message || String(r.log?.[r.log.length - 1]?.msg ?? '')}</span>
                  <span className="ml-auto shrink-0 text-xs text-muted-foreground">{relativeTime(r.started_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
