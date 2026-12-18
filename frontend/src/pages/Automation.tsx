import { Calculator, Play, Plus, RefreshCw, Search } from 'lucide-react'
import { useState } from 'react'

import { PageHeader } from '@/components/common'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { Input, Select, Textarea } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/states'
import { Table, TBody, TD, TH, THead, TR } from '@/components/ui/table'
import { API_BASE } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useAutomationRuns, useCreateSource, useRunAutomation, useSettings, useSourceCatalog, useSources, useSyncJobs, useSyncRuns, useUpdateSettings, useUpdateSource } from '@/lib/queries'
import { formatDate, label, relativeTime } from '@/lib/utils'

const LEVELS = [
  { level: 1, title: 'Discover & match', text: 'Fetch jobs, score them and save jobs above your auto-save threshold.' },
  { level: 2, title: '+ Prepare documents', text: 'Also generate tailored resumes, cover letters and answers as drafts for review.' },
  { level: 3, title: '+ Autofill (manual start)', text: 'Autofill supported forms per application once you approve documents. Requires ENABLE_BROWSER_AUTOMATION.' },
  { level: 4, title: '+ Approved submission', text: 'Submission is only ever done per application after your explicit confirmation.' },
]

function AddSourceDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const catalog = useSourceCatalog()
  const create = useCreateSource()
  const [name, setName] = useState('')
  const [type, setType] = useState('greenhouse')
  const [config, setConfig] = useState('{\n  "board_token": ""\n}')
  const [error, setError] = useState('')
  const applyPreset = (i: number) => {
    const p = catalog.data?.presets[i]
    if (!p) return
    setName(p.name)
    setType(p.source_type)
    setConfig(JSON.stringify(p.config, null, 2))
  }
  const submit = () => {
    let parsed: Record<string, unknown>
    try {
      parsed = JSON.parse(config)
    } catch {
      setError('Configuration must be valid JSON')
      return
    }
    setError('')
    create.mutate({ name, source_type: type, config: parsed, enabled: true }, { onSuccess: () => onOpenChange(false) })
  }
  const adapter = catalog.data?.adapters.find((a) => a.type === type)
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title="Add job source" description="Only official APIs, public feeds and pages whose robots.txt allows access are supported." className="max-w-2xl">
        <div className="grid gap-4">
          <Field label="Start from a preset" htmlFor="s-preset">
            <Select id="s-preset" defaultValue="" onChange={(e) => e.target.value !== '' && applyPreset(Number(e.target.value))}>
              <option value="">Choose a preset…</option>
              {catalog.data?.presets.map((p, i) => <option key={p.name} value={i}>{p.name}</option>)}
            </Select>
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Name" htmlFor="s-name"><Input id="s-name" value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Type" htmlFor="s-type">
              <Select id="s-type" value={type} onChange={(e) => setType(e.target.value)}>
                {catalog.data?.adapters.map((a) => <option key={a.type} value={a.type}>{label(a.type)}</option>)}
              </Select>
            </Field>
          </div>
          {adapter && <p className="text-xs text-muted-foreground">{adapter.description}</p>}
          <Field label="Configuration (JSON)" htmlFor="s-config" error={error || undefined} hint={adapter ? `Fields: ${Object.keys((adapter.config_schema.properties as object) ?? {}).join(', ')}` : undefined}>
            <Textarea id="s-config" rows={8} className="font-mono text-xs" value={config} onChange={(e) => setConfig(e.target.value)} />
          </Field>
          <Button onClick={submit} loading={create.isPending} disabled={!name.trim()}>Add source</Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

