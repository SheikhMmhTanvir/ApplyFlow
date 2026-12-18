import { Plus, Trash2 } from 'lucide-react'
import { type ReactNode, useState } from 'react'

import { Button } from '@/components/ui/button'
import { Input, Textarea } from '@/components/ui/input'

/** A plain-form editor for the parsed resume sections (education, experience, ...). */

type Kind = 'text' | 'year' | 'month' | 'textarea' | 'lines' | 'list' | 'check'
interface FieldSpec {
  key: string
  label: string
  kind?: Kind
  wide?: boolean
  placeholder?: string
}
export interface SectionSpec {
  key: SectionKey
  title: string
  addLabel: string
  fields: FieldSpec[]
  /** Field shown as the entry heading. */
  heading: (e: Entry) => string
}

export type SectionKey = 'education' | 'experience' | 'projects' | 'certifications'
export type Entry = Record<string, unknown>
export type Sections = Record<SectionKey, Entry[]>

export const SECTION_SPECS: SectionSpec[] = [
  {
    key: 'education',
    title: 'Education',
    addLabel: 'Add education',
    heading: (e) => str(e.degree) || str(e.institution),
    fields: [
      { key: 'institution', label: 'Institution', wide: true },
      { key: 'degree', label: 'Degree' },
      { key: 'field_of_study', label: 'Field of study' },
      { key: 'start_year', label: 'Start year', kind: 'year', placeholder: '2020' },
      { key: 'end_year', label: 'End year', kind: 'year', placeholder: '2024' },
      { key: 'grade', label: 'Grade / CGPA' },
    ],
  },
  {
    key: 'experience',
    title: 'Work experience',
    addLabel: 'Add experience',
    heading: (e) => [str(e.title), str(e.company)].filter(Boolean).join(' at '),
    fields: [
      { key: 'title', label: 'Job title' },
      { key: 'company', label: 'Company' },
      { key: 'location', label: 'Location' },
      { key: 'start_date', label: 'Start (YYYY-MM)', kind: 'month', placeholder: '2023-01' },
      { key: 'end_date', label: 'End (YYYY-MM)', kind: 'month', placeholder: '2024-06' },
      { key: 'current', label: 'I work here now', kind: 'check' },
      { key: 'description', label: 'Description', kind: 'textarea', wide: true },
      { key: 'highlights', label: 'Highlights (one per line)', kind: 'lines', wide: true },
    ],
  },
  {
    key: 'projects',
    title: 'Projects',
    addLabel: 'Add project',
    heading: (e) => str(e.name),
    fields: [
      { key: 'name', label: 'Project name' },
      { key: 'url', label: 'Link', placeholder: 'https://' },
      { key: 'description', label: 'Description', kind: 'textarea', wide: true },
      { key: 'technologies', label: 'Technologies (comma separated)', kind: 'list', wide: true },
      { key: 'highlights', label: 'Highlights (one per line)', kind: 'lines', wide: true },
    ],
  },
  {
    key: 'certifications',
    title: 'Certifications',
    addLabel: 'Add certification',
    heading: (e) => str(e.name),
    fields: [
      { key: 'name', label: 'Name', wide: true },
      { key: 'issuer', label: 'Issuer' },
      { key: 'date', label: 'Date / year' },
      { key: 'url', label: 'Link', placeholder: 'https://', wide: true },
    ],
  },
]

function str(v: unknown): string {
  return v === null || v === undefined ? '' : String(v)
}

function asArray(v: unknown): Entry[] {
  return Array.isArray(v) ? v.filter((x): x is Entry => !!x && typeof x === 'object') : []
}

export function sectionsFrom(data: Record<string, unknown>): Sections {
  return {
    education: asArray(data.education),
    experience: asArray(data.experience),
    projects: asArray(data.projects),
    certifications: asArray(data.certifications),
  }
}

function emptyEntry(spec: SectionSpec): Entry {
  const e: Entry = {}
  for (const f of spec.fields) {
    e[f.key] = f.kind === 'check' ? false : f.kind === 'lines' || f.kind === 'list' ? [] : f.kind === 'year' ? null : ''
  }
  return e
}

/** Convert what was typed back to the stored shape (years as numbers, lists as arrays). */
function fromInput(kind: Kind, raw: string | boolean): unknown {
  if (kind === 'check') return Boolean(raw)
  const text = String(raw)
  if (kind === 'year') {
    const n = parseInt(text, 10)
    return Number.isFinite(n) ? n : null
  }
  if (kind === 'lines') return text.split('\n')
  if (kind === 'list') return text.split(',')
  return text
}

