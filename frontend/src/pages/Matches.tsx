import { Bookmark, Calculator, KanbanSquare } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { PageHeader, Pagination, ScoreBadge } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/states'
import { Table, TBody, TD, TH, THead, TR } from '@/components/ui/table'
import { useCreateApplication, useMatches, useRunAutomation } from '@/lib/queries'
import { label } from '@/lib/utils'

export default function MatchesPage() {
  const [minScore, setMinScore] = useState(0)
  const [page, setPage] = useState(1)
  const matches = useMatches({ min_score: minScore || undefined, page, page_size: 25 })
  const save = useCreateApplication()
  const rescore = useRunAutomation()

  return (
    <div>
      <PageHeader
        title="Job Matches"
        description="Every active job scored against your profile, highest first."
        actions={
          <Button onClick={() => rescore.mutate({ action: 'match' })} loading={rescore.isPending}>
            <Calculator /> Re-score all jobs
          </Button>
        }
      />
      <Card className="mb-4">
        <CardContent className="flex flex-wrap items-center gap-4 pt-5">
          <Label htmlFor="min-score">Minimum score: {minScore}</Label>
          <Input
            id="min-score"
            type="range"
            min={0}
            max={100}
            step={5}
            value={minScore}
            onChange={(e) => {
              setMinScore(Number(e.target.value))
              setPage(1)
            }}
            className="h-2 w-64 cursor-pointer p-0"
          />
        </CardContent>
      </Card>
      {matches.isLoading ? (
        <LoadingState rows={6} />
      ) : matches.isError ? (
        <ErrorState error={matches.error} onRetry={() => matches.refetch()} />
      ) : !matches.data?.items.length ? (
        <EmptyState title="No matches above this score" description="Lower the minimum score, sync more jobs, or add skills and preferred titles to your profile." />
      ) : (
        <Card>
          <Table>
            <THead>
              <TR>
                <TH>Score</TH>
                <TH>Job</TH>
                <TH className="hidden md:table-cell">Skills / Title / Location / Exp.</TH>
                <TH className="hidden lg:table-cell">Missing skills</TH>
                <TH className="text-right">Action</TH>
              </TR>
            </THead>
            <TBody>
              {matches.data.items.map((m) => (
                <TR key={m.id}>
                  <TD><ScoreBadge score={m.overall_score} /></TD>
                  <TD>
                    <Link to={`/jobs/${m.job_id}`} className="font-medium hover:underline">{m.job_title}</Link>
                    <p className="text-xs text-muted-foreground">{m.company} · {m.location || label(m.remote_type)}</p>
                  </TD>
                  <TD className="hidden tabular-nums text-muted-foreground md:table-cell">
                    {Math.round(m.skill_score)} / {Math.round(m.title_score)} / {Math.round(m.location_score)} / {Math.round(m.experience_score)}
                  </TD>
                  <TD className="hidden max-w-xs truncate text-xs text-muted-foreground lg:table-cell">{m.missing_skills.join(', ') || '—'}</TD>
                  <TD className="text-right">
                    {m.application_id ? (
                      <Button size="sm" variant="outline" asChild>
                        <Link to={`/applications?focus=${m.application_id}`}><KanbanSquare /> Tracker</Link>
                      </Button>
                    ) : (
                      <Button size="sm" onClick={() => save.mutate(m.job_id)} loading={save.isPending && save.variables === m.job_id}>
                        <Bookmark /> Save
                      </Button>
                    )}
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
          <div className="p-4">
            <Pagination page={matches.data.page} pages={matches.data.pages} total={matches.data.total} onPage={setPage} />
          </div>
        </Card>
      )}
    </div>
  )
}
