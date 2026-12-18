/**
 * Job sites ApplyFlow cannot pull from automatically (no public feed or API, and their
 * robots.txt or terms forbid scraping, or a bot firewall blocks automated requests).
 * We only open their own search page in a new tab.
 */
export interface QuickLink {
  name: string
  url: string
  note: string
}

export interface QuickLinkGroup {
  title: string
  links: QuickLink[]
}

const DEFAULT_QUERY = 'software engineer'

/** Bdjobs moved its search to bdjobs.com/h/jobs; category 8 is IT/Telecommunication. */
const BDJOBS_IT = 'https://bdjobs.com/h/jobs?fcatId=8'

export function bdjobsItSearch(query: string): string {
  const q = query.trim()
  return q ? `${BDJOBS_IT}&txtsearch=${encodeURIComponent(q)}` : BDJOBS_IT
}

/** General IT job searches across every industry in Bangladesh. */
export function quickLinks(query: string): QuickLink[] {
  const q = query.trim() || DEFAULT_QUERY
  const enc = encodeURIComponent(q)
  return [
    { name: 'Bdjobs', url: bdjobsItSearch(query), note: 'IT/Telecommunication jobs on the largest Bangladesh job board' },
    { name: 'Skill.jobs', url: `https://skill.jobs/browse-jobs?search=${enc}`, note: 'Bangladesh IT and engineering jobs' },
    {
      name: 'LinkedIn',
      url: `https://www.linkedin.com/jobs/search/?keywords=${enc}&location=Bangladesh`,
      note: 'Where bKash and many Dhaka companies post',
    },
    { name: 'Wellfound', url: 'https://wellfound.com/location/bangladesh', note: 'Bangladesh startups' },
    { name: 'Workable', url: `https://jobs.workable.com/search?query=${enc}&location=Bangladesh`, note: 'Small Dhaka companies on Workable' },
  ]
}

/** IT roles at banks: Bangladesh Bank, state-owned banks and private banks. */
export function bankQuickLinks(query: string): QuickLink[] {
  const q = query.trim()
  const bankSearch = encodeURIComponent(q ? `${q} bank` : 'IT bank')
  return [
    {
      name: 'Bangladesh Bank',
      url: 'https://erecruitment.bb.org.bd/',
      note: "Bangladesh Bank and Bankers' Selection Committee circulars (state-owned banks), including IT / programmer posts",
    },
    {
      name: 'Bank IT on Bdjobs',
      url: bdjobsItSearch('bank'),
      note: 'Private banks (BRAC, EBL, City, DBBL and others) post most IT jobs on Bdjobs',
    },
    {
      name: 'Bank IT on LinkedIn',
      url: `https://www.linkedin.com/jobs/search/?keywords=${bankSearch}&location=Bangladesh`,
      note: 'Bank and fintech IT roles in Bangladesh',
    },
    { name: 'Citi Dhaka', url: 'https://jobs.citi.com/location/dhaka-jobs/287/1210997-1337179-1185241/4', note: 'Citibank jobs in Dhaka' },
  ]
}

/** Government job circulars (ministries, telecoms, power, state companies), many with IT posts. */
export function govtQuickLinks(): QuickLink[] {
  return [
    { name: 'Teletalk govt jobs', url: 'https://alljobs.teletalk.com.bd/', note: 'Every government circular that takes applications through Teletalk' },
    { name: 'BPSC', url: 'https://bpsc.teletalk.com.bd/', note: 'Bangladesh Public Service Commission (BCS and non-cadre posts)' },
  ]
}

export function quickLinkGroups(query: string): QuickLinkGroup[] {
  return [
    { title: 'IT jobs, all industries', links: quickLinks(query) },
    { title: 'Banks (IT)', links: bankQuickLinks(query) },
    { title: 'Government', links: govtQuickLinks() },
  ]
}
