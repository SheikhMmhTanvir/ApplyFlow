import { BellRing, CheckCheck, Circle, CircleCheck } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { PageHeader, Pagination } from '@/components/common'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/states'
import { useMarkAllRead, useMarkRead, useNotifications, useProcessReminders, useReminders } from '@/lib/queries'
import { formatDate, label, relativeTime } from '@/lib/utils'

export default function NotificationsPage() {
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [page, setPage] = useState(1)
  const list = useNotifications({ unread_only: unreadOnly, page, page_size: 20 })
  const reminders = useReminders()
  const markRead = useMarkRead()
  const markAll = useMarkAllRead()
  const process = useProcessReminders()

  return (
    <div className="grid gap-6">
      <PageHeader
        title="Notifications"
        description="New matches, deadlines, interviews, follow-ups and automation failures. Email delivery is optional (SMTP)."
        actions={
          <>
            <Button variant="outline" onClick={() => setUnreadOnly((u) => !u)} aria-pressed={unreadOnly}>{unreadOnly ? 'Show all' : 'Unread only'}</Button>
            <Button variant="outline" onClick={() => process.mutate()} loading={process.isPending}><BellRing /> Check reminders now</Button>
            <Button onClick={() => markAll.mutate()} loading={markAll.isPending} disabled={!list.data?.unread}><CheckCheck /> Mark all read</Button>
          </>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="grid content-start gap-2">
          {list.isLoading ? <LoadingState rows={5} /> : list.isError ? <ErrorState error={list.error} onRetry={() => list.refetch()} /> : !list.data?.items.length ? (
            <EmptyState title={unreadOnly ? 'No unread notifications' : 'No notifications yet'} />
          ) : (
            <>
              {list.data.items.map((n) => (
                <div key={n.id} className={`flex gap-3 rounded-xl border bg-card p-3 ${n.read_at ? 'opacity-70' : ''}`}>
                  <button type="button" aria-label={n.read_at ? 'Mark as unread' : 'Mark as read'} onClick={() => markRead.mutate({ id: n.id, read: !n.read_at })} className="mt-0.5 text-primary">
                    {n.read_at ? <CircleCheck className="size-4" /> : <Circle className="size-4 fill-primary" />}
                  </button>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge>{label(n.kind)}</Badge>
                      {n.link ? <Link to={n.link} className="font-medium hover:underline">{n.title}</Link> : <span className="font-medium">{n.title}</span>}
                    </div>
                    {n.body && <p className="mt-1 text-sm text-muted-foreground">{n.body}</p>}
                    <p className="mt-1 text-xs text-muted-foreground">{formatDate(n.created_at, true)}</p>
                  </div>
                </div>
              ))}
              <Pagination page={list.data.page} pages={list.data.pages} total={list.data.total} onPage={setPage} />
            </>
          )}
        </div>
        <Card className="h-fit">
          <CardHeader><CardTitle>Upcoming reminders</CardTitle></CardHeader>
          <CardContent>
            {!reminders.data?.length ? <p className="text-sm text-muted-foreground">No pending reminders.</p> : (
              <ul className="grid gap-2 text-sm">
                {reminders.data.map((r) => (
                  <li key={r.id} className="rounded-md border p-2">
                    <Badge>{label(r.kind)}</Badge>
                    <p className="mt-1">{r.message}</p>
                    <p className="text-xs text-muted-foreground">Notify {relativeTime(r.due_at)}</p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
