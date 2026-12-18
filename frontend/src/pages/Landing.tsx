/** Public landing page: what ApplyFlow is, how it works, who it is for, and a way to sign up. */
import { useQuery } from '@tanstack/react-query'
import {
  ArrowRight,
  BellRing,
  Check,
  Clock,
  Copy,
  Layers,
  Lock,
  MapPin,
  FileText,
  KanbanSquare,
  Menu,
  Moon,
  Search,
  ShieldCheck,
  Sparkles,
  Sun,
  Target,
  UserRound,
  X,
} from 'lucide-react'
import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useTheme } from '@/hooks/theme'
import { api } from '@/lib/api'
import { useAuth, usePublicConfig } from '@/lib/auth'
import { cn, label, relativeTime } from '@/lib/utils'

interface PublicStats { active_jobs: number; companies: number; new_this_week: number; sources: number }
interface PublicJob {
  title: string
  company: string
  location: string
  remote_type: string
  employment_type: string
  experience_level: string
  posted_at: string | null
  discovered_at: string | null
  skills: string[]
}

const usePublicStats = () => useQuery({ queryKey: ['public', 'stats'], queryFn: () => api.get<PublicStats>('/public/stats'), staleTime: 5 * 60_000, retry: false })
const useLatestJobs = () => useQuery({ queryKey: ['public', 'latest-jobs'], queryFn: () => api.get<{ items: PublicJob[] }>('/public/latest-jobs'), staleTime: 5 * 60_000, retry: false })

/** Real numbers only. Below this many jobs the counters would undersell the site, so they stay hidden. */
const MIN_JOBS_TO_SHOW = 20
const YEAR = new Date().getFullYear()
const fmt = (n: number) => new Intl.NumberFormat('en').format(n)

const NAV = [
  { href: '#latest-jobs', label: 'Latest jobs' },
  { href: '#how-it-works', label: 'How it works' },
  { href: '#features', label: 'Features' },
  { href: '#about', label: 'About' },
  { href: '#faq', label: 'FAQ' },
]

const SOURCES = ['Greenhouse', 'Lever', 'Ashby', 'Workable', 'SmartRecruiters', 'Remotive', 'RSS feeds', 'Company career pages']

const PAINS = [
  { icon: Layers, title: '20 tabs open, every single day', text: 'Bdjobs, LinkedIn, company career pages, remote boards, Facebook groups. Checking them all eats your evenings.' },
  { icon: Clock, title: 'The perfect job closed yesterday', text: 'You found it two days too late. Early applicants get noticed first, and late ones often never hear back.' },
  { icon: Copy, title: 'Same CV sent to every job', text: 'Rewriting your resume for each role takes hours, so most people don\'t, and recruiters can tell.' },
]

const BEFORE_AFTER: [string, string][] = [
  ['Open dozens of job sites every day', 'One list with new jobs from all of them'],
  ['Guess if you are a good fit', 'A 0 to 100 match score with the reasons'],
  ['One generic CV for every job', 'A tailored resume and cover letter in minutes'],
  ['Deadlines and follow-ups in your head', 'A tracker that reminds you on time'],
]

const STEPS = [
  { icon: UserRound, title: 'Tell us about you', text: 'Upload your CV once. ApplyFlow reads your skills, education and projects, and you check that everything is right.' },
  { icon: Search, title: 'Get matched jobs', text: 'We collect new jobs from many sites every few hours and give each one a score from 0 to 100 against your profile.' },
  { icon: FileText, title: 'Apply with confidence', text: 'Get a tailored resume and cover letter for the job, apply on the company site, and track every step until the offer.' },
]

const FEATURES = [
  { icon: Search, title: 'One search, many sites', text: 'Company career pages and remote job boards in a single list, with duplicates removed and closed jobs marked.' },
  { icon: Target, title: 'Explainable match score', text: 'See which skills you have, which are missing, and why a job scored the way it did. No black box.' },
  { icon: Sparkles, title: 'Tailored resume and cover letter', text: 'Documents built only from your real experience. A truthfulness check blocks anything you did not write.' },
  { icon: KanbanSquare, title: 'Application tracker', text: 'A drag and drop board from Saved to Offer, with notes, deadlines, interview dates and full history.' },
  { icon: BellRing, title: 'Reminders that matter', text: 'New strong matches, deadlines, follow-ups and interviews, so nothing slips through.' },
  { icon: ShieldCheck, title: 'Private by default', text: 'Your profile, CVs and applications are visible only to you. We never ask for your job portal passwords.' },
]

