/**
 * Job sites ApplyFlow cannot pull from automatically (no public feed or API, and their
 * robots.txt or terms forbid scraping). We only open their own search page in a new tab.
 */
export interface QuickLink {
  name: string
  url: string
  note: string
}

const DEFAULT_QUERY = 'software engineer'

export function quickLinks(query: string): QuickLink[] {
  const q = query.trim() || DEFAULT_QUERY
  const enc = encodeURIComponent(q)
  return [
    { name: 'Bdjobs', url: `https://jobs.bdjobs.com/jobsearch.asp?txtsearch=${enc}`, note: 'Largest Bangladesh job board' },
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
