import { ExternalLink, Globe, Search } from 'lucide-react'
import { useMemo, useState } from 'react'

import { PageHeader } from '@/components/common'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { EmptyState } from '@/components/ui/states'
import {
  bdjobsCompanyUrl,
  CATEGORY_LABELS,
  CATEGORY_ORDER,
  COMPANIES,
  filterCompanies,
  linkedinJobsUrl,
  type Company,
  type CompanyCategory,
} from '@/lib/companies'

function OutLink({ href, children, primary }: { href: string; children: React.ReactNode; primary?: boolean }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={
        primary
          ? 'inline-flex items-center gap-1 rounded-md bg-primary px-2.5 py-1 text-xs font-medium text-primary-foreground hover:opacity-90'
          : 'inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs hover:bg-accent'
      }
    >
      {children} <ExternalLink className="size-3" aria-hidden="true" />
    </a>
  )
}

function CompanyCard({ company }: { company: Company }) {
  return (
    <Card>
      <CardContent className="flex h-full flex-col gap-3 p-4">
        <div>
          <h3 className="font-semibold leading-tight">{company.name}</h3>
          <p className="mt-1 text-sm text-muted-foreground">{company.note}</p>
        </div>
        <div className="mt-auto flex flex-wrap gap-1.5" aria-label={`${company.name} links`}>
          {company.careers && <OutLink href={company.careers} primary>Careers</OutLink>}
          <OutLink href={company.website}>
            <Globe className="size-3" aria-hidden="true" /> Website
          </OutLink>
          <OutLink href={linkedinJobsUrl(company.name)}>LinkedIn jobs</OutLink>
          <OutLink href={bdjobsCompanyUrl(company.name)}>Bdjobs</OutLink>
        </div>
      </CardContent>
    </Card>
  )
}

export default function CompaniesPage() {
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState<CompanyCategory | 'all'>('all')
  const shown = useMemo(() => filterCompanies(COMPANIES, query, category), [query, category])
  const counts = useMemo(() => {
    const byCat = filterCompanies(COMPANIES, query, 'all')
    return Object.fromEntries(CATEGORY_ORDER.map((c) => [c, byCat.filter((x) => x.category === c).length])) as Record<CompanyCategory, number>
  }, [query])
  const sections = CATEGORY_ORDER.filter((c) => category === 'all' || c === category)
    .map((c) => ({ cat: c, items: shown.filter((x) => x.category === c) }))
    .filter((s) => s.items.length > 0)

  const chip = (value: CompanyCategory | 'all', text: string, n: number) => (
    <button
      type="button"
      key={value}
      aria-pressed={category === value}
      onClick={() => setCategory(value)}
      className={`rounded-full border px-3 py-1 text-xs transition-colors ${category === value ? 'border-primary bg-primary text-primary-foreground' : 'hover:bg-accent'}`}
    >
      {text} <span className="opacity-70">({n})</span>
    </button>
  )

  return (
    <div>
      <PageHeader
        title="Company Directory"
        description="Bangladesh software, IT, telecom, bank and government employers in one place, with their careers page, website and job searches."
      />
      <div className="mb-4 flex flex-col gap-3">
        <div className="relative max-w-md">
          <Search className="absolute left-2.5 top-2.5 size-4 text-muted-foreground" aria-hidden="true" />
          <Input
            aria-label="Search companies"
            placeholder="Search: name, bank, fintech, Java..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="pl-8"
          />
        </div>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Category">
          {chip('all', 'All', CATEGORY_ORDER.reduce((n, c) => n + counts[c], 0))}
          {CATEGORY_ORDER.map((c) => chip(c, CATEGORY_LABELS[c], counts[c]))}
        </div>
      </div>

      {sections.length === 0 ? (
        <EmptyState title="No companies match" description="Try another name or clear the search." />
      ) : (
        <div className="flex flex-col gap-8">
          {sections.map((s) => (
            <section key={s.cat} aria-labelledby={`cat-${s.cat}`}>
              <h2 id={`cat-${s.cat}`} className="mb-3 flex items-center gap-2 text-lg font-semibold">
                {CATEGORY_LABELS[s.cat]} <Badge>{s.items.length}</Badge>
              </h2>
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {s.items.map((c) => <CompanyCard key={c.name} company={c} />)}
              </div>
            </section>
          ))}
        </div>
      )}

      <p className="mt-8 text-xs text-muted-foreground">
        Many banks and companies post jobs only on Bdjobs or LinkedIn, so every card links to both, even when a careers page moves.
        For more software firms, see the{' '}
        <a href="https://basis.org.bd" target="_blank" rel="noopener noreferrer" className="underline">BASIS member list</a>.
      </p>
    </div>
  )
}
