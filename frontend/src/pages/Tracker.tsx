import { Bot, ExternalLink, FileText, Mail, MessageSquareText, Search, Send, Sparkles } from 'lucide-react'
import { useEffect, useMemo, useState, type DragEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'

import { PageHeader, ScoreBadge, StatusBadge } from '@/components/common'
import { RemoveApplicationButton } from '@/components/RemoveApplicationButton'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog, Dialog, DialogContent } from '@/components/ui/dialog'
import { Input, Select, Textarea } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/states'
import { API_BASE, ApiError, errorMessage } from '@/lib/api'
import { useApplication, useApplications, useAutofill, usePrepareApplication, useSubmitApplication, useUpdateApplication } from '@/lib/queries'
import type { Application, ApplicationStatus } from '@/lib/types'
import { canRemoveApplication, formatDate, fromLocalInput, label, PRE_SUBMISSION, relativeTime, STATUS_ORDER, toLocalInput } from '@/lib/utils'

function ApplicationDialog({ id, onClose }: { id: string; onClose: () => void }) {
  const app = useApplication(id)
  const update = useUpdateApplication()
  const prepare = usePrepareApplication()
  const autofill = useAutofill()
  const submit = useSubmitApplication()
  const [note, setNote] = useState('')
  const [interview, setInterview] = useState('')
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [reference, setReference] = useState('')
  const [autofillResult, setAutofillResult] = useState<Record<string, unknown> | null>(null)
  const a = app.data

  const runAutofill = () =>
    autofill.mutate(id, {
      onSuccess: (r) => {
        setAutofillResult(r)
        if (r.status === 'filled') toast.success('Form autofilled. Review the screenshot and submit on the employer site yourself.')
        else toast.warning(String(r.reason || r.status))
      },
    })

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={a ? a.job_title : 'Application'} description={a ? `${a.company} · ${a.location}` : undefined} className="max-w-3xl">
        {app.isLoading || !a ? (
          <LoadingState rows={4} />
        ) : (
          <div className="grid gap-5">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={a.status} />
              <ScoreBadge score={a.match_score} />
              {a.applied_at && <Badge>Applied {formatDate(a.applied_at)} ({a.submission_method}{a.submission_confirmed ? ', confirmed' : ''})</Badge>}
              <Link to={`/jobs/${a.job_id}`} className="text-sm text-primary hover:underline">Job details</Link>
              {a.apply_url && (
                <a href={a.apply_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-sm text-primary hover:underline">
                  Employer page <ExternalLink className="size-3" />
                </a>
              )}
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Status" htmlFor="d-status">
                <Select id="d-status" value={a.status} onChange={(e) => update.mutate({ id, status: e.target.value as ApplicationStatus })}>
                  {STATUS_ORDER.map((s) => (
                    <option key={s} value={s} disabled={!!a.applied_at && PRE_SUBMISSION.includes(s)}>{label(s)}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Deadline" htmlFor="d-deadline">
                <Input id="d-deadline" type="datetime-local" defaultValue={toLocalInput(a.deadline)} onBlur={(e) => update.mutate({ id, deadline: fromLocalInput(e.target.value) })} />
              </Field>
              <Field label="Follow up on" htmlFor="d-follow">
                <Input id="d-follow" type="datetime-local" defaultValue={toLocalInput(a.next_follow_up_at)} onBlur={(e) => update.mutate({ id, next_follow_up_at: fromLocalInput(e.target.value) })} />
              </Field>
            </div>
            <div className="grid gap-2">
              <p className="text-sm font-medium">Interviews</p>
              <div className="flex flex-wrap gap-2">
                {a.interview_dates.map((d) => <Badge key={d}>{formatDate(d, true)}</Badge>)}
                {!a.interview_dates.length && <span className="text-sm text-muted-foreground">None scheduled</span>}
              </div>
              <div className="flex gap-2">
                <Input aria-label="Interview date" type="datetime-local" value={interview} onChange={(e) => setInterview(e.target.value)} className="max-w-xs" />
                <Button
                  variant="outline"
                  disabled={!interview}
                  onClick={() => update.mutate({ id, interview_dates: [...a.interview_dates, fromLocalInput(interview)!] }, { onSuccess: () => setInterview('') })}
                >
                  Add interview
                </Button>
              </div>
            </div>
            <div className="grid gap-2">
              <Field label="Add a note" htmlFor="d-note">
                <Textarea id="d-note" rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
              </Field>
              <Button className="w-fit" variant="outline" disabled={!note.trim()} onClick={() => update.mutate({ id, note: note.trim() }, { onSuccess: () => setNote('') })}>
                Save note
              </Button>
              {a.notes && <pre className="max-h-40 overflow-auto whitespace-pre-wrap rounded-md bg-muted p-3 text-xs">{a.notes}</pre>}
            </div>

            <div className="grid gap-2 rounded-lg border p-3">
              <p className="text-sm font-medium">Prepare & apply</p>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" onClick={() => prepare.mutate({ id, tone: 'professional' })} loading={prepare.isPending}>
                  <Sparkles /> Generate all documents
                </Button>
                <Button size="sm" variant="ghost" asChild><Link to={`/tailoring?application=${id}`}><FileText /> Resume</Link></Button>
                <Button size="sm" variant="ghost" asChild><Link to={`/cover-letters?application=${id}`}><Mail /> Cover letter</Link></Button>
                <Button size="sm" variant="ghost" asChild><Link to={`/answers?application=${id}`}><MessageSquareText /> Answers</Link></Button>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" onClick={runAutofill} loading={autofill.isPending} disabled={!!a.applied_at}>
                  <Bot /> Autofill form (no submit)
                </Button>
                <Button size="sm" onClick={() => setConfirmOpen(true)} disabled={!!a.applied_at}>
                  <Send /> I have submitted this application
                </Button>
              </div>
              {autofill.error instanceof ApiError && (
                <p className="text-xs text-muted-foreground">{autofill.error.message} Use the employer page to apply manually.</p>
              )}
              {autofillResult && (
                <div className="rounded-md bg-muted p-2 text-xs">
                  <p>Result: <strong>{String(autofillResult.status)}</strong> {String(autofillResult.reason ?? '')}</p>
                  {Array.isArray(autofillResult.filled) && <p>Filled: {(autofillResult.filled as { field: string }[]).map((f) => f.field).join(', ') || 'nothing'}</p>}
                  {Array.isArray(autofillResult.needs_manual) && (autofillResult.needs_manual as string[]).length > 0 && (
                    <p>Needs your input: {(autofillResult.needs_manual as string[]).length} field(s)</p>
                  )}
                  {Boolean(autofillResult.screenshot) && (
                    <a className="text-primary hover:underline" href={`${API_BASE}/automation/runs/${String(autofillResult.run_id)}/evidence`} target="_blank" rel="noreferrer">View screenshot</a>
                  )}
                </div>
              )}
              <p className="text-xs text-muted-foreground">ApplyFlow never submits without your explicit approval and never bypasses CAPTCHAs or logins.</p>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-destructive/30 p-3">
              {canRemoveApplication(a.status, a.applied_at) ? (
                <>
                  <p className="text-sm text-muted-foreground">Not applying after all? Remove it from your queue.</p>
                  <RemoveApplicationButton applicationId={id} jobTitle={a.job_title} mode="remove" variant="destructive" onRemoved={onClose} />
                </>
              ) : (
                <p className="text-sm text-muted-foreground">Submitted applications are kept so ApplyFlow never applies twice. Set the status to Withdrawn instead.</p>
              )}
            </div>

            <div>
              <p className="mb-2 text-sm font-medium">History</p>
              <ol className="relative grid gap-2 border-l pl-4">
                {[...a.events].reverse().map((e) => (
                  <li key={e.id} className="text-sm">
                    <span className="absolute -left-1.5 mt-1.5 size-3 rounded-full border bg-card" />
                    <p>{e.message}</p>
                    <p className="text-xs text-muted-foreground">{formatDate(e.created_at, true)}</p>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        )}
        <ConfirmDialog
          open={confirmOpen}
          onOpenChange={setConfirmOpen}
          title="Record this application as submitted?"
          description="Confirm only if you have actually submitted it on the employer's site. This cannot be undone and prevents applying twice."
          confirmLabel="Yes, I submitted it"
          loading={submit.isPending}
          onConfirm={() =>
            submit.mutate(
              { id, mode: 'manual_confirmation', confirm: true, reference },
              { onSuccess: () => toast.success('Marked as applied'), onSettled: () => setConfirmOpen(false) },
            )
          }
        >
          <Input aria-label="Confirmation reference" placeholder="Optional: confirmation number or email subject" value={reference} onChange={(e) => setReference(e.target.value)} />
        </ConfirmDialog>
      </DialogContent>
    </Dialog>
  )
}

export default function TrackerPage() {
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState('')
  const apps = useApplications(q ? { q } : {})
  const update = useUpdateApplication()
  const [dragOver, setDragOver] = useState<ApplicationStatus | null>(null)
  const focus = params.get('focus')
  const [openId, setOpenId] = useState<string | null>(focus)
  useEffect(() => setOpenId(focus), [focus])

  const columns = useMemo(() => {
    const map = Object.fromEntries(STATUS_ORDER.map((s) => [s, [] as Application[]])) as Record<ApplicationStatus, Application[]>
    apps.data?.items.forEach((a) => map[a.status].push(a))
    return map
  }, [apps.data])

  const onDrop = (status: ApplicationStatus) => (e: DragEvent) => {
    e.preventDefault()
    setDragOver(null)
    const id = e.dataTransfer.getData('text/plain')
    const app = apps.data?.items.find((a) => a.id === id)
    if (!app || app.status === status) return
    if (app.applied_at && PRE_SUBMISSION.includes(status)) {
      toast.error('A submitted application cannot be moved back to a pre-submission stage.')
      return
    }
    update.mutate({ id, status }, { onError: (err) => toast.error(errorMessage(err)) })
  }

  const close = () => {
    setOpenId(null)
    if (focus) setParams({})
  }

  return (
    <div>
      <PageHeader title="Application Tracker" description="Drag cards between columns or open one to update dates, notes, documents and submission." />
      <div className="relative mb-4 max-w-md">
        <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input aria-label="Search applications" className="pl-9" placeholder="Filter by title, company or notes" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {apps.isLoading ? (
        <LoadingState rows={4} />
      ) : apps.isError ? (
        <ErrorState error={apps.error} onRetry={() => apps.refetch()} />
      ) : !apps.data?.items.length && !q ? (
        <EmptyState title="No applications yet" description="Save jobs from Job Discovery or Matches and they will appear here." action={<Button asChild><Link to="/jobs">Find jobs</Link></Button>} />
      ) : (
        <div className="flex gap-3 overflow-x-auto pb-4" aria-label="Application board">
          {STATUS_ORDER.map((status) => (
            <section
              key={status}
              aria-label={label(status)}
              data-testid={`column-${status}`}
              onDragOver={(e) => {
                e.preventDefault()
                setDragOver(status)
              }}
              onDragLeave={() => setDragOver(null)}
              onDrop={onDrop(status)}
              className={`flex w-64 shrink-0 flex-col gap-2 rounded-xl border bg-muted/40 p-2 transition-colors ${dragOver === status ? 'border-primary bg-accent/60' : ''}`}
            >
              <header className="flex items-center justify-between px-1 py-1">
                <span className="text-sm font-semibold">{label(status)}</span>
                <Badge>{columns[status].length}</Badge>
              </header>
              {columns[status].map((a) => (
                <button
                  type="button"
                  key={a.id}
                  draggable
                  onDragStart={(e) => e.dataTransfer.setData('text/plain', a.id)}
                  onClick={() => setOpenId(a.id)}
                  className="cursor-grab rounded-lg border bg-card p-3 text-left shadow-sm hover:shadow-md active:cursor-grabbing"
                >
                  <div className="flex items-start gap-2">
                    <p className="flex-1 text-sm font-medium leading-snug">{a.job_title}</p>
                    <ScoreBadge score={a.match_score} className="px-1.5 py-0.5 text-xs" />
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{a.company}</p>
                  <div className="mt-2 flex flex-wrap gap-1 text-[11px] text-muted-foreground">
                    {a.deadline && <span>Due {relativeTime(a.deadline)}</span>}
                    {a.document_count > 0 && <span>· {a.document_count} docs</span>}
                  </div>
                </button>
              ))}
            </section>
          ))}
        </div>
      )}
      {openId && <ApplicationDialog id={openId} onClose={close} />}
    </div>
  )
}
