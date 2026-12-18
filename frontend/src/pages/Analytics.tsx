import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { PageHeader, StatCard } from '@/components/common'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Select } from '@/components/ui/input'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/states'
import { Table, TBody, TD, TH, THead, TR } from '@/components/ui/table'
import { useAuth } from '@/lib/auth'
import { useActivity, useSourceStats, useSummary } from '@/lib/queries'
import { label, STATUS_ORDER } from '@/lib/utils'

const pct = (v: number | null) => (v == null ? '—' : `${v}%`)
const axis = { stroke: 'var(--muted-foreground)', fontSize: 12 }
const tooltipStyle = { background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 8, color: 'var(--foreground)' }

export default function AnalyticsPage() {
  const [weeks, setWeeks] = useState(12)
  const summary = useSummary()
  const activity = useActivity(weeks)
  const { isAdmin } = useAuth()
  const sources = useSourceStats(isAdmin)

  if (summary.isLoading) return <LoadingState rows={6} label="Loading analytics" />
  if (summary.isError || !summary.data) return <ErrorState error={summary.error} onRetry={() => summary.refetch()} />
  const s = summary.data
  const statusData = STATUS_ORDER.map((st) => ({ status: label(st), count: s.by_status[st] ?? 0 }))
  const hasActivity = activity.data?.some((w) => w.created || w.applied || w.interviews || w.discovered)

  return (
    <div className="grid gap-6">
      <PageHeader title="Analytics" description="Computed directly from your database. Rates are blank until there is data to calculate them from." />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
        <StatCard label="Jobs discovered" value={s.total_jobs_discovered} hint={`${s.duplicates_prevented} duplicates merged`} />
        <StatCard label="Matching profile" value={s.jobs_matching_profile} hint={`score ≥ ${s.match_threshold}`} />
        <StatCard label="Jobs saved" value={s.jobs_saved} />
        <StatCard label="Prepared" value={s.applications_prepared} hint="with generated documents" />
        <StatCard label="Submitted" value={s.applications_submitted} />
        <StatCard label="Avg. match score" value={s.average_match_score ?? '—'} />
        <StatCard label="Interviews" value={s.interviews} />
        <StatCard label="Offers" value={s.offers} />
        <StatCard label="Rejections" value={s.rejections} />
        <StatCard label="Response rate" value={pct(s.response_rate)} hint="responses ÷ submitted" />
        <StatCard label="Interview conversion" value={pct(s.interview_conversion_rate)} hint="interviews ÷ submitted" />
        <StatCard label="Open jobs" value={s.open_jobs} />
      </div>

      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <div>
            <CardTitle>Weekly activity</CardTitle>
            <CardDescription>Applications created and submitted, interviews and newly discovered jobs per week</CardDescription>
          </div>
          <Select aria-label="Time range" className="w-36" value={weeks} onChange={(e) => setWeeks(Number(e.target.value))}>
            <option value={4}>4 weeks</option>
            <option value={12}>12 weeks</option>
            <option value={26}>26 weeks</option>
          </Select>
        </CardHeader>
        <CardContent className="h-72">
          {!hasActivity ? (
            <EmptyState title="No activity in this period" />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={activity.data} margin={{ left: -20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis dataKey="week_start" {...axis} tickFormatter={(v: string) => v.slice(5)} />
                <YAxis allowDecimals={false} {...axis} />
                <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'var(--muted)' }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="created" name="Saved" fill="#94a3b8" radius={[3, 3, 0, 0]} />
                <Bar dataKey="applied" name="Applied" fill="#6366f1" radius={[3, 3, 0, 0]} />
                <Bar dataKey="interviews" name="Interviews" fill="#10b981" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Applications by status</CardTitle></CardHeader>
          <CardContent className="h-72">
            {!s.applications_total ? <EmptyState title="No applications yet" /> : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={statusData} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} {...axis} />
                  <YAxis type="category" dataKey="status" width={100} {...axis} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'var(--muted)' }} />
                  <Bar dataKey="count" name="Applications" fill="#6366f1" radius={[0, 3, 3, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
        {isAdmin && <Card>
          <CardHeader><CardTitle>Jobs by source</CardTitle></CardHeader>
          <CardContent>
            {!sources.data?.length ? <EmptyState title="No sources" /> : (
              <Table>
                <THead><TR><TH>Source</TH><TH>Jobs</TH><TH>Open</TH><TH>Duplicates</TH><TH>Applications</TH></TR></THead>
                <TBody>
                  {sources.data.map((r) => (
                    <TR key={r.source_id}>
                      <TD><span className="font-medium">{r.source}</span> <span className="text-xs text-muted-foreground">{label(r.type)}</span></TD>
                      <TD className="tabular-nums">{r.jobs}</TD><TD className="tabular-nums">{r.open_jobs}</TD>
                      <TD className="tabular-nums">{r.duplicates}</TD><TD className="tabular-nums">{r.applications}</TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            )}
          </CardContent>
        </Card>}
      </div>
    </div>
  )
}