const PROMISES = [
  'Never applies to a job without your confirmation',
  'Never applies twice to the same job',
  'Never invents skills, jobs or results on your CV',
  'Never scrapes sites that forbid it',
]

const FAQ = [
  { q: 'Is ApplyFlow free?', a: 'Yes. Creating an account and using the job search, tracker and documents is free. AI writing help has a fair daily limit per person.' },
  { q: 'Who is it for?', a: 'Students, fresh graduates and junior developers looking for software, Python, web and data jobs in Bangladesh or remote. Anyone can use it, and every preference can be changed.' },
  { q: 'Does it apply to jobs for me?', a: 'No, not on its own. ApplyFlow prepares everything and opens the application, but you always review and submit it yourself.' },
  { q: 'Where do the jobs come from?', a: 'From public job APIs and feeds that companies and job boards publish, such as Greenhouse, Lever, Ashby, Workable, SmartRecruiters and Remotive. Sites that forbid copying are shown as quick links instead.' },
  { q: 'Is my data safe?', a: 'Your profile, CVs and applications are private to your account, and you can download or delete everything at any time from your account page.' },
]

function Section({ id, eyebrow, title, intro, children, className }: { id?: string; eyebrow: string; title: string; intro?: string; children: ReactNode; className?: string }) {
  return (
    <section id={id} className={cn('scroll-mt-20 px-4 py-16 sm:py-24', className)}>
      <div className="mx-auto max-w-6xl">
        <div className="mx-auto mb-12 max-w-2xl text-center">
          <p className="text-sm font-semibold uppercase tracking-wider text-primary">{eyebrow}</p>
          <h2 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">{title}</h2>
          {intro && <p className="mt-4 text-lg text-muted-foreground">{intro}</p>}
        </div>
        {children}
      </div>
    </section>
  )
}

/** A static picture of the app, so visitors see what they get before signing up. The jobs are examples. */
function ProductPreview() {
  const jobs = [
    { title: 'Junior Python Developer', company: 'Example Tech, Dhaka', score: 92, tags: ['Python', 'Django', 'REST'] },
    { title: 'Backend Intern (Remote)', company: 'Example Labs, Remote', score: 84, tags: ['FastAPI', 'SQL'] },
    { title: 'Associate Software Engineer', company: 'Example Soft, Chattogram', score: 71, tags: ['Python', 'Docker'] },
  ]
  const tone = (s: number) => (s >= 85 ? 'bg-success/15 text-success' : s >= 75 ? 'bg-primary/15 text-primary' : 'bg-warning/20 text-amber-700 dark:text-warning')
  return (
    <div aria-hidden className="relative">
      <div className="absolute -inset-6 -z-10 rounded-[2rem] bg-gradient-to-tr from-primary/25 via-primary/5 to-transparent blur-2xl" />
      <div className="rounded-2xl border bg-card p-4 shadow-xl sm:p-5">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <p className="text-sm font-semibold">Your top matches</p>
            <p className="text-xs text-muted-foreground">Updated a few minutes ago</p>
          </div>
          <span className="rounded-full bg-accent px-2.5 py-1 text-xs font-medium text-accent-foreground">12 new today</span>
        </div>
        <ul className="grid gap-3">
          {jobs.map((j) => (
            <li key={j.title} className="flex items-center gap-3 rounded-xl border bg-background/60 p-3">
              <span className={cn('grid size-11 shrink-0 place-items-center rounded-lg text-sm font-bold', tone(j.score))}>{j.score}</span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">{j.title}</p>
                <p className="truncate text-xs text-muted-foreground">{j.company}</p>
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {j.tags.map((t) => (
                    <span key={t} className="rounded bg-secondary px-1.5 py-0.5 text-[10px] font-medium text-secondary-foreground">{t}</span>
                  ))}
                </div>
              </div>
            </li>
          ))}
        </ul>
        <div className="mt-4 grid grid-cols-3 gap-2 text-center">
          {[['Saved', 8], ['Applied', 5], ['Interview', 2]].map(([label, n]) => (
            <div key={label} className="rounded-lg bg-muted p-2">
              <p className="text-lg font-bold">{n}</p>
              <p className="text-[11px] text-muted-foreground">{label}</p>
            </div>
          ))}
        </div>
      </div>
      <p className="mt-3 text-center text-xs text-muted-foreground">Example data</p>
    </div>
  )
}