export default function AutomationPage() {
  const settings = useSettings()
  const updateSettings = useUpdateSettings()
  const run = useRunAutomation()
  const updateSource = useUpdateSource()
  const sync = useSyncJobs()
  const { isAdmin } = useAuth()
  const sources = useSources(isAdmin)
  const syncRuns = useSyncRuns(isAdmin)
  const runs = useAutomationRuns()
  const [adding, setAdding] = useState(false)
  const [expanded, setExpanded] = useState<string | null>(null)
  const level = settings.data?.automation_level ?? 1

  return (
    // minmax(0,1fr) lets the column shrink to the screen; a plain grid column grows to fit
    // long unbroken text (run errors, tables) and pushes the whole page off the right edge.
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <PageHeader
        title="Automation Center"
        description={isAdmin ? `Scheduled discovery runs every ${String(settings.data?.runtime.job_sync_interval_hours ?? 6)} hours${settings.data?.runtime.scheduler_enabled === false ? ' (scheduler disabled)' : ''}, or when the external cron calls the API.` : 'Score the shared job catalog against your profile, save strong matches and prepare drafts. Sources are managed by the site admin.'}
        actions={
          <>
            {isAdmin && <Button variant="outline" onClick={() => run.mutate({ action: 'discover' })} disabled={run.isPending} loading={run.isPending && run.variables?.action === 'discover'}><Search /> Discover</Button>}
            <Button variant="outline" onClick={() => run.mutate({ action: 'match' })} disabled={run.isPending} loading={run.isPending && run.variables?.action === 'match'}><Calculator /> Match</Button>
            <Button onClick={() => run.mutate({ action: 'execute', level })} disabled={run.isPending} loading={run.isPending && run.variables?.action === 'execute'}><Play /> Run pipeline (level {level})</Button>
          </>
        }
      />
      <Card>
        <CardHeader>
          <CardTitle>Automation level</CardTitle>
          <CardDescription>Higher levels never submit on their own. Submissions always need your confirmation per application.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {LEVELS.map((l) => (
            <button
              type="button"
              key={l.level}
              aria-pressed={level === l.level}
              onClick={() => updateSettings.mutate({ automation_level: l.level })}
              className={`rounded-lg border p-3 text-left text-sm transition-colors ${level === l.level ? 'border-primary bg-accent' : 'hover:bg-accent/50'}`}
            >
              <p className="font-medium">Level {l.level}: {l.title}</p>
              <p className="mt-1 text-xs text-muted-foreground">{l.text}</p>
            </button>
          ))}
        </CardContent>
      </Card>

      {isAdmin && <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <CardTitle>Job sources</CardTitle>
            <CardDescription>LinkedIn and Indeed are intentionally not supported (their terms prohibit automated access).</CardDescription>
          </div>
          {isAdmin && <Button size="sm" onClick={() => setAdding(true)}><Plus /> Add source</Button>}
        </CardHeader>
        <CardContent>
          {sources.isLoading ? <LoadingState /> : sources.isError ? <ErrorState error={sources.error} /> : !sources.data?.length ? (
            <EmptyState title="No sources" description="Add a Greenhouse, Lever, Ashby, RSS or JSON career API source." />
          ) : (
            <Table>
              <THead><TR><TH>Name</TH><TH>Type</TH><TH>Open jobs</TH><TH>Last sync</TH><TH>Enabled</TH><TH className="text-right">Sync</TH></TR></THead>
              <TBody>
                {sources.data.map((s) => (
                  <TR key={s.id}>
                    <TD className="font-medium">{s.name}</TD>
                    <TD>{label(s.source_type)}</TD>
                    <TD className="tabular-nums">{s.job_count}</TD>
                    <TD>{s.last_synced_at ? <span>{relativeTime(s.last_synced_at)} <Badge className={s.last_sync_status === 'failed' ? 'bg-rose-500/15 text-rose-700' : ''}>{s.last_sync_status}</Badge></span> : 'never'}</TD>
                    <TD>
                      {isAdmin ? (
                        <input type="checkbox" aria-label={`Enable ${s.name}`} checked={s.enabled} onChange={(e) => updateSource.mutate({ id: s.id, enabled: e.target.checked })} className="size-4 accent-[var(--primary)]" />
                      ) : s.enabled ? 'yes' : 'no'}
                    </TD>
                    <TD className="text-right">
                      {isAdmin && <Button size="sm" variant="outline" onClick={() => sync.mutate([s.id])} loading={sync.isPending && sync.variables?.[0] === s.id}><RefreshCw /> Sync</Button>}
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>}

      {isAdmin && <Card>
        <CardHeader><CardTitle>Synchronization log</CardTitle></CardHeader>
        <CardContent>
          {!syncRuns.data?.length ? <EmptyState title="No syncs yet" /> : (
            <Table>
              <THead><TR><TH>Started</TH><TH>Source</TH><TH>Status</TH><TH>Fetched</TH><TH>New</TH><TH>Updated</TH><TH>Duplicates</TH><TH>Errors</TH></TR></THead>
              <TBody>
                {syncRuns.data.map((r) => (
                  <TR key={r.id} title={r.error_message}>
                    <TD>{formatDate(r.started_at, true)}</TD><TD>{r.source_name}</TD>
                    <TD><Badge className={r.status === 'failed' ? 'bg-rose-500/15 text-rose-700 dark:text-rose-300' : r.status === 'success' ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' : ''}>{r.status}</Badge></TD>
                    <TD>{r.fetched_count}</TD><TD>{r.created_count}</TD><TD>{r.updated_count}</TD><TD>{r.duplicate_count}</TD>
                    <TD className="max-w-xs truncate text-xs text-muted-foreground">{r.error_message || '—'}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>}

      <Card>
        <CardHeader><CardTitle>Automation runs</CardTitle><CardDescription>Execution log for discovery, matching, preparation, autofill and submission.</CardDescription></CardHeader>
        <CardContent>
          {!runs.data?.length ? <EmptyState title="No automation runs yet" /> : (
            <ul className="divide-y">
              {runs.data.map((r) => (
                <li key={r.id} className="py-2 text-sm">
                  <button type="button" className="grid w-full grid-cols-[auto_minmax(0,1fr)] items-center gap-x-3 gap-y-1 text-left sm:flex" onClick={() => setExpanded(expanded === r.id ? null : r.id)} aria-expanded={expanded === r.id}>
                    <Badge className="w-fit shrink-0">{label(r.kind)}</Badge>
                    <span className={`shrink-0 ${r.status === 'success' ? 'text-emerald-600 dark:text-emerald-400' : r.status === 'failed' ? 'text-destructive' : 'text-amber-600'}`}>{label(r.status)}</span>
                    {isAdmin && r.error_message && <span className="col-span-2 min-w-0 truncate text-muted-foreground sm:flex-1">{r.error_message}</span>}
                    <span className="col-span-2 text-xs text-muted-foreground sm:ml-auto sm:shrink-0">{formatDate(r.started_at, true)}</span>
                  </button>
                  {expanded === r.id && (
                    <div className="mt-2 grid gap-2 rounded-md bg-muted p-3 text-xs">
                      {r.error_message && <p className="whitespace-pre-wrap break-words text-destructive">{r.error_message}</p>}
                      {r.log.map((entry, i) => <p key={i} className="break-words">{String(entry.msg)}{entry.error && entry.error !== r.error_message ? `: ${String(entry.error)}` : ''}</p>)}
                      {r.evidence_path && <a className="text-primary hover:underline" href={`${API_BASE}/automation/runs/${r.id}/evidence`} target="_blank" rel="noreferrer">View evidence screenshot</a>}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      {isAdmin && <AddSourceDialog open={adding} onOpenChange={setAdding} />}
    </div>
  )
}
