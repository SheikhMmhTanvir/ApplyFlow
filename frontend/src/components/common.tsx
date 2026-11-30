import { ChevronLeft, ChevronRight } from 'lucide-react'
import type * as React from 'react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Select } from '@/components/ui/input'
import type { Application, ApplicationStatus } from '@/lib/types'
import { cn, label, scoreTone, STATUS_COLORS } from '@/lib/utils'

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function ScoreBadge({ score, className }: { score: number | null | undefined; className?: string }) {
  return (
    <span className={cn('inline-flex min-w-12 justify-center rounded-md px-2 py-1 text-sm font-semibold tabular-nums', scoreTone(score), className)} title="Match score (0-100)">
      {score == null ? 'n/a' : Math.round(score)}
    </span>
  )
}

export function StatusBadge({ status }: { status: ApplicationStatus }) {
  return <Badge className={STATUS_COLORS[status]}>{label(status)}</Badge>
}

export function StatCard({ label: title, value, hint, icon }: { label: string; value: React.ReactNode; hint?: string; icon?: React.ReactNode }) {
  return (
    <div className="rounded-xl border bg-card p-4 shadow-sm">
      <div className="flex items-center justify-between text-sm text-muted-foreground">
        <span>{title}</span>
        {icon}
      </div>
      <div className="mt-2 text-2xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-1 text-xs text-muted-foreground">{hint}</div>}
    </div>
  )
}

export function Pagination({ page, pages, total, onPage }: { page: number; pages: number; total: number; onPage: (p: number) => void }) {
  if (pages <= 1) return <p className="text-sm text-muted-foreground">{total} result(s)</p>
  return (
    <div className="flex items-center justify-between gap-2">
      <p className="text-sm text-muted-foreground">
        {total} results · page {page} of {pages}
      </p>
      <div className="flex gap-2">
        <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page">
          <ChevronLeft /> Prev
        </Button>
        <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page">
          Next <ChevronRight />
        </Button>
      </div>
    </div>
  )
}

export function ApplicationPicker({ applications, value, onChange }: { applications: Application[]; value: string; onChange: (id: string) => void }) {
  return (
    <Select aria-label="Select application" value={value} onChange={(e) => onChange(e.target.value)} className="max-w-xl">
      <option value="">Select a saved job…</option>
      {applications.map((a) => (
        <option key={a.id} value={a.id}>
          {a.job_title} — {a.company} ({label(a.status)})
        </option>
      ))}
    </Select>
  )
}

export function SkillChips({ skills, tone = 'neutral' }: { skills: string[]; tone?: 'neutral' | 'good' | 'bad' }) {
  if (!skills.length) return <span className="text-sm text-muted-foreground">None</span>
  const cls = tone === 'good' ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' : tone === 'bad' ? 'bg-rose-500/15 text-rose-700 dark:text-rose-300' : ''
  return (
    <div className="flex flex-wrap gap-1.5">
      {skills.map((s) => (
        <Badge key={s} className={cls}>
          {s}
        </Badge>
      ))}
    </div>
  )
}
