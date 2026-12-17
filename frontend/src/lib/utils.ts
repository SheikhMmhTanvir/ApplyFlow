import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

import type { ApplicationStatus, Job } from './types'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function formatDate(value: string | null | undefined, withTime = false): string {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString(undefined, withTime ? { dateStyle: 'medium', timeStyle: 'short' } : { dateStyle: 'medium' })
}

export function relativeTime(value: string | null | undefined): string {
  if (!value) return '—'
  const diff = new Date(value).getTime() - Date.now()
  const abs = Math.abs(diff)
  const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })
  const units: [Intl.RelativeTimeFormatUnit, number][] = [
    ['day', 86_400_000],
    ['hour', 3_600_000],
    ['minute', 60_000],
  ]
  for (const [unit, ms] of units) if (abs >= ms) return rtf.format(Math.round(diff / ms), unit)
  return 'just now'
}

export function formatSalary(job: Pick<Job, 'salary_min' | 'salary_max' | 'salary_currency' | 'salary_period'>): string | null {
  if (job.salary_min == null && job.salary_max == null) return null
  const fmt = (n: number) => n.toLocaleString()
  const range = job.salary_max && job.salary_min !== job.salary_max ? `${fmt(job.salary_min ?? 0)}–${fmt(job.salary_max)}` : fmt(job.salary_min ?? job.salary_max ?? 0)
  return `${job.salary_currency} ${range}${job.salary_period ? ` / ${job.salary_period}` : ''}`.trim()
}

// Names that plain title-casing gets wrong (job board brands and acronyms).
const LABELS: Record<string, string> = {
  smartrecruiters: 'SmartRecruiters',
  rss: 'RSS',
  json_api: 'JSON API',
  ai: 'AI',
}
export const label = (value: string) => LABELS[value] ?? value.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())

/** Statuses before submission: only these can be unsaved / removed from the tracker. */
export const PRE_SUBMISSION: ApplicationStatus[] = ['saved', 'interested', 'preparing', 'ready_to_apply']
export const canRemoveApplication = (status: ApplicationStatus | null | undefined, appliedAt?: string | null) =>
  !!status && !appliedAt && PRE_SUBMISSION.includes(status)

export const STATUS_ORDER: ApplicationStatus[] = [
  'saved',
  'interested',
  'preparing',
  'ready_to_apply',
  'applied',
  'assessment',
  'interview',
  'offer',
  'rejected',
  'withdrawn',
]

export const STATUS_COLORS: Record<ApplicationStatus, string> = {
  saved: 'bg-slate-500/15 text-slate-700 dark:text-slate-300',
  interested: 'bg-sky-500/15 text-sky-700 dark:text-sky-300',
  preparing: 'bg-amber-500/15 text-amber-700 dark:text-amber-300',
  ready_to_apply: 'bg-violet-500/15 text-violet-700 dark:text-violet-300',
  applied: 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300',
  assessment: 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300',
  interview: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
  offer: 'bg-green-600/20 text-green-700 dark:text-green-300',
  rejected: 'bg-rose-500/15 text-rose-700 dark:text-rose-300',
  withdrawn: 'bg-zinc-500/15 text-zinc-600 dark:text-zinc-400',
}

export function scoreTone(score: number | null | undefined): string {
  if (score == null) return 'bg-muted text-muted-foreground'
  if (score >= 75) return 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
  if (score >= 55) return 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
  return 'bg-rose-500/15 text-rose-700 dark:text-rose-300'
}

export function toLocalInput(value: string | null | undefined): string {
  if (!value) return ''
  const d = new Date(value)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function fromLocalInput(value: string): string | null {
  return value ? new Date(value).toISOString() : null
}

export const splitList = (value: string) =>
  value
    .split(/[,\n]/)
    .map((s) => s.trim())
    .filter(Boolean)
