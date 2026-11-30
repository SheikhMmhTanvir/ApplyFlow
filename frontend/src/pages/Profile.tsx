import { zodResolver } from '@hookform/resolvers/zod'
import { Plus, Trash2 } from 'lucide-react'
import { useEffect } from 'react'
import { useFieldArray, useForm, type Control, type UseFormRegister } from 'react-hook-form'
import { z } from 'zod'

import { PageHeader } from '@/components/common'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Select, Textarea } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { ErrorState, LoadingState, Progress } from '@/components/ui/states'
import { useProfile, useSaveProfile } from '@/lib/queries'
import type { Profile } from '@/lib/types'
import { splitList } from '@/lib/utils'

const url = z.string().trim().refine((v) => v === '' || /^https?:\/\/\S+$/i.test(v), 'Must start with http:// or https://')
const ym = z.string().trim().refine((v) => v === '' || /^\d{4}(-\d{2})?$/.test(v), 'Use YYYY or YYYY-MM')
const optYear = z.string().trim().refine((v) => v === '' || /^\d{4}$/.test(v), 'Use a 4-digit year')

export const profileSchema = z.object({
  full_name: z.string().trim().max(200),
  email: z.string().trim().refine((v) => v === '' || /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v), 'Invalid email'),
  phone: z.string().trim().max(50),
  location: z.string().trim().max(200),
  linkedin_url: url,
  github_url: url,
  portfolio_url: url,
  summary: z.string().max(3000),
  university: z.string().trim().max(300),
  degree: z.string().trim().max(300),
  graduation_year: optYear,
  cgpa: z.string().trim().refine((v) => v === '' || /^\d{1,2}(\.\d{1,3})?(\s*\/\s*\d{1,2}(\.\d{1,3})?)?$/.test(v), 'Like 3.75 or 3.75/4.00'),
  skills: z.string(),
  preferred_job_titles: z.string(),
  preferred_locations: z.string(),
  remote_preference: z.enum(['remote_only', 'hybrid', 'onsite', 'any']),
  min_salary: z.string().trim().refine((v) => v === '' || /^\d+$/.test(v), 'Whole number'),
  salary_currency: z.string().trim().max(10),
  employment_types: z.array(z.string()),
  availability: z.string().trim().max(200),
  experience: z.array(z.object({ title: z.string(), company: z.string(), location: z.string(), start_date: ym, end_date: ym, current: z.boolean(), description: z.string(), highlights: z.string() })),
  projects: z.array(z.object({ name: z.string(), description: z.string(), technologies: z.string(), url, highlights: z.string() })),
  education: z.array(z.object({ institution: z.string(), degree: z.string(), field_of_study: z.string(), start_year: optYear, end_year: optYear, grade: z.string() })),
  certifications: z.array(z.object({ name: z.string(), issuer: z.string(), date: z.string(), url })),
})
export type ProfileForm = z.infer<typeof profileSchema>

const lines = (v: string) => v.split('\n').map((s) => s.trim()).filter(Boolean)

export function toForm(p: Profile): ProfileForm {
  return {
    full_name: p.full_name, email: p.email, phone: p.phone, location: p.location, linkedin_url: p.linkedin_url,
    github_url: p.github_url, portfolio_url: p.portfolio_url, summary: p.summary, university: p.university, degree: p.degree,
    graduation_year: p.graduation_year ? String(p.graduation_year) : '', cgpa: p.cgpa, skills: p.skills.join(', '),
    preferred_job_titles: p.preferred_job_titles.join(', '), preferred_locations: p.preferred_locations.join(', '),
    remote_preference: p.remote_preference, min_salary: p.min_salary != null ? String(p.min_salary) : '', salary_currency: p.salary_currency,
    employment_types: p.employment_types, availability: p.availability,
    experience: p.experience.map((e) => ({ ...e, highlights: e.highlights.join('\n') })),
    projects: p.projects.map((x) => ({ ...x, technologies: x.technologies.join(', '), highlights: x.highlights.join('\n') })),
    education: p.education.map((e) => ({ ...e, start_year: e.start_year ? String(e.start_year) : '', end_year: e.end_year ? String(e.end_year) : '' })),
    certifications: p.certifications,
  }
}

