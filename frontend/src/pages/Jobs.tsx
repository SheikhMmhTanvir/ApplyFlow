import { ExternalLink, Filter, RefreshCw, Save, Search, Trash2, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { JobCard } from '@/components/JobCard'
import { PageHeader, Pagination } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input, Select } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/states'
import { useAuth } from '@/lib/auth'
import { useCreateSavedSearch, useDeleteSavedSearch, useJobs, useSavedSearches, useSources, useSyncJobs, type JobQuery } from '@/lib/queries'
import { quickLinkGroups } from '@/lib/quickLinks'
import { label, splitList } from '@/lib/utils'

const REMOTE = ['remote', 'hybrid', 'onsite']
const EMPLOYMENT = ['full_time', 'internship', 'part_time', 'contract']
const LEVELS = ['internship', 'entry', 'junior', 'mid', 'senior', 'lead']
const SORTS = ['newest', 'score', 'deadline', 'discovered', 'salary', 'company', 'title', 'oldest']

export interface Filters {
  q: string
  location: string
  in_bangladesh: boolean
  company: string
  remote_type: string[]
  employment_type: string[]
  experience_level: string[]
  skills: string
  salary_min: string
  min_score: string
  source_id: string
  posted_after: string
  deadline_before: string
  sort: string
}

export const EMPTY_FILTERS: Filters = {
  q: '', location: '', in_bangladesh: false, company: '', remote_type: [], employment_type: [], experience_level: [], skills: '', salary_min: '',
  min_score: '', source_id: '', posted_after: '', deadline_before: '', sort: 'newest',
}

export function filtersToQuery(f: Filters): JobQuery {
  return {
    q: f.q || undefined,
    location: f.location || undefined,
    in_bangladesh: f.in_bangladesh || undefined,
    company: f.company || undefined,
    remote_type: f.remote_type.length ? f.remote_type : undefined,
    employment_type: f.employment_type.length ? f.employment_type : undefined,
    experience_level: f.experience_level.length ? f.experience_level : undefined,
    skills: f.skills ? splitList(f.skills) : undefined,
    salary_min: f.salary_min || undefined,
    min_score: f.min_score || undefined,
    source_id: f.source_id ? [f.source_id] : undefined,
    posted_after: f.posted_after ? new Date(f.posted_after).toISOString() : undefined,
    deadline_before: f.deadline_before ? new Date(f.deadline_before).toISOString() : undefined,
    sort: f.sort,
  }
}

function Toggle({ options, value, onChange, name }: { options: string[]; value: string[]; onChange: (v: string[]) => void; name: string }) {
  return (
    <div className="flex flex-wrap gap-1.5" role="group" aria-label={name}>
      {options.map((o) => {
        const active = value.includes(o)
        return (
          <button
            type="button"
            key={o}
            aria-pressed={active}
            onClick={() => onChange(active ? value.filter((v) => v !== o) : [...value, o])}
            className={`rounded-full border px-2.5 py-1 text-xs transition-colors ${active ? 'border-primary bg-primary text-primary-foreground' : 'hover:bg-accent'}`}
          >
            {label(o)}
          </button>
        )
      })}
    </div>
  )
}

