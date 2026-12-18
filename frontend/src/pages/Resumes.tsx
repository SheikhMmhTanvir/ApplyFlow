import { Download, FileUp, RefreshCw, Save, Star, Trash2, UserRoundCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { PageHeader, SkillChips } from '@/components/common'
import { cleanSections, ResumeSectionsEditor, type Sections, sectionsFrom } from '@/components/ResumeSectionsEditor'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/dialog'
import { Input, Textarea } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/states'
import { downloadFile, errorMessage } from '@/lib/api'
import { useApplyResume, useDeleteResume, useReparseResume, useResume, useResumes, useUpdateResume, useUploadResume } from '@/lib/queries'
import type { ResumeDetail } from '@/lib/types'
import { formatDate, label, splitList } from '@/lib/utils'
import { toast } from 'sonner'

const MAX_MB = 10

function ParsedEditor({ resume }: { resume: ResumeDetail }) {
  const update = useUpdateResume()
  const apply = useApplyResume()
  const data = resume.parsed_data as Record<string, unknown>
  const contact = (data.contact ?? {}) as Record<string, string>
  const [skills, setSkills] = useState(((data.skills as string[]) ?? []).join(', '))
  const [name, setName] = useState(contact.name ?? '')
  const [email, setEmail] = useState(contact.email ?? '')
  const [phone, setPhone] = useState(contact.phone ?? '')
  const [linkedin, setLinkedin] = useState(contact.linkedin_url ?? '')
  const [github, setGithub] = useState(contact.github_url ?? '')
  const [cgpa, setCgpa] = useState((data.cgpa as string) ?? '')
  const [summary, setSummary] = useState((data.summary as string) ?? '')
  const [sections, setSections] = useState<Sections>(() => sectionsFrom(data))
  const [dirty, setDirty] = useState(false)
  const [confirmOverwrite, setConfirmOverwrite] = useState(false)

  const edit =
    <T,>(set: (v: T) => void) =>
    (v: T) => {
      set(v)
      setDirty(true)
    }

  const parsedData = () => ({
    ...data,
    ...cleanSections(sections),
    summary: summary.trim(),
    skills: splitList(skills),
    cgpa: cgpa.trim(),
    contact: { ...contact, name: name.trim(), email: email.trim(), phone: phone.trim(), linkedin_url: linkedin.trim(), github_url: github.trim() },
  })

  const save = () => update.mutate({ id: resume.id, parsed_data: parsedData() }, { onSuccess: () => setDirty(false) })

  // Applying always uses what is on screen: unsaved corrections are saved first, so the
  // profile never gets the old values.
  const applyToProfile = (overwrite: boolean) => {
    const run = () =>
      apply.mutate(
        { id: resume.id, overwrite },
        {
          onSuccess: (r) => {
            if (r.rescoring) toast.info('Job match scores are being updated in the background. This can take a minute.')
          },
          onSettled: () => setConfirmOverwrite(false),
        },
      )
    if (!dirty) return run()
    update.mutate(
      { id: resume.id, parsed_data: parsedData() },
      {
        onSuccess: () => {
          setDirty(false)
          run()
        },
        onError: () => setConfirmOverwrite(false),
      },
    )
  }
  const busy = update.isPending || apply.isPending

  if (resume.parse_status !== 'parsed') {
    return <p className="rounded-md bg-amber-500/10 p-3 text-sm text-amber-700 dark:text-amber-300">{resume.parse_error || 'No parsed data available.'}</p>
  }
  return (
    <div className="grid gap-5">
      <p className="text-sm text-muted-foreground">
        Check what was read from your resume and fix anything that is wrong. Only text found in your file is shown here; nothing is invented. Then copy it into your profile with the buttons at the bottom.
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Name" htmlFor="p-name"><Input id="p-name" value={name} onChange={(e) => edit(setName)(e.target.value)} /></Field>
        <Field label="Email" htmlFor="p-email"><Input id="p-email" value={email} onChange={(e) => edit(setEmail)(e.target.value)} /></Field>
        <Field label="Phone" htmlFor="p-phone"><Input id="p-phone" value={phone} onChange={(e) => edit(setPhone)(e.target.value)} /></Field>
        <Field label="CGPA (exactly as on your CV)" htmlFor="p-cgpa"><Input id="p-cgpa" value={cgpa} onChange={(e) => edit(setCgpa)(e.target.value)} /></Field>
        <Field label="LinkedIn" htmlFor="p-linkedin"><Input id="p-linkedin" value={linkedin} placeholder="https://linkedin.com/in/..." onChange={(e) => edit(setLinkedin)(e.target.value)} /></Field>
        <Field label="GitHub" htmlFor="p-github"><Input id="p-github" value={github} placeholder="https://github.com/..." onChange={(e) => edit(setGithub)(e.target.value)} /></Field>
      </div>
      <Field label="Summary" htmlFor="p-summary">
        <Textarea id="p-summary" rows={3} value={summary} onChange={(e) => edit(setSummary)(e.target.value)} />
      </Field>
      <Field label="Skills" htmlFor="p-skills" hint="Comma separated. Remove anything you do not actually have.">
        <Textarea id="p-skills" rows={3} value={skills} onChange={(e) => edit(setSkills)(e.target.value)} />
      </Field>
      <SkillChips skills={splitList(skills)} />
      <ResumeSectionsEditor value={sections} onChange={edit(setSections)} />
      <div className="sticky bottom-0 -mx-1 flex flex-wrap items-center gap-2 border-t bg-card/95 px-1 py-3 backdrop-blur">
        <Button onClick={save} loading={update.isPending && !apply.isPending} disabled={busy || !dirty}>
          <Save /> {dirty ? 'Save corrections' : 'Saved'}
        </Button>
        <Button variant="outline" onClick={() => applyToProfile(false)} loading={apply.isPending && !confirmOverwrite} disabled={busy}>
          <UserRoundCheck /> Fill empty profile fields
        </Button>
        <Button variant="outline" onClick={() => setConfirmOverwrite(true)} disabled={busy}>
          Replace profile data
        </Button>
      </div>
      <ConfirmDialog
        open={confirmOverwrite}
        onOpenChange={setConfirmOverwrite}
        title="Replace profile data?"
        description="Your profile's name, contact details, education, experience, projects and certifications will be replaced with the values shown here (empty values are skipped). Skills are merged, not replaced."
        confirmLabel="Replace"
        destructive
        loading={busy}
        onConfirm={() => applyToProfile(true)}
      />
    </div>
  )
}

export default function ResumesPage() {
  const resumes = useResumes()
  const upload = useUploadResume()
  const reparse = useReparseResume()
  const remove = useDeleteResume()
  const update = useUpdateResume()
  const [selected, setSelected] = useState<string>()
  const [toDelete, setToDelete] = useState<string | null>(null)
  const [labelText, setLabelText] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)
  const detail = useResume(selected)

  useEffect(() => {
    if (!selected && resumes.data?.length) setSelected(resumes.data.find((r) => r.is_default)?.id ?? resumes.data[0].id)
  }, [resumes.data, selected])

  const onFile = (file: File | undefined) => {
    if (!file) return
    const ext = file.name.toLowerCase().split('.').pop()
    if (ext !== 'pdf' && ext !== 'docx') return toast.error('Only PDF and DOCX files are supported')
    if (file.size > MAX_MB * 1024 * 1024) return toast.error(`File is larger than ${MAX_MB} MB`)
    const form = new FormData()
    form.append('file', file)
    form.append('label', labelText)
    upload.mutate(form, {
      onSuccess: (r) => {
        setSelected(r.id)
        setLabelText('')
      },
    })
    if (fileRef.current) fileRef.current.value = ''
  }

  return (
    <div>
      <PageHeader title="Resume Manager" description="Upload PDF or DOCX resumes. Originals are stored unchanged; parsed data can be corrected and imported into your profile." />
      <Card className="mb-6">
        <CardContent className="flex flex-col gap-3 pt-5 sm:flex-row sm:items-end">
          <Field label="Version label (optional)" htmlFor="r-label" className="flex-1">
            <Input id="r-label" placeholder="e.g. Backend CV 2026" value={labelText} onChange={(e) => setLabelText(e.target.value)} />
          </Field>
          <input ref={fileRef} type="file" accept=".pdf,.docx" className="hidden" aria-label="Resume file" onChange={(e) => onFile(e.target.files?.[0])} />
          <Button onClick={() => fileRef.current?.click()} loading={upload.isPending}>
            <FileUp /> Upload PDF or DOCX
          </Button>
        </CardContent>
      </Card>

      {resumes.isLoading ? (
        <LoadingState />
      ) : resumes.isError ? (
        <ErrorState error={resumes.error} onRetry={() => resumes.refetch()} />
      ) : !resumes.data?.length ? (
        <EmptyState title="No resumes uploaded" description={`Upload a PDF or DOCX (max ${MAX_MB} MB). Scanned image-only PDFs cannot be read because OCR is not included.`} />
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
          <div className="grid content-start gap-2">
            {resumes.data.map((r) => (
              <button
                type="button"
                key={r.id}
                onClick={() => setSelected(r.id)}
                className={`rounded-xl border bg-card p-3 text-left shadow-sm transition-colors ${selected === r.id ? 'border-primary ring-1 ring-primary' : 'hover:bg-accent/40'}`}
              >
                <div className="flex items-center gap-2">
                  <span className="flex-1 truncate font-medium">{r.label || r.original_filename}</span>
                  {r.is_default && <Badge className="bg-primary/15 text-primary"><Star className="size-3" /> Default</Badge>}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {r.file_type.toUpperCase()} · {(r.size_bytes / 1024).toFixed(0)} KB · {formatDate(r.created_at)}
                </p>
                <Badge className={`mt-2 ${r.parse_status === 'parsed' ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' : 'bg-amber-500/15 text-amber-700 dark:text-amber-300'}`}>
                  {label(r.parse_status)}
                  {r.corrected_by_user ? ' · corrected' : ''}
                </Badge>
              </button>
            ))}
          </div>
          {detail.isLoading || !detail.data ? (
            <LoadingState rows={4} />
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>{detail.data.label || detail.data.original_filename}</CardTitle>
                <CardDescription>Original file: {detail.data.original_filename} · SHA-256 {detail.data.sha256.slice(0, 12)}…</CardDescription>
                <div className="mt-2 flex flex-wrap gap-2">
                  {!detail.data.is_default && (
                    <Button size="sm" variant="outline" onClick={() => update.mutate({ id: detail.data.id, is_default: true })}>
                      <Star /> Make default
                    </Button>
                  )}
                  <Button size="sm" variant="outline" onClick={() => reparse.mutate(detail.data.id, { onSuccess: () => detail.refetch() })} loading={reparse.isPending}>
                    <RefreshCw /> Re-parse
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => downloadFile(`/resumes/${detail.data.id}/file`, detail.data.original_filename).catch((e) => toast.error(errorMessage(e)))}
                  >
                    <Download /> Original
                  </Button>
                  <Button size="sm" variant="ghost" className="text-destructive" onClick={() => setToDelete(detail.data.id)}>
                    <Trash2 /> Delete
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="grid gap-6">
                <ParsedEditor key={`${detail.data.id}-${detail.data.parsed_at}`} resume={detail.data} />
                <details>
                  <summary className="cursor-pointer text-sm font-medium">Extracted text</summary>
                  <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap rounded-md bg-muted p-3 text-xs">{detail.data.extracted_text || '(no text)'}</pre>
                </details>
              </CardContent>
            </Card>
          )}
        </div>
      )}
      <ConfirmDialog
        open={!!toDelete}
        onOpenChange={(o) => !o && setToDelete(null)}
        title="Delete this resume?"
        description="The stored original file and its parsed data will be permanently deleted. Applications keep their generated documents."
        confirmLabel="Delete"
        destructive
        loading={remove.isPending}
        onConfirm={() =>
          toDelete &&
          remove.mutate(toDelete, {
            onSettled: () => {
              setToDelete(null)
              setSelected(undefined)
            },
          })
        }
      />
    </div>
  )
}
