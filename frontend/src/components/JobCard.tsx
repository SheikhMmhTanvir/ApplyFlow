import { Bookmark, Building2, CalendarClock, ExternalLink, MapPin } from 'lucide-react'
import { Link } from 'react-router-dom'

import { ScoreBadge, StatusBadge } from '@/components/common'
import { RemoveApplicationButton } from '@/components/RemoveApplicationButton'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/lib/auth'
import { useCreateApplication } from '@/lib/queries'
import type { Job } from '@/lib/types'
import { canRemoveApplication, formatDate, formatSalary, label } from '@/lib/utils'

export function JobCard({ job }: { job: Job }) {
  const save = useCreateApplication()
  const { isAdmin } = useAuth()
  const salary = formatSalary(job)
  return (
    <article className="flex flex-col gap-3 rounded-xl border bg-card p-4 shadow-sm transition-shadow hover:shadow-md sm:flex-row sm:items-start" data-testid="job-card">
      <ScoreBadge score={job.match?.overall_score} className="self-start" />
      <div className="min-w-0 flex-1">
        <Link to={`/jobs/${job.id}`} className="text-base font-semibold hover:underline">
          {job.title}
        </Link>
        <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
          <span className="inline-flex items-center gap-1">
            <Building2 className="size-3.5" />
            {job.company || 'Unknown company'}
          </span>
          <span className="inline-flex items-center gap-1">
            <MapPin className="size-3.5" />
            {job.location || 'Location not stated'}
          </span>
          {job.deadline && (
            <span className="inline-flex items-center gap-1">
              <CalendarClock className="size-3.5" />
              Deadline {formatDate(job.deadline)}
            </span>
          )}
        </div>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {job.remote_type !== 'unknown' && <Badge>{label(job.remote_type)}</Badge>}
          {job.employment_type !== 'unknown' && <Badge>{label(job.employment_type)}</Badge>}
          {job.experience_level !== 'unknown' && <Badge>{label(job.experience_level)}</Badge>}
          {salary && <Badge>{salary}</Badge>}
          {isAdmin && <Badge className="bg-transparent border">{job.source_name}</Badge>}
        </div>
        {job.required_skills.length > 0 && (
          <p className="mt-2 truncate text-xs text-muted-foreground">Skills: {job.required_skills.slice(0, 8).join(', ')}</p>
        )}
      </div>
      <div className="flex shrink-0 flex-row gap-2 sm:flex-col sm:items-end">
        {job.application_status ? (
          <>
            <StatusBadge status={job.application_status} />
            {job.application_id && canRemoveApplication(job.application_status) && (
              <RemoveApplicationButton applicationId={job.application_id} jobTitle={job.title} />
            )}
          </>
        ) : (
          <Button size="sm" onClick={() => save.mutate(job.id)} loading={save.isPending}>
            <Bookmark /> Save
          </Button>
        )}
        {job.apply_url && (
          <Button size="sm" variant="ghost" asChild>
            <a href={job.apply_url} target="_blank" rel="noopener noreferrer">
              <ExternalLink /> Posting
            </a>
          </Button>
        )}
      </div>
    </article>
  )
}