function toInput(kind: Kind, v: unknown): string {
  if (kind === 'lines') return Array.isArray(v) ? v.join('\n') : str(v)
  if (kind === 'list') return Array.isArray(v) ? v.join(',') : str(v)
  return str(v)
}

/** Trim list entries and drop blank ones before saving. */
export function cleanSections(s: Sections): Sections {
  const out = {} as Sections
  for (const spec of SECTION_SPECS) {
    out[spec.key] = s[spec.key].map((entry) => {
      const e: Entry = { ...entry }
      for (const f of spec.fields) {
        if (f.kind === 'lines' || f.kind === 'list') {
          const v = e[f.key]
          e[f.key] = (Array.isArray(v) ? v : []).map((x) => String(x).trim()).filter(Boolean)
        } else if (typeof e[f.key] === 'string') {
          e[f.key] = (e[f.key] as string).trim()
        }
      }
      return e
    })
  }
  return out
}

export function ResumeSectionsEditor({ value, onChange }: { value: Sections; onChange: (s: Sections) => void }) {
  const setEntries = (key: SectionKey, entries: Entry[]) => onChange({ ...value, [key]: entries })

  return (
    <div className="grid gap-5">
      {SECTION_SPECS.map((spec) => {
        const entries = value[spec.key]
        return (
          <section key={spec.key} aria-label={spec.title} className="grid gap-2">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold">
                {spec.title} <span className="font-normal text-muted-foreground">({entries.length})</span>
              </h3>
              <Button type="button" size="sm" variant="outline" onClick={() => setEntries(spec.key, [...entries, emptyEntry(spec)])}>
                <Plus /> {spec.addLabel}
              </Button>
            </div>
            {entries.length === 0 && <p className="text-xs text-muted-foreground">Nothing found in your resume for this section.</p>}
            {entries.map((entry, i) => {
              const idBase = `${spec.key}-${i}`
              const update = (key: string, v: unknown) => setEntries(spec.key, entries.map((e, j) => (j === i ? { ...e, [key]: v } : e)))
              return (
                <EntryCard key={i} heading={spec.heading(entry) || `New ${spec.title.toLowerCase()} entry`} startOpen={!spec.heading(entry)}>
                  <div className="mt-3 grid gap-3 sm:grid-cols-2">
                    {spec.fields.map((f) => {
                      const kind = f.kind ?? 'text'
                      const id = `${idBase}-${f.key}`
                      if (kind === 'check') {
                        return (
                          <label key={f.key} htmlFor={id} className="flex items-center gap-2 self-end text-sm">
                            <input id={id} type="checkbox" className="size-4" checked={Boolean(entry[f.key])} onChange={(e) => update(f.key, e.target.checked)} />
                            {f.label}
                          </label>
                        )
                      }
                      const common = {
                        id,
                        value: toInput(kind, entry[f.key]),
                        placeholder: f.placeholder,
                      }
                      return (
                        <div key={f.key} className={`grid gap-1.5 ${f.wide ? 'sm:col-span-2' : ''}`}>
                          <label htmlFor={id} className="text-xs font-medium text-muted-foreground">
                            {f.label}
                          </label>
                          {kind === 'textarea' || kind === 'lines' ? (
                            <Textarea {...common} rows={kind === 'lines' ? 4 : 3} onChange={(e) => update(f.key, fromInput(kind, e.target.value))} />
                          ) : (
                            <Input
                              {...common}
                              inputMode={kind === 'year' ? 'numeric' : undefined}
                              onChange={(e) => update(f.key, fromInput(kind, e.target.value))}
                            />
                          )}
                        </div>
                      )
                    })}
                  </div>
                  <div className="mt-3 flex justify-end">
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="text-destructive"
                      onClick={() => setEntries(spec.key, entries.filter((_, j) => j !== i))}
                    >
                      <Trash2 /> Remove
                    </Button>
                  </div>
                </EntryCard>
              )
            })}
          </section>
        )
      })}
    </div>
  )
}

/** One collapsible entry. Open state is kept here so typing a heading doesn't collapse it. */
function EntryCard({ heading, startOpen, children }: { heading: string; startOpen: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(startOpen)
  return (
    <div className="rounded-lg border bg-muted/20 p-3">
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)} className="flex w-full items-center gap-2 text-left text-sm font-medium">
        <span className="flex-1 truncate">{heading}</span>
        <span className="text-xs font-normal text-primary">{open ? 'Close' : 'Edit'}</span>
      </button>
      {open && children}
    </div>
  )
}