function HeroSignup({ signupsClosed }: { signupsClosed: boolean }) {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  if (signupsClosed) {
    return (
      <div className="mt-8">
        <Button asChild size="lg"><Link to="/login">Sign in <ArrowRight /></Link></Button>
        <p className="mt-3 text-sm text-muted-foreground">New sign-ups are paused at the moment. Please check back soon.</p>
      </div>
    )
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    navigate(email ? `/register?email=${encodeURIComponent(email)}` : '/register')
  }
  return (
    <form onSubmit={submit} className="mt-8 flex max-w-lg flex-col gap-2 sm:flex-row" aria-label="Create your free account">
      <label htmlFor="hero-email" className="sr-only">Your email</label>
      <Input id="hero-email" type="email" autoComplete="email" placeholder="you@example.com" value={email} onChange={(e) => setEmail(e.target.value)} className="h-12 text-base sm:flex-1" />
      <Button type="submit" size="lg" className="h-12 px-6 text-base">Get started free <ArrowRight /></Button>
    </form>
  )
}

function StatsBand({ stats }: { stats: PublicStats }) {
  const items = [
    { value: stats.active_jobs, label: 'open jobs right now' },
    { value: stats.companies, label: 'companies hiring' },
    { value: stats.new_this_week, label: 'new jobs this week' },
    { value: stats.sources, label: 'job sources checked' },
  ].filter((i) => i.value > 0)
  return (
    <ul className="mx-auto grid max-w-5xl grid-cols-2 gap-6 text-center md:grid-cols-4">
      {items.map((i) => (
        <li key={i.label}>
          <p className="text-3xl font-extrabold tracking-tight text-foreground sm:text-4xl">{fmt(i.value)}{i.label.startsWith('job sources') ? '' : '+'}</p>
          <p className="mt-1 text-sm text-muted-foreground">{i.label}</p>
        </li>
      ))}
    </ul>
  )
}

/** Real newest jobs. The match score is locked behind a free account: the reason to sign up is right there. */
function LatestJobs({ jobs, cta }: { jobs: PublicJob[]; cta: ReactNode }) {
  return (
    <div className="mx-auto max-w-4xl">
      <ul className="grid gap-3">
        {jobs.map((j, i) => (
          <li key={`${j.company}-${j.title}-${i}`} className="flex flex-col gap-3 rounded-xl border bg-card p-4 shadow-sm sm:flex-row sm:items-center">
            <div className="min-w-0 flex-1">
              <p className="font-semibold">{j.title}</p>
              <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
                {j.company && <span className="font-medium text-foreground/80">{j.company}</span>}
                {j.location && <span className="flex items-center gap-1"><MapPin className="size-3.5" />{j.location}</span>}
                {j.remote_type !== 'unknown' && !j.location.toLowerCase().includes(j.remote_type) && <span>{label(j.remote_type)}</span>}
                {(j.posted_at || j.discovered_at) && <span>{relativeTime(j.posted_at ?? j.discovered_at)}</span>}
              </p>
              {j.skills.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1">
                  {j.skills.map((t) => <span key={t} className="rounded bg-secondary px-1.5 py-0.5 text-xs font-medium text-secondary-foreground">{t}</span>)}
                </div>
              )}
            </div>
            <div className="flex items-center gap-2 text-sm text-muted-foreground sm:flex-col sm:items-end sm:gap-1">
              <span className="flex items-center gap-1.5 rounded-lg border border-dashed px-2.5 py-1.5">
                <Lock className="size-3.5" /> Your match: <span className="select-none font-bold text-foreground blur-[5px]">??</span>
              </span>
            </div>
          </li>
        ))}
      </ul>
      <div className="mt-8 flex flex-col items-center gap-3 text-center">
        <p className="text-muted-foreground">See your match score, the full description and the apply link for every job.</p>
        {cta}
      </div>
    </div>
  )
}

