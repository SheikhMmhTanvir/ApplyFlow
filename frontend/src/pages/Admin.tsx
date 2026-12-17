import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { RefreshCw, Upload, Users } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'

import { PageHeader, Pagination, StatCard } from '@/components/common'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Textarea } from '@/components/ui/input'
import { ErrorState, LoadingState } from '@/components/ui/states'
import { Table, TBody, TD, TH, THead, TR } from '@/components/ui/table'
import { api, errorMessage } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import type { Page } from '@/lib/types'
import { relativeTime } from '@/lib/utils'

interface AdminStats {
  users: number
  verified_users: number
  active_users_7d: number
  new_users_7d: number
  disabled_users: number
  jobs_active: number
  sources: number
  sources_enabled: number
  applications: number
  resumes: number
  ai_requests_today: number
  last_sync_at: string | null
}

export interface AdminUserRow {
  id: string
  email: string
  is_admin: boolean
  is_active: boolean
  email_verified: boolean
  created_at: string | null
  last_login_at: string | null
  ai_daily_limit: number
  ai_limit_is_custom: boolean
  ai_used_today: number
}

interface ImportResult {
  created: number
  skipped_existing: string[]
  invalid: { name: string; error: string }[]
}

export default function AdminPage() {
  const qc = useQueryClient()
  const { user: me } = useAuth()
  const [q, setQ] = useState('')
  const [pageNo, setPageNo] = useState(1)
  const [importText, setImportText] = useState('')
  const stats = useQuery({ queryKey: ['admin', 'stats'], queryFn: () => api.get<AdminStats>('/admin/stats') })
  const users = useQuery({ queryKey: ['admin', 'users', q, pageNo], queryFn: () => api.get<Page<AdminUserRow>>('/admin/users', { q, page: pageNo, page_size: 20 }) })
  const updateUser = useMutation({
    mutationFn: ({ id, ...body }: { id: string; is_active?: boolean; is_admin?: boolean; ai_daily_limit?: number | null; reset_ai_limit?: boolean }) =>
      api.patch<AdminUserRow>(`/admin/users/${id}`, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['admin'] })
      toast.success('User updated')
    },
    onError: (e) => toast.error(errorMessage(e)),
  })
  const sync = useMutation({
    mutationFn: () => api.post<{ results: { status: string; created?: number }[] }>('/admin/sync'),
    onSuccess: (r) => {
      qc.invalidateQueries()
      const created = r.results.reduce((n, x) => n + (x.created ?? 0), 0)
      const failed = r.results.filter((x) => x.status === 'failed').length
      toast.success(`Synced ${r.results.length} source(s): ${created} new job(s)${failed ? `, ${failed} failed` : ''}`)
    },
    onError: (e) => toast.error(errorMessage(e)),
  })
  const importSources = useMutation({
    mutationFn: (sources: unknown[]) => api.post<ImportResult>('/admin/sources/import', { sources }),
    onSuccess: (r) => {
      qc.invalidateQueries()
      toast.success(`Added ${r.created} source(s); ${r.skipped_existing.length} already existed; ${r.invalid.length} invalid`)
      if (r.invalid.length) toast.error(r.invalid.slice(0, 3).map((i) => `${i.name}: ${i.error}`).join('\n'))
    },
    onError: (e) => toast.error(errorMessage(e)),
  })

  const runImport = () => {
    try {
      const parsed: unknown = JSON.parse(importText)
      const list = Array.isArray(parsed) ? parsed : (parsed as { sources?: unknown[] }).sources
      if (!Array.isArray(list)) throw new Error('Expected a JSON list of sources')
      importSources.mutate(list)
    } catch (e) {
      toast.error(`Could not read the JSON: ${errorMessage(e)}`)
    }
  }

  const s = stats.data
  return (
    <div className="grid gap-6">
      <PageHeader
        title="Admin"
        description="Users, usage limits and the shared job catalog. Job sources are managed in the Automation Center."
        actions={
          <>
            <Button variant="outline" asChild><Link to="/automation">Manage sources</Link></Button>
            <Button onClick={() => sync.mutate()} loading={sync.isPending}><RefreshCw /> Sync all sources now</Button>
          </>
        }
      />
      {stats.isLoading ? <LoadingState rows={2} /> : stats.isError || !s ? <ErrorState error={stats.error} onRetry={() => stats.refetch()} /> : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Users" value={s.users} hint={`${s.verified_users} confirmed · ${s.new_users_7d} new this week`} icon={<Users />} />
          <StatCard label="Active (7 days)" value={s.active_users_7d} hint={`${s.disabled_users} disabled`} />
          <StatCard label="Open jobs" value={s.jobs_active} hint={`${s.sources_enabled} of ${s.sources} sources enabled · last sync ${s.last_sync_at ? relativeTime(s.last_sync_at) : 'never'}`} />
          <StatCard label="AI requests today" value={s.ai_requests_today} hint={`${s.applications} applications · ${s.resumes} CVs stored`} />
        </div>
      )}

      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Users</CardTitle>
            <CardDescription>Set a custom daily AI limit (0 = unlimited), disable abusive accounts or add admins.</CardDescription>
          </div>
          <Input aria-label="Search users by email" placeholder="Search email" className="max-w-xs" value={q} onChange={(e) => { setQ(e.target.value); setPageNo(1) }} />
        </CardHeader>
        <CardContent>
          {users.isLoading ? <LoadingState /> : users.isError || !users.data ? <ErrorState error={users.error} /> : (
            <>
              <Table>
                <THead><TR><TH>Email</TH><TH>Joined</TH><TH>Last sign-in</TH><TH>AI today</TH><TH>AI limit</TH><TH>Role</TH><TH className="text-right">Actions</TH></TR></THead>
                <TBody>
                  {users.data.items.map((u) => (
                    <UserRow key={u.id} user={u} isMe={u.id === me?.id} busy={updateUser.isPending} onUpdate={(body) => updateUser.mutate({ id: u.id, ...body })} />
                  ))}
                </TBody>
              </Table>
              <Pagination page={users.data.page} pages={users.data.pages} total={users.data.total} onPage={setPageNo} />
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><Upload className="size-4" /> Import job sources</CardTitle>
          <CardDescription>Paste a JSON list like applyflow-sources.json: [{'{'}"name", "source_type", "config"{'}'}]. Names that already exist are skipped and invalid configs are reported.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3">
          <input
            type="file"
            accept="application/json,.json"
            aria-label="Choose a JSON file"
            onChange={async (e) => { const f = e.target.files?.[0]; if (f) setImportText(await f.text()) }}
            className="text-sm"
          />
          <Textarea aria-label="Sources JSON" rows={6} value={importText} onChange={(e) => setImportText(e.target.value)} placeholder='[{"name": "Acme", "source_type": "greenhouse", "config": {"board_token": "acme"}}]' />
          <div><Button onClick={runImport} disabled={!importText.trim()} loading={importSources.isPending}>Import sources</Button></div>
        </CardContent>
      </Card>
    </div>
  )
}

