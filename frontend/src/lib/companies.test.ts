import { describe, expect, it } from 'vitest'

import { bdjobsCompanyUrl, CATEGORY_ORDER, COMPANIES, filterCompanies, linkedinJobsUrl } from '@/lib/companies'

describe('company directory data', () => {
  it('uses https everywhere and has no duplicate names', () => {
    for (const c of COMPANIES) {
      expect(c.website.startsWith('https://'), c.name).toBe(true)
      if (c.careers) expect(c.careers.startsWith('https://'), c.name).toBe(true)
      expect(c.note.length, c.name).toBeGreaterThan(0)
    }
    expect(new Set(COMPANIES.map((c) => c.name)).size).toBe(COMPANIES.length)
  })

  it('has companies in every category', () => {
    for (const cat of CATEGORY_ORDER) expect(COMPANIES.some((c) => c.category === cat), cat).toBe(true)
  })
})

describe('company job searches', () => {
  it('builds LinkedIn and Bdjobs searches for the company name', () => {
    expect(linkedinJobsUrl('Brain Station 23')).toBe('https://www.linkedin.com/jobs/search/?keywords=Brain%20Station%2023&location=Bangladesh')
    expect(bdjobsCompanyUrl('Therap (BD)')).toBe('https://bdjobs.com/h/jobs?fcatId=8&txtsearch=Therap')
  })

  it('filters by name, description and category', () => {
    expect(filterCompanies(COMPANIES, 'bkash', 'all').map((c) => c.name)).toEqual(['bKash'])
    const banks = filterCompanies(COMPANIES, '', 'bank')
    expect(banks.length).toBeGreaterThan(20)
    expect(banks.every((c) => c.category === 'bank')).toBe(true)
    expect(filterCompanies(COMPANIES, 'fintech', 'software').every((c) => c.category === 'software')).toBe(true)
    expect(filterCompanies(COMPANIES, 'zzz-nothing', 'all')).toEqual([])
  })
})