export default function LandingPage() {
  const { user } = useAuth()
  const config = usePublicConfig()
  const stats = usePublicStats()
  const latest = useLatestJobs()
  const { theme, toggle } = useTheme()
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  const [scrolled, setScrolled] = useState(false)
  const signupsClosed = config.data ? !config.data.allow_signups : false
  const contact = config.data?.contact_email
  const showStats = (stats.data?.active_jobs ?? 0) >= MIN_JOBS_TO_SHOW
  const latestJobs = latest.data?.items ?? []

  useEffect(() => {
    document.title = 'ApplyFlow: every tech job in one place'
    // /about opens the page at the About section.
    if (location.pathname === '/about') document.getElementById('about')?.scrollIntoView()
    return () => { document.title = 'ApplyFlow' }
  }, [location.pathname])

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 600)
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  const ctaTo = user ? '/' : signupsClosed ? '/login' : '/register'
  const ctaText = user ? 'Open your dashboard' : signupsClosed ? 'Sign in' : 'Create your free account'
  const cta = (variant?: 'secondary') => (
    <Button asChild size="lg" variant={variant}><Link to={ctaTo}>{ctaText} <ArrowRight /></Link></Button>
  )

  return (
    <div className="min-h-full bg-background">
      <header className="sticky top-0 z-30 border-b bg-background/80 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4">
          <a href="#top" className="flex items-center gap-2">
            <img src="/favicon.svg" alt="" className="size-7" />
            <span className="text-lg font-semibold tracking-tight">ApplyFlow</span>
          </a>
          <nav aria-label="Sections" className="hidden items-center gap-6 text-sm text-muted-foreground lg:flex">
            {NAV.map((n) => <a key={n.href} href={n.href} className="hover:text-foreground">{n.label}</a>)}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <Button variant="ghost" size="icon" onClick={toggle} aria-label={theme === 'dark' ? 'Use light theme' : 'Use dark theme'}>
              {theme === 'dark' ? <Sun /> : <Moon />}
            </Button>
            {user ? (
              <Button asChild size="sm"><Link to="/">Dashboard</Link></Button>
            ) : (
              <>
                <Button asChild variant="ghost" size="sm" className="hidden sm:inline-flex"><Link to="/login">Sign in</Link></Button>
                {!signupsClosed && <Button asChild size="sm"><Link to="/register">Get started free</Link></Button>}
              </>
            )}
            <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Menu" aria-expanded={menuOpen} onClick={() => setMenuOpen((o) => !o)}>
              {menuOpen ? <X /> : <Menu />}
            </Button>
          </div>
        </div>
        {menuOpen && (
          <nav aria-label="Sections" className="grid gap-1 border-t px-4 py-3 text-sm lg:hidden">
            {NAV.map((n) => <a key={n.href} href={n.href} onClick={() => setMenuOpen(false)} className="rounded-md px-2 py-2 hover:bg-accent">{n.label}</a>)}
            {!user && <Link to="/login" className="rounded-md px-2 py-2 hover:bg-accent">Sign in</Link>}
          </nav>
        )}
      </header>

      <main id="top">
        {/* Hero */}
        <section className="relative overflow-hidden px-4 pb-16 pt-12 sm:pb-20 sm:pt-20">
          <div className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top,var(--accent),transparent_60%)]" />
          <div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-2">
            <div>
              <p className="inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1 text-xs font-medium text-muted-foreground">
                <span className="relative flex size-2"><span className="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-60" /><span className="relative inline-flex size-2 rounded-full bg-success" /></span>
                {stats.data && stats.data.new_this_week >= MIN_JOBS_TO_SHOW
                  ? `${fmt(stats.data.new_this_week)} new jobs added this week`
                  : 'Free for job seekers in Bangladesh and remote'}
              </p>
              <h1 className="mt-5 text-4xl font-extrabold tracking-tight sm:text-5xl lg:text-6xl">
                Find your next tech job <span className="text-primary">before everyone else does.</span>
              </h1>
              <p className="mt-5 max-w-xl text-lg text-muted-foreground">
                Stop checking dozens of job sites. ApplyFlow brings tech jobs from career pages and remote boards into one list,
                shows how well each one fits your CV, and writes a tailored resume and cover letter for it.
              </p>
              {user ? <div className="mt-8">{cta()}</div> : <HeroSignup signupsClosed={signupsClosed} />}
              <ul className="mt-5 flex flex-wrap gap-x-5 gap-y-2 text-sm text-muted-foreground">
                {['Free, no card needed', 'Set up in 5 minutes', 'Delete your data any time'].map((t) => (
                  <li key={t} className="flex items-center gap-1.5"><Check className="size-4 text-success" /> {t}</li>
                ))}
              </ul>
              {!user && !signupsClosed && <p className="mt-4 text-sm text-muted-foreground">Already have an account? <Link to="/login" className="font-medium text-foreground underline">Sign in</Link></p>}
            </div>
            <ProductPreview />
          </div>
        </section>

        {/* Social proof: real numbers from the catalog, or the sources when it is still small */}
        <section aria-label="ApplyFlow in numbers" className="border-y bg-muted/40 px-4 py-10">
          {showStats && stats.data ? (
            <StatsBand stats={stats.data} />
          ) : (
            <div className="mx-auto max-w-6xl text-center">
              <p className="text-sm text-muted-foreground">Jobs collected from public job feeds and APIs, including</p>
              <ul className="mt-4 flex flex-wrap justify-center gap-x-8 gap-y-3 text-base font-semibold text-foreground/70">
                {SOURCES.map((s) => <li key={s}>{s}</li>)}
              </ul>
            </div>
          )}
        </section>

        {/* The problem, in the visitor's own words */}
        <Section eyebrow="Sound familiar?" title="Job hunting shouldn't be a second job" intro="Most job seekers lose hours every week to the same three problems.">
          <div className="grid gap-6 md:grid-cols-3">
            {PAINS.map((p) => (
              <div key={p.title} className="rounded-2xl border bg-card p-6 shadow-sm">
                <span className="grid size-11 place-items-center rounded-xl bg-destructive/10 text-destructive"><p.icon className="size-5" /></span>
                <h3 className="mt-4 text-lg font-semibold">{p.title}</h3>
                <p className="mt-2 text-muted-foreground">{p.text}</p>
              </div>
            ))}
          </div>
          <div className="mx-auto mt-12 max-w-4xl overflow-hidden rounded-2xl border bg-card shadow-sm">
            <div className="grid grid-cols-2 border-b bg-muted/50 text-sm font-semibold">
              <p className="p-4 text-muted-foreground">Without ApplyFlow</p>
              <p className="border-l p-4 text-primary">With ApplyFlow</p>
            </div>
            {BEFORE_AFTER.map(([before, after]) => (
              <div key={before} className="grid grid-cols-2 border-b text-sm last:border-b-0 sm:text-base">
                <p className="flex items-start gap-2 p-4 text-muted-foreground"><X className="mt-0.5 size-4 shrink-0 text-destructive" />{before}</p>
                <p className="flex items-start gap-2 border-l p-4 font-medium"><Check className="mt-0.5 size-4 shrink-0 text-success" />{after}</p>
              </div>
            ))}
          </div>
        </Section>

        {latestJobs.length >= 3 && (
          <Section id="latest-jobs" eyebrow="Just added" title="The newest jobs in ApplyFlow" intro="A few of the newest jobs in ApplyFlow. Sign up to see all of them and how well each one fits you." className="bg-muted/40">
            <LatestJobs jobs={latestJobs.slice(0, 6)} cta={cta()} />
          </Section>
        )}

        <Section id="how-it-works" eyebrow="How it works" title="From CV to offer in three steps" intro="Set it up once in about five minutes. After that, new matching jobs come to you." className={latestJobs.length >= 3 ? undefined : 'bg-muted/40'}>
          <ol className="grid gap-6 md:grid-cols-3">
            {STEPS.map((s, i) => (
              <li key={s.title} className="relative rounded-2xl border bg-card p-6 shadow-sm">
                <span className="absolute right-5 top-5 text-4xl font-extrabold text-primary/15">{i + 1}</span>
                <span className="grid size-11 place-items-center rounded-xl bg-primary/10 text-primary"><s.icon className="size-5" /></span>
                <h3 className="mt-4 text-lg font-semibold">{s.title}</h3>
                <p className="mt-2 text-muted-foreground">{s.text}</p>
              </li>
            ))}
          </ol>
          <div className="mt-10 flex justify-center">{cta()}</div>
        </Section>

        <Section id="features" eyebrow="Features" title="Everything your job search needs" intro="Built to save you hours every week, without giving up control." className={latestJobs.length >= 3 ? 'bg-muted/40' : undefined}>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f) => (
              <div key={f.title} className="rounded-2xl border bg-card p-6 shadow-sm">
                <f.icon className="size-6 text-primary" />
                <h3 className="mt-4 font-semibold">{f.title}</h3>
                <p className="mt-2 text-sm text-muted-foreground">{f.text}</p>
              </div>
            ))}
          </div>
        </Section>

        <Section id="about" eyebrow="About ApplyFlow" title="Built by job seekers, for job seekers">
          <div className="grid items-start gap-10 lg:grid-cols-2">
            <div className="grid gap-4 text-lg leading-relaxed text-muted-foreground">
              <p>
                Looking for a first tech job in Bangladesh means opening dozens of sites every day: local job boards, company career pages,
                remote boards and Facebook groups. Good jobs get missed, deadlines pass, and every application needs a new CV.
              </p>
              <p>
                ApplyFlow started as a tool to fix that for ourselves. It brings the jobs to one place, tells you honestly how well you fit,
                and does the boring parts of applying, while you keep the final say on everything that goes out with your name on it.
              </p>
              <p>
                It is made for students, fresh graduates and junior developers looking for Python, backend, web and data roles in Dhaka,
                Chattogram and remote, but anyone can use it.
              </p>
              {contact && <p className="text-base">Questions or ideas? Write to us at <a className="font-medium text-foreground underline" href={`mailto:${contact}`}>{contact}</a>.</p>}
            </div>
            <div className="rounded-2xl border bg-card p-6 shadow-sm">
              <h3 className="flex items-center gap-2 font-semibold"><ShieldCheck className="size-5 text-primary" /> Our promise to you</h3>
              <ul className="mt-4 grid gap-3">
                {PROMISES.map((p) => (
                  <li key={p} className="flex items-start gap-3"><Check className="mt-0.5 size-5 shrink-0 text-success" /> <span>{p}</span></li>
                ))}
              </ul>
              <p className="mt-5 text-sm text-muted-foreground">
                Read the <Link to="/privacy" className="underline">privacy policy</Link> and <Link to="/terms" className="underline">terms of use</Link>.
              </p>
            </div>
          </div>
        </Section>

        <Section id="faq" eyebrow="FAQ" title="Questions people ask" className="bg-muted/40">
          <div className="mx-auto grid max-w-3xl gap-3">
            {FAQ.map((f) => (
              <details key={f.q} className="group rounded-xl border bg-card p-5 shadow-sm">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium">
                  {f.q}
                  <span className="text-xl text-muted-foreground transition-transform group-open:rotate-45">+</span>
                </summary>
                <p className="mt-3 text-muted-foreground">{f.a}</p>
              </details>
            ))}
          </div>
        </Section>

        {/* Final call to action */}
        <section className="px-4 py-16 sm:py-24">
          <div className="mx-auto max-w-4xl rounded-3xl bg-primary px-6 py-12 text-center text-primary-foreground shadow-xl sm:px-12">
            <h2 className="text-3xl font-bold tracking-tight sm:text-4xl">Your next job is already posted somewhere.</h2>
            <p className="mx-auto mt-4 max-w-2xl text-lg opacity-90">
              Every day you wait, someone else applies first. Set up ApplyFlow in five minutes and let the right jobs come to you. It's free.
            </p>
            <div className="mt-8 flex flex-wrap justify-center gap-3">{cta('secondary')}</div>
          </div>
        </section>
      </main>

      <footer className="border-t px-4 py-8 pb-24 sm:pb-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 text-sm text-muted-foreground sm:flex-row">
          <div className="flex items-center gap-2">
            <img src="/favicon.svg" alt="" className="size-5" />
            <span>© {YEAR} ApplyFlow</span>
          </div>
          <nav aria-label="Footer" className="flex flex-wrap justify-center gap-5">
            <a href="#about" className="hover:text-foreground">About</a>
            <Link to="/privacy" className="hover:text-foreground">Privacy</Link>
            <Link to="/terms" className="hover:text-foreground">Terms</Link>
            {!user && <Link to="/login" className="hover:text-foreground">Sign in</Link>}
          </nav>
        </div>
      </footer>

      {/* On phones, keep the sign-up one tap away once the hero has scrolled off screen. */}
      {!user && !signupsClosed && (
        <div className={cn('fixed inset-x-0 bottom-0 z-30 border-t bg-background/95 p-3 backdrop-blur transition-transform sm:hidden', scrolled ? 'translate-y-0' : 'translate-y-full')}>
          <Button asChild className="h-11 w-full text-base"><Link to="/register">Get started free <ArrowRight /></Link></Button>
        </div>
      )}
    </div>
  )
}