function UserRow({ user: u, isMe, busy, onUpdate }: { user: AdminUserRow; isMe: boolean; busy: boolean; onUpdate: (body: { is_active?: boolean; is_admin?: boolean; ai_daily_limit?: number | null; reset_ai_limit?: boolean }) => void }) {
  const [limit, setLimit] = useState(String(u.ai_daily_limit))
  return (
    <TR className={u.is_active ? '' : 'opacity-60'}>
      <TD>
        <div className="font-medium">{u.email}</div>
        <div className="flex gap-1">
          {!u.email_verified && <Badge>unconfirmed</Badge>}
          {!u.is_active && <Badge className="bg-rose-500/15 text-rose-700">disabled</Badge>}
        </div>
      </TD>
      <TD>{u.created_at ? relativeTime(u.created_at) : '—'}</TD>
      <TD>{u.last_login_at ? relativeTime(u.last_login_at) : '—'}</TD>
      <TD>{u.ai_used_today}</TD>
      <TD>
        <div className="flex items-center gap-1">
          <Input aria-label={`AI limit for ${u.email}`} type="number" min={0} className="h-8 w-20" value={limit} onChange={(e) => setLimit(e.target.value)} />
          <Button size="sm" variant="outline" disabled={busy || limit === String(u.ai_daily_limit)} onClick={() => onUpdate({ ai_daily_limit: Number(limit) })}>Set</Button>
          {u.ai_limit_is_custom && <Button size="sm" variant="ghost" disabled={busy} onClick={() => onUpdate({ reset_ai_limit: true })}>Default</Button>}
        </div>
      </TD>
      <TD>{u.is_admin ? <Badge>admin</Badge> : 'user'}</TD>
      <TD className="text-right">
        {!isMe && (
          <div className="flex justify-end gap-1">
            <Button size="sm" variant="outline" disabled={busy} onClick={() => onUpdate({ is_admin: !u.is_admin })}>{u.is_admin ? 'Remove admin' : 'Make admin'}</Button>
            <Button size="sm" variant={u.is_active ? 'destructive' : 'outline'} disabled={busy} onClick={() => onUpdate({ is_active: !u.is_active })}>{u.is_active ? 'Disable' : 'Enable'}</Button>
          </div>
        )}
      </TD>
    </TR>
  )
}
