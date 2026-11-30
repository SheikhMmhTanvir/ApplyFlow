import { describe, expect, it } from 'vitest'

import type { Profile } from '@/lib/types'
import { fromForm, profileSchema, toForm } from '@/pages/Profile'

const profile: Profile = {
  id: 'p1', full_name: 'Test Candidate', email: 'test@example.com', phone: '', location: 'Chattogram', linkedin_url: '',
  github_url: 'https://github.com/example', portfolio_url: '', summary: '', university: 'Example University', degree: 'BSc CSE',
  graduation_year: 2026, cgpa: '3.62/4.00', education: [], experience: [],
  projects: [{ name: 'Task API', description: '', technologies: ['FastAPI', 'PostgreSQL'], url: '', highlights: ['Built auth'] }],
  certifications: [], skills: ['Python', 'FastAPI'], preferred_job_titles: ['Backend Developer'], preferred_locations: ['Dhaka', 'Remote'],
  remote_preference: 'any', min_salary: null, salary_currency: 'BDT', employment_types: ['internship'], availability: 'immediately',
  completeness: 80, updated_at: '2026-11-30T00:00:00Z',
}

describe('profile form validation', () => {
  it('accepts a complete verified profile', () => {
    expect(profileSchema.safeParse(toForm(profile)).success).toBe(true)
  })

  it.each([
    ['email', 'not-an-email', 'Invalid email'],
    ['github_url', 'github.com/example', 'Must start with http:// or https://'],
    ['cgpa', 'about 3.6', 'Like 3.75 or 3.75/4.00'],
    ['graduation_year', '26', 'Use a 4-digit year'],
    ['min_salary', '40k', 'Whole number'],
  ])('rejects an invalid %s', (field, value, message) => {
    const result = profileSchema.safeParse({ ...toForm(profile), [field]: value })
    expect(result.success).toBe(false)
    expect(result.error?.issues.map((i) => i.message)).toContain(message)
  })

  it('keeps the CGPA exactly as entered', () => {
    expect(fromForm(toForm(profile)).cgpa).toBe('3.62/4.00')
  })

  it('round-trips list fields without inventing data', () => {
    const form = { ...toForm(profile), skills: ' Python, FastAPI ,, Django ' }
    const out = fromForm(form)
    expect(out.skills).toEqual(['Python', 'FastAPI', 'Django'])
    expect(out.projects[0].technologies).toEqual(['FastAPI', 'PostgreSQL'])
    expect(out.projects[0].highlights).toEqual(['Built auth'])
    expect(out.graduation_year).toBe(2026)
    expect(out.min_salary).toBeNull()
  })

  it('clears the end date of a current position', () => {
    const form = toForm({ ...profile, experience: [{ title: 'Intern', company: 'X', location: '', start_date: '2025-01', end_date: '2025-06', current: true, description: '', highlights: [] }] })
    expect(fromForm(form).experience[0].end_date).toBe('')
  })
})
