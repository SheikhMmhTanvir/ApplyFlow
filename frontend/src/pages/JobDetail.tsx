import { ArrowLeft, Bookmark, Calculator, ExternalLink, KanbanSquare, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { PageHeader, ScoreBadge, SkillChips, StatusBadge } from '@/components/common'
import { RemoveApplicationButton } from '@/components/RemoveApplicationButton'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { EmptyState, ErrorState, LoadingState, Progress } from '@/components/ui/states'
import { ApiError } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useCreateApplication, useJob, useMatchJob } from '@/lib/queries'
import type { Match } from '@/lib/types'
import { canRemoveApplication, formatDate, formatSalary, label } from '@/lib/utils'

export default function JobDetailPage() {
  const { id } = useParams()
  const job = useJob(id)
  const { isAdmin } = useAuth()
  const match = useMatchJob()
  const save = useCreateApplication()
  const [details, setDetails] = useState<Match | null>(null)

  if (job.isLoading) return <LoadingState rows={6} label="Loading job" />
  if (job.error instanceof ApiError && (job.error.status === 404 || job.error.status === 422)) {
    // A bad or outdated link: retrying cannot help.
    return (
      <EmptyState
        pageTitle
        title="Job not found"
        description="This job does not exist or was removed from its job board."
        action={
          <Button asChild>
            <Link to="/jobs">Back to Job Discovery</Link>
          </Button>
        }
      />
    )
  }
  if (job.isError || !job.data) return <ErrorState error={job.error} onRetry={() => job.refetch()} />
  const j = job.data
  const m = j.match
  const runMatch = (ai: boolean) => match.mutate({ id: j.id, ai }, { onSuccess: (res) => setDetails(res) })
  const salary = formatSalary(j)

  return (
    <div className="grid gap-6">
      <Button variant="ghost" size="sm" asChild className="w-fit">
        <Link to="/jobs">
          <ArrowLeft /> Back to jobs
        </Link>
      </Button>
      <PageHeader
        title={j.title}
        description={`${j.company || 'Unknown company'} · ${j.location || 'Location not stated'}${isAdmin ? ` · via ${j.source_name}` : ''}`}
        actions={
          <>
            {j.application_id ? (
              <>
                <Button variant="outline" asChild>
                  <Link to={`/applications?focus=${j.application_id}`}>
                    <KanbanSquare /> Open in tracker
                  </Link>
                </Button>
                {canRemoveApplication(j.application_status) && (
                  <RemoveApplicationButton applicationId={j.application_id} jobTitle={j.title} variant="outline" size="default" />
                )}
              </>
            ) : (
              <Button onClick={() => save.mutate(j.id)} loading={save.isPending}>
                <Bookmark /> Save to tracker
              </Button>
            )}
            {j.apply_url && (
              <Button variant="outline" asChild>
                <a href={j.apply_url} target="_blank" rel="noopener noreferrer">
                  <ExternalLink /> Original posting
                </a>
              </Button>
            )}
          </>
        }
      />
      {!j.is_active && <p className="rounded-md bg-amber-500/10 p-3 text-sm text-amber-700 dark:text-amber-300">This posting was not present in the latest sync and may be closed.</p>}

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <div className="grid content-start gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Overview</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 text-sm">
              <div className="flex flex-wrap gap-1.5">
                <Badge>{label(j.remote_type)}</Badge>
                <Badge>{label(j.employment_type)}</Badge>
                <Badge>{label(j.experience_level)}</Badge>
                {j.required_years != null && <Badge>{j.required_years}+ years required</Badge>}
                {salary && <Badge>{salary}</Badge>}
                {j.application_status && <StatusBadge status={j.application_status} />}
              </div>
              <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div><dt className="text-muted-foreground">Posted</dt><dd>{formatDate(j.posted_at)}</dd></div>
                <div><dt className="text-muted-foreground">Deadline</dt><dd>{formatDate(j.deadline)}</dd></div>
                <div><dt className="text-muted-foreground">Discovered</dt><dd>{formatDate(j.first_discovered_at)}</dd></div>
                <div><dt className="text-muted-foreground">Updated</dt><dd>{formatDate(j.updated_at)}</dd></div>
              </dl>
              <div>
                <p className="mb-1 font-medium">Required skills</p>
                <SkillChips skills={j.required_skills} />
              </div>
              <div>
                <p className="mb-1 font-medium">Preferred skills</p>
                <SkillChips skills={j.preferred_skills} />
              </div>
              {j.duplicates.length > 0 && (
                <div>
                  <p className="mb-1 font-medium">Also listed on</p>
                  <ul className="list-inside list-disc text-muted-foreground">
                    {j.duplicates.map((d, i) => (
                      <li key={d.id}>
                        <Link className="hover:underline" to={`/jobs/${d.id}`}>{isAdmin ? d.source : `Another listing ${i + 1}`}</Link>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Job description</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="whitespace-pre-wrap text-sm leading-relaxed">{j.description || 'No description provided by the source.'}</div>
            </CardContent>
          </Card>
        </div>

        <Card className="h-fit">
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              Match analysis <ScoreBadge score={details?.overall_score ?? m?.overall_score} />
            </CardTitle>
            <CardDescription>Deterministic score: skills 45%, title 25%, location 15%, experience 15% (configurable in Settings).</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 text-sm">
            {(details ?? m) && (
              <div className="grid gap-2">
                {(['skill', 'title', 'location', 'experience'] as const).map((k) => {
                  const value = (details ?? m)![`${k}_score` as 'skill_score']
                  return (
                    <div key={k}>
                      <div className="flex justify-between text-xs"><span>{label(k)}</span><span className="tabular-nums">{Math.round(value)}</span></div>
                      <Progress value={value} />
                    </div>
                  )
                })}
              </div>
            )}
            {details ? (
              <div className="grid gap-3">
                <div><p className="mb-1 font-medium">Matched skills</p><SkillChips skills={[...details.matched_skills, ...details.matched_preferred_skills]} tone="good" /></div>
                <div><p className="mb-1 font-medium">Missing required skills</p><SkillChips skills={details.missing_skills} tone="bad" /></div>
                {details.missing_preferred_skills.length > 0 && <div><p className="mb-1 font-medium">Missing preferred skills</p><SkillChips skills={details.missing_preferred_skills} /></div>}
                <div><p className="font-medium">Location</p><p className="text-muted-foreground">{details.location_compatibility}</p></div>
                {details.experience_gaps.length > 0 && (
                  <div><p className="font-medium">Experience gaps</p><ul className="list-inside list-disc text-muted-foreground">{details.experience_gaps.map((g) => <li key={g}>{g}</li>)}</ul></div>
                )}
                {details.required_qualifications.length > 0 && (
                  <div><p className="font-medium">Qualifications mentioned</p><ul className="list-inside list-disc text-muted-foreground">{details.required_qualifications.map((g) => <li key={g}>{g}</li>)}</ul></div>
                )}
                <p className="rounded-md bg-muted p-3 text-muted-foreground">{details.explanation}</p>
                {details.ai_explanation && <p className="rounded-md border p-3"><Sparkles className="mr-1 inline size-3.5" />{details.ai_explanation}</p>}
              </div>
            ) : (
              <p className="text-muted-foreground">Calculate to see matched and missing skills, gaps and an explanation.</p>
            )}
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={() => runMatch(false)} loading={match.isPending && !match.variables?.ai}>
                <Calculator /> {details || m ? 'Recalculate' : 'Calculate match'}
              </Button>
              <Button size="sm" variant="outline" onClick={() => runMatch(true)} loading={match.isPending && !!match.variables?.ai}>
                <Sparkles /> Explain with AI
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
