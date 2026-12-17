import { describe, expect, it } from 'vitest'

import { quickLinks } from '@/lib/quickLinks'

describe('quickLinks', () => {
  it('puts the encoded search text into each site search', () => {
    const links = quickLinks('  React & Node ')
    expect(links.map((l) => l.name)).toEqual(['Bdjobs', 'Skill.jobs', 'LinkedIn', 'Wellfound', 'Workable'])
    expect(links[0].url).toBe('https://jobs.bdjobs.com/jobsearch.asp?txtsearch=React%20%26%20Node')
    expect(links[2].url).toContain('keywords=React%20%26%20Node&location=Bangladesh')
    for (const l of links) expect(l.url.startsWith('https://')).toBe(true)
  })

  it('falls back to a software engineer search', () => {
    expect(quickLinks('')[1].url).toBe('https://skill.jobs/browse-jobs?search=software%20engineer')
  })
})