export function fromForm(f: ProfileForm) {
  return {
    ...f,
    graduation_year: f.graduation_year ? Number(f.graduation_year) : null,
    min_salary: f.min_salary ? Number(f.min_salary) : null,
    skills: splitList(f.skills),
    preferred_job_titles: splitList(f.preferred_job_titles),
    preferred_locations: splitList(f.preferred_locations),
    experience: f.experience.map((e) => ({ ...e, end_date: e.current ? '' : e.end_date, highlights: lines(e.highlights) })),
    projects: f.projects.map((x) => ({ ...x, technologies: splitList(x.technologies), highlights: lines(x.highlights) })),
    education: f.education.map((e) => ({ ...e, start_year: e.start_year ? Number(e.start_year) : null, end_year: e.end_year ? Number(e.end_year) : null })),
  }
}

const EMPLOYMENT = [
  ['full_time', 'Full-time'],
  ['internship', 'Internship'],
  ['part_time', 'Part-time'],
  ['contract', 'Contract'],
] as const

function ArraySection<K extends 'experience' | 'projects' | 'education' | 'certifications'>({ name, title, control, register, blank, render }: {
  name: K
  title: string
  control: Control<ProfileForm>
  register: UseFormRegister<ProfileForm>
  blank: ProfileForm[K][number]
  render: (i: number, register: UseFormRegister<ProfileForm>) => React.ReactNode
}) {
  const { fields, append, remove } = useFieldArray({ control, name: name as never })
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between">
        <CardTitle>{title}</CardTitle>
        <Button type="button" size="sm" variant="outline" onClick={() => append(blank as never)}><Plus /> Add</Button>
      </CardHeader>
      <CardContent className="grid gap-4">
        {!fields.length && <p className="text-sm text-muted-foreground">None added.</p>}
        {fields.map((f, i) => (
          <div key={f.id} className="relative grid gap-3 rounded-lg border p-3 pr-12">
            <Button type="button" size="icon" variant="ghost" className="absolute right-1 top-1 text-destructive" aria-label={`Remove ${title} ${i + 1}`} onClick={() => remove(i)}><Trash2 /></Button>
            {render(i, register)}
          </div>
        ))}
      </CardContent>
    </Card>
  )
}