export default function JobsPage() {
  const [params] = useSearchParams()
  const [filters, setFilters] = useState<Filters>({ ...EMPTY_FILTERS, q: params.get('q') ?? '' })
  const [draftQ, setDraftQ] = useState(filters.q)
  const [page, setPage] = useState(1)
  const [showFilters, setShowFilters] = useState(true)
  const [searchName, setSearchName] = useState('')
  const query = useMemo(() => ({ ...filtersToQuery(filters), page, page_size: 20 }), [filters, page])
  const jobs = useJobs(query)
  const saved = useSavedSearches()
  const saveSearch = useCreateSavedSearch()
  const deleteSearch = useDeleteSavedSearch()
  const sync = useSyncJobs()
  const { isAdmin } = useAuth()
  const sources = useSources(isAdmin)

  const update = (patch: Partial<Filters>) => {
    setFilters((f) => ({ ...f, ...patch }))
    setPage(1)
  }

  return (
    <div>
      <PageHeader
        title="Job Discovery"
        description="Jobs collected from many job sites, refreshed automatically. Duplicates across sites are merged."
        actions={
          <>
            <Button variant="outline" onClick={() => setShowFilters((s) => !s)} aria-expanded={showFilters}>
              <Filter /> Filters
            </Button>
            {isAdmin && (
              <Button onClick={() => sync.mutate(undefined)} loading={sync.isPending}>
                <RefreshCw /> Sync now
              </Button>
            )}
          </>
        }
      />
      <form
        className="mb-4 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          update({ q: draftQ.trim() })
        }}
      >
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input aria-label="Search jobs" placeholder="Search title, company, description…" className="pl-9" value={draftQ} onChange={(e) => setDraftQ(e.target.value)} />
        </div>
        <Button type="submit">Search</Button>
        <button
          type="button"
          aria-pressed={filters.in_bangladesh}
          title="Only jobs located in Bangladesh (Dhaka, Chattogram, Sylhet and other cities)"
          onClick={() => update({ in_bangladesh: !filters.in_bangladesh })}
          className={`shrink-0 rounded-md border px-3 text-sm transition-colors ${filters.in_bangladesh ? 'border-primary bg-primary text-primary-foreground' : 'hover:bg-accent'}`}
        >
          🇧🇩 Bangladesh only
        </button>
        <Select aria-label="Sort by" className="w-40" value={filters.sort} onChange={(e) => update({ sort: e.target.value })}>
          {SORTS.map((s) => (
            <option key={s} value={s}>
              Sort: {label(s)}
            </option>
          ))}
        </Select>
      </form>

      <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
        {showFilters && (
          <Card className="h-fit">
            <CardContent className="grid gap-4 pt-5">
              <Field label="Location" htmlFor="f-location">
                <Input id="f-location" placeholder="e.g. Dhaka" value={filters.location} onChange={(e) => update({ location: e.target.value })} />
              </Field>
              <Field label="Company" htmlFor="f-company">
                <Input id="f-company" value={filters.company} onChange={(e) => update({ company: e.target.value })} />
              </Field>
              <Field label="Work arrangement">
                <Toggle name="Work arrangement" options={REMOTE} value={filters.remote_type} onChange={(v) => update({ remote_type: v })} />
              </Field>
              <Field label="Employment type">
                <Toggle name="Employment type" options={EMPLOYMENT} value={filters.employment_type} onChange={(v) => update({ employment_type: v })} />
              </Field>
              <Field label="Experience level">
                <Toggle name="Experience level" options={LEVELS} value={filters.experience_level} onChange={(v) => update({ experience_level: v })} />
              </Field>
              <Field label="Required skills" htmlFor="f-skills" hint="Comma separated; all must match">
                <Input id="f-skills" placeholder="Python, Django" value={filters.skills} onChange={(e) => update({ skills: e.target.value })} />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Min salary" htmlFor="f-salary">
                  <Input id="f-salary" type="number" min={0} value={filters.salary_min} onChange={(e) => update({ salary_min: e.target.value })} />
                </Field>
                <Field label="Min score" htmlFor="f-score">
                  <Input id="f-score" type="number" min={0} max={100} value={filters.min_score} onChange={(e) => update({ min_score: e.target.value })} />
                </Field>
              </div>
              <Field label="Posted after" htmlFor="f-posted">
                <Input id="f-posted" type="date" value={filters.posted_after} onChange={(e) => update({ posted_after: e.target.value })} />
              </Field>
              <Field label="Deadline before" htmlFor="f-deadline">
                <Input id="f-deadline" type="date" value={filters.deadline_before} onChange={(e) => update({ deadline_before: e.target.value })} />
              </Field>
              {isAdmin && <Field label="Source" htmlFor="f-source">
                <Select id="f-source" value={filters.source_id} onChange={(e) => update({ source_id: e.target.value })}>
                  <option value="">All sources</option>
                  {sources.data?.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </Select>
              </Field>}
              <Button
                variant="ghost"
                onClick={() => {
                  setFilters(EMPTY_FILTERS)
                  setDraftQ('')
                  setPage(1)
                }}
              >
                <X /> Clear filters
              </Button>
              <div className="grid gap-2 border-t pt-4">
                <p className="text-sm font-medium">Saved searches</p>
                <div className="flex gap-2">
                  <Input aria-label="Saved search name" placeholder="Name this search" value={searchName} onChange={(e) => setSearchName(e.target.value)} />
                  <Button
                    size="icon"
                    variant="outline"
                    aria-label="Save search"
                    disabled={!searchName.trim()}
                    loading={saveSearch.isPending}
                    onClick={() => saveSearch.mutate({ name: searchName.trim(), filters: { ...filters } as unknown as Record<string, unknown> }, { onSuccess: () => setSearchName('') })}
                  >
                    <Save />
                  </Button>
                </div>
                {saved.data?.map((s) => (
                  <div key={s.id} className="flex items-center gap-1">
                    <button
                      type="button"
                      className="flex-1 truncate rounded-md px-2 py-1 text-left text-sm hover:bg-accent"
                      onClick={() => {
                        const f = { ...EMPTY_FILTERS, ...(s.filters as Partial<Filters>) }
                        setFilters(f)
                        setDraftQ(f.q)
                        setPage(1)
                      }}
                    >
                      {s.name}
                    </button>
                    <Button size="icon" variant="ghost" aria-label={`Delete saved search ${s.name}`} onClick={() => deleteSearch.mutate(s.id)}>
                      <Trash2 />
                    </Button>
                  </div>
                ))}
                {!saved.data?.length && <p className="text-xs text-muted-foreground">No saved searches yet.</p>}
              </div>
            </CardContent>
          </Card>
        )}

        <section className="grid content-start gap-3" aria-label="Job results">
          <nav aria-label="Search other job sites" className="grid gap-2 rounded-lg border bg-card px-3 py-2 text-sm">
            <p className="text-muted-foreground">
              Some Bangladesh sites (Bdjobs, Bangladesh Bank, Teletalk) don't allow other apps to copy their jobs, so search{filters.q ? ` "${filters.q}"` : ''} there directly:
            </p>
            {quickLinkGroups(filters.q).map((g) => (
              <div key={g.title} className="flex flex-wrap items-center gap-2">
                <span className="w-full text-xs font-medium sm:w-40">{g.title}</span>
                {g.links.map((l) => (
                  <a
                    key={l.name}
                    href={l.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    title={l.note}
                    className="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs hover:bg-accent"
                  >
                    {l.name} <ExternalLink className="size-3" aria-hidden="true" />
                  </a>
                ))}
              </div>
            ))}
            <p className="text-xs text-muted-foreground">
              Looking for a specific employer? The <Link to="/companies" className="font-medium text-primary underline">Company Directory</Link> lists
              BD software companies, banks and telecoms with their careers pages.
            </p>
          </nav>
          {jobs.isLoading ? (
            <LoadingState rows={5} label="Loading jobs" />
          ) : jobs.isError ? (
            <ErrorState error={jobs.error} onRetry={() => jobs.refetch()} />
          ) : !jobs.data?.items.length ? (
            <EmptyState
              title="No jobs match these filters"
              description="Try clearing filters, or sync your sources to fetch new postings."
              action={<Button onClick={() => sync.mutate(undefined)}>Sync now</Button>}
            />
          ) : (
            <>
              {jobs.data.items.map((job) => (
                <JobCard key={job.id} job={job} />
              ))}
              <Pagination page={jobs.data.page} pages={jobs.data.pages} total={jobs.data.total} onPage={setPage} />
            </>
          )}
        </section>
      </div>
    </div>
  )
}
