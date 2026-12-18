import { describe, expect, it } from 'vitest'

import { bankQuickLinks, quickLinkGroups, quickLinks } from '@/lib/quickLinks'

describe('quickLinks', () => {
  it('puts the encoded search text into each site search', () => {
    const links = quickLinks('  React & Node ')
    expect(links.map((l) => l.name)).toEqual(['Bdjobs', 'Skill.jobs', 'LinkedIn', 'Wellfound', 'Workable'])
    expect(links[0].url).toBe('https://bdjobs.com/h/jobs?fcatId=8&txtsearch=React%20%26%20Node')
    expect(links[2].url).toContain('keywords=React%20%26%20Node&location=Bangladesh')
    for (const l of links) expect(l.url.startsWith('https://')).toBe(true)
  })

  it('falls back to a software engineer search', () => {
    expect(quickLinks('')[0].url).toBe('https://bdjobs.com/h/jobs?fcatId=8')
    expect(quickLinks('')[1].url).toBe('https://skill.jobs/browse-jobs?search=software%20engineer')
  })
})

describe('bank and government links', () => {
  it('searches bank IT jobs, adding "bank" to the user query', () => {
    const links = bankQuickLinks('')
    expect(links[0].url).toBe('https://erecruitment.bb.org.bd/')
    expect(links[1].url).toBe('https://bdjobs.com/h/jobs?fcatId=8&txtsearch=bank')
    expect(bankQuickLinks('Oracle DBA')[2].url).toContain('keywords=Oracle%20DBA%20bank')
  })

  it('groups every link and uses https only', () => {
    const groups = quickLinkGroups('java')
    expect(groups.map((g) => g.title)).toEqual(['IT jobs, all industries', 'Banks (IT)', 'Government'])
    for (const g of groups) for (const l of g.links) expect(l.url.startsWith('https://')).toBe(true)
  })
})