export default function ProfilePage() {
  const profile = useProfile()
  const save = useSaveProfile()
  const form = useForm<ProfileForm>({ resolver: zodResolver(profileSchema) })
  const { register, handleSubmit, reset, control, formState: { errors, isDirty } } = form

  useEffect(() => {
    if (profile.data) reset(toForm(profile.data))
  }, [profile.data, reset])

  if (profile.isLoading) return <LoadingState rows={6} label="Loading profile" />
  if (profile.isError || !profile.data) return <ErrorState error={profile.error} onRetry={() => profile.refetch()} />

  const onSubmit = handleSubmit((values) => save.mutate(fromForm(values) as never))
  const e = errors

  return (
    <form onSubmit={onSubmit} className="grid gap-6" noValidate>
      <PageHeader
        title="Candidate Profile"
        description="Your verified information. ApplyFlow only uses what is here (or imported from your CV after your review) and never invents details."
        actions={<Button type="submit" loading={save.isPending} disabled={!isDirty}>Save profile</Button>}
      />
      <div className="flex items-center gap-3 text-sm">
        <span className="text-muted-foreground">Completeness {profile.data.completeness}%</span>
        <Progress value={profile.data.completeness} className="max-w-xs" />
      </div>
      <Card>
        <CardHeader><CardTitle>Personal details</CardTitle></CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name" htmlFor="full_name" error={e.full_name?.message}><Input id="full_name" {...register('full_name')} /></Field>
          <Field label="Email" htmlFor="email" error={e.email?.message}><Input id="email" type="email" {...register('email')} /></Field>
          <Field label="Phone" htmlFor="phone" error={e.phone?.message}><Input id="phone" {...register('phone')} /></Field>
          <Field label="Location" htmlFor="location"><Input id="location" placeholder="Chattogram, Bangladesh" {...register('location')} /></Field>
          <Field label="LinkedIn URL" htmlFor="linkedin_url" error={e.linkedin_url?.message}><Input id="linkedin_url" {...register('linkedin_url')} /></Field>
          <Field label="GitHub URL" htmlFor="github_url" error={e.github_url?.message}><Input id="github_url" {...register('github_url')} /></Field>
          <Field label="Portfolio URL" htmlFor="portfolio_url" error={e.portfolio_url?.message}><Input id="portfolio_url" {...register('portfolio_url')} /></Field>
          <Field label="Availability" htmlFor="availability" hint="e.g. immediately, after 2 weeks"><Input id="availability" {...register('availability')} /></Field>
          <Field label="Professional summary" htmlFor="summary" className="sm:col-span-2"><Textarea id="summary" rows={3} {...register('summary')} /></Field>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Education</CardTitle></CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-4">
          <Field label="University" htmlFor="university" className="sm:col-span-2"><Input id="university" {...register('university')} /></Field>
          <Field label="Degree" htmlFor="degree" className="sm:col-span-2"><Input id="degree" {...register('degree')} /></Field>
          <Field label="Graduation year" htmlFor="graduation_year" error={e.graduation_year?.message}><Input id="graduation_year" inputMode="numeric" {...register('graduation_year')} /></Field>
          <Field label="CGPA" htmlFor="cgpa" error={e.cgpa?.message} hint="Stored exactly as typed"><Input id="cgpa" {...register('cgpa')} /></Field>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Skills & preferences</CardTitle>
          <CardDescription>Comma separated. These drive the match score.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <Field label="Skills" htmlFor="skills" className="sm:col-span-2"><Textarea id="skills" rows={2} placeholder="Python, FastAPI, Django, SQL" {...register('skills')} /></Field>
          <Field label="Preferred job titles" htmlFor="preferred_job_titles"><Textarea id="preferred_job_titles" rows={2} placeholder="Python Backend Developer, Software Engineer Intern" {...register('preferred_job_titles')} /></Field>
          <Field label="Preferred locations" htmlFor="preferred_locations"><Textarea id="preferred_locations" rows={2} placeholder="Chattogram, Dhaka, Remote" {...register('preferred_locations')} /></Field>
          <Field label="Remote preference" htmlFor="remote_preference">
            <Select id="remote_preference" {...register('remote_preference')}>
              <option value="any">Any (remote, hybrid or on-site)</option>
              <option value="remote_only">Remote only</option>
              <option value="hybrid">Hybrid</option>
              <option value="onsite">On-site</option>
            </Select>
          </Field>
          <div className="grid grid-cols-[1fr_100px] gap-2">
            <Field label="Minimum salary" htmlFor="min_salary" error={e.min_salary?.message}><Input id="min_salary" inputMode="numeric" {...register('min_salary')} /></Field>
            <Field label="Currency" htmlFor="salary_currency"><Input id="salary_currency" placeholder="BDT" {...register('salary_currency')} /></Field>
          </div>
          <fieldset className="grid gap-2 sm:col-span-2">
            <legend className="mb-1 text-sm font-medium">Employment types</legend>
            <div className="flex flex-wrap gap-4">
              {EMPLOYMENT.map(([value, text]) => (
                <label key={value} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" value={value} {...register('employment_types')} className="size-4" /> {text}
                </label>
              ))}
            </div>
          </fieldset>
        </CardContent>
      </Card>
      <ArraySection name="experience" title="Experience" control={control} register={register}
        blank={{ title: '', company: '', location: '', start_date: '', end_date: '', current: false, description: '', highlights: '' }}
        render={(i, r) => (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Title" htmlFor={`exp-${i}-title`}><Input id={`exp-${i}-title`} {...r(`experience.${i}.title`)} /></Field>
            <Field label="Company" htmlFor={`exp-${i}-company`}><Input id={`exp-${i}-company`} {...r(`experience.${i}.company`)} /></Field>
            <Field label="Start (YYYY-MM)" htmlFor={`exp-${i}-start`} error={e.experience?.[i]?.start_date?.message}><Input id={`exp-${i}-start`} {...r(`experience.${i}.start_date`)} /></Field>
            <Field label="End (YYYY-MM)" htmlFor={`exp-${i}-end`} error={e.experience?.[i]?.end_date?.message}><Input id={`exp-${i}-end`} {...r(`experience.${i}.end_date`)} /></Field>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" {...r(`experience.${i}.current`)} /> I currently work here</label>
            <Field label="Achievements (one per line)" htmlFor={`exp-${i}-hl`} className="sm:col-span-2"><Textarea id={`exp-${i}-hl`} rows={3} {...r(`experience.${i}.highlights`)} /></Field>
          </div>
        )}
      />
      <ArraySection name="projects" title="Projects" control={control} register={register}
        blank={{ name: '', description: '', technologies: '', url: '', highlights: '' }}
        render={(i, r) => (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Name" htmlFor={`prj-${i}-name`}><Input id={`prj-${i}-name`} {...r(`projects.${i}.name`)} /></Field>
            <Field label="URL" htmlFor={`prj-${i}-url`} error={e.projects?.[i]?.url?.message}><Input id={`prj-${i}-url`} {...r(`projects.${i}.url`)} /></Field>
            <Field label="Technologies (comma separated)" htmlFor={`prj-${i}-tech`} className="sm:col-span-2"><Input id={`prj-${i}-tech`} {...r(`projects.${i}.technologies`)} /></Field>
            <Field label="Description" htmlFor={`prj-${i}-desc`} className="sm:col-span-2"><Textarea id={`prj-${i}-desc`} rows={2} {...r(`projects.${i}.description`)} /></Field>
            <Field label="Highlights (one per line)" htmlFor={`prj-${i}-hl`} className="sm:col-span-2"><Textarea id={`prj-${i}-hl`} rows={2} {...r(`projects.${i}.highlights`)} /></Field>
          </div>
        )}
      />
      <ArraySection name="education" title="Additional education" control={control} register={register}
        blank={{ institution: '', degree: '', field_of_study: '', start_year: '', end_year: '', grade: '' }}
        render={(i, r) => (
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Institution" htmlFor={`edu-${i}-inst`}><Input id={`edu-${i}-inst`} {...r(`education.${i}.institution`)} /></Field>
            <Field label="Degree" htmlFor={`edu-${i}-deg`}><Input id={`edu-${i}-deg`} {...r(`education.${i}.degree`)} /></Field>
            <Field label="Grade" htmlFor={`edu-${i}-grade`}><Input id={`edu-${i}-grade`} {...r(`education.${i}.grade`)} /></Field>
            <Field label="Start year" htmlFor={`edu-${i}-sy`} error={e.education?.[i]?.start_year?.message}><Input id={`edu-${i}-sy`} {...r(`education.${i}.start_year`)} /></Field>
            <Field label="End year" htmlFor={`edu-${i}-ey`} error={e.education?.[i]?.end_year?.message}><Input id={`edu-${i}-ey`} {...r(`education.${i}.end_year`)} /></Field>
          </div>
        )}
      />
      <ArraySection name="certifications" title="Certifications" control={control} register={register}
        blank={{ name: '', issuer: '', date: '', url: '' }}
        render={(i, r) => (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Name" htmlFor={`cert-${i}-name`}><Input id={`cert-${i}-name`} {...r(`certifications.${i}.name`)} /></Field>
            <Field label="Issuer" htmlFor={`cert-${i}-issuer`}><Input id={`cert-${i}-issuer`} {...r(`certifications.${i}.issuer`)} /></Field>
            <Field label="Date" htmlFor={`cert-${i}-date`}><Input id={`cert-${i}-date`} {...r(`certifications.${i}.date`)} /></Field>
            <Field label="URL" htmlFor={`cert-${i}-url`} error={e.certifications?.[i]?.url?.message}><Input id={`cert-${i}-url`} {...r(`certifications.${i}.url`)} /></Field>
          </div>
        )}
      />
      <div className="flex justify-end">
        <Button type="submit" loading={save.isPending} disabled={!isDirty}>Save profile</Button>
      </div>
    </form>
  )
}
