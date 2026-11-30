import { ArrowDown, ArrowUp } from 'lucide-react'
import { useState } from 'react'

import { DocumentWorkspace, type EditorProps } from '@/components/DocumentWorkspace'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/input'
import { Field } from '@/components/ui/label'

interface ResumeContent {
  header: { name: string; email: string; phone: string; location: string; links: string[] }
  summary: string
  skills: string[]
  highlighted_skills: string[]
  experience: { title: string; company: string; start_date: string; end_date: string; current: boolean; highlights: string[] }[]
  projects: { name: string; technologies: string[]; description: string; highlights: string[] }[]
  education: { institution: string; degree: string; end_year: number | null; grade: string }[]
  certifications: { name: string; issuer: string; date: string }[]
  tailoring_notes: string[]
}

function ResumeEditor({ doc, onSave, saving }: EditorProps) {
  const c = doc.content as unknown as ResumeContent
  const [summary, setSummary] = useState(c.summary)
  const [skills, setSkills] = useState<string[]>(c.skills)
  const move = (i: number, d: -1 | 1) =>
    setSkills((s) => {
      const next = [...s]
      const j = i + d
      if (j < 0 || j >= next.length) return s
      ;[next[i], next[j]] = [next[j], next[i]]
      return next
    })
  return (
    <div className="grid gap-5">
      {c.tailoring_notes.length > 0 && (
        <div className="rounded-md bg-muted p-3 text-sm">
          <p className="mb-1 font-medium">What was tailored</p>
          <ul className="list-inside list-disc text-muted-foreground">{c.tailoring_notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </div>
      )}
      <Field label="Summary" htmlFor="t-summary" hint="Edit freely, but keep it truthful.">
        <Textarea id="t-summary" rows={3} value={summary} onChange={(e) => setSummary(e.target.value)} />
      </Field>
      <div className="grid gap-2">
        <p className="text-sm font-medium">Skill order (only skills from your profile)</p>
        <ul className="grid gap-1 sm:grid-cols-2">
          {skills.map((s, i) => (
            <li key={s} className="flex items-center gap-1 rounded-md border px-2 py-1 text-sm">
              <span className="flex-1">{s}</span>
              {c.highlighted_skills.includes(s) && <Badge className="bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">job match</Badge>}
              <Button size="icon" variant="ghost" className="size-7" aria-label={`Move ${s} up`} onClick={() => move(i, -1)}><ArrowUp /></Button>
              <Button size="icon" variant="ghost" className="size-7" aria-label={`Move ${s} down`} onClick={() => move(i, 1)}><ArrowDown /></Button>
            </li>
          ))}
        </ul>
      </div>
      <div className="rounded-lg border p-4 text-sm">
        <p className="text-lg font-semibold">{c.header.name}</p>
        <p className="text-muted-foreground">{[c.header.email, c.header.phone, c.header.location, ...c.header.links].filter(Boolean).join(' · ')}</p>
        {c.experience.length > 0 && <p className="mt-3 font-semibold">Experience</p>}
        {c.experience.map((e) => (
          <div key={`${e.title}-${e.company}`} className="mt-1">
            <p className="font-medium">{e.title} · {e.company} <span className="text-muted-foreground">({e.start_date} – {e.current ? 'Present' : e.end_date})</span></p>
            <ul className="list-inside list-disc text-muted-foreground">{e.highlights.map((h) => <li key={h}>{h}</li>)}</ul>
          </div>
        ))}
        {c.projects.length > 0 && <p className="mt-3 font-semibold">Projects</p>}
        {c.projects.map((p) => (
          <div key={p.name} className="mt-1">
            <p className="font-medium">{p.name} <span className="text-muted-foreground">{p.technologies.join(', ')}</span></p>
            {p.description && <p className="text-muted-foreground">{p.description}</p>}
          </div>
        ))}
        {c.education.length > 0 && <p className="mt-3 font-semibold">Education</p>}
        {c.education.map((e) => <p key={e.institution + e.degree} className="text-muted-foreground">{[e.degree, e.institution, e.end_year, e.grade].filter(Boolean).join(' · ')}</p>)}
      </div>
      <Button className="w-fit" variant="secondary" loading={saving} onClick={() => onSave({ ...doc.content, summary, skills })}>Save edits</Button>
    </div>
  )
}

export default function TailoringPage() {
  return (
    <DocumentWorkspace
      title="AI Resume Tailoring"
      description="Reorders and emphasises your existing experience, projects and skills for a specific job. Nothing is invented; missing skills are listed, not added."
      docType="tailored_resume"
      generateLabel="Generate tailored resume"
      Editor={ResumeEditor}
    />
  )
}
