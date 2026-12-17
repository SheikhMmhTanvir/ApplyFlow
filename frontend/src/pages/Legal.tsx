/** Privacy policy and terms of use. Plain-language templates: the operator should review them before launch. */
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { usePublicConfig } from '@/lib/auth'

const UPDATED = '17 December 2026'

function LegalShell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-3xl p-6">
      <Link to="/" className="mb-6 flex items-center gap-2">
        <img src="/favicon.svg" alt="" className="size-7" />
        <span className="text-lg font-semibold">ApplyFlow</span>
      </Link>
      <article className="grid gap-4 text-sm leading-relaxed [&_h2]:mt-4 [&_h2]:text-base [&_h2]:font-semibold [&_li]:ml-5 [&_li]:list-disc">
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="text-muted-foreground">Last updated: {UPDATED}</p>
        {children}
      </article>
      <nav aria-label="Legal" className="mt-10 flex gap-4 text-xs text-muted-foreground">
        <Link to="/privacy" className="hover:underline">Privacy</Link>
        <Link to="/terms" className="hover:underline">Terms</Link>
        <Link to="/login" className="hover:underline">Sign in</Link>
      </nav>
    </div>
  )
}

function useOperator() {
  const { data } = usePublicConfig()
  return { operator: data?.operator_name || 'The ApplyFlow operator', contact: data?.contact_email || '' }
}

function Contact() {
  const { contact } = useOperator()
  return contact ? <a className="underline" href={`mailto:${contact}`}>{contact}</a> : <span>the contact address shown on this site</span>
}

export function PrivacyPage() {
  const { operator } = useOperator()
  return (
    <LegalShell title="Privacy policy">
      <p>{operator} runs ApplyFlow, a free tool that collects job posts from public sources and helps you track and prepare job applications. This page explains what we store and why.</p>
      <h2>What we store</h2>
      <ul>
        <li><b>Account:</b> your email address and a securely hashed password (we never see or store your actual password).</li>
        <li><b>Profile and CVs:</b> what you type into your profile and the CV files you upload, plus the text we extract from them.</li>
        <li><b>Your job search:</b> saved jobs, application statuses, notes, generated cover letters and answers, reminders and settings.</li>
        <li><b>Technical data:</b> sign-in sessions (with your browser's user-agent), the number of AI requests you make per day, and server logs kept for security and debugging.</li>
      </ul>
      <h2>How we use it</h2>
      <ul>
        <li>To show you matching jobs and keep your applications organised. Matching runs on our server.</li>
        <li>When you use AI writing help, the relevant parts of your profile and the job post are sent to our AI provider (for example Groq) to produce a draft. They process it to return the text and do not get your password or email login.</li>
        <li>To send you account emails (confirmation, password reset) and, only if you switch it on, reminder emails.</li>
      </ul>
      <p>We do not sell your data, show ads, or share your CV with employers. ApplyFlow never submits an application without your explicit confirmation.</p>
      <h2>Who else processes data</h2>
      <p>The service runs on hosting providers (for example Vercel, Render and Neon), may store CV files with a storage provider (for example Cloudflare R2) and sends email through an email provider (for example Resend or Brevo). They only process data to provide their service to us.</p>
      <h2>Your choices</h2>
      <ul>
        <li>Download everything we store about you from <b>Account → Download my data</b>.</li>
        <li>Delete your account at any time from <b>Account → Delete account</b>. This permanently removes your profile, CVs, applications and settings.</li>
        <li>Turn reminder emails on or off in Settings.</li>
      </ul>
      <h2>Security</h2>
      <p>Connections use HTTPS, passwords are hashed with scrypt, sign-in cookies are httpOnly, and each user can only access their own data. No system is perfectly secure, so please do not upload documents you would not want to share with a job portal.</p>
      <h2>Contact</h2>
      <p>Questions or requests: <Contact />.</p>
    </LegalShell>
  )
}

export function TermsPage() {
  const { operator } = useOperator()
  return (
    <LegalShell title="Terms of use">
      <p>By creating an account you agree to these terms. ApplyFlow is provided by {operator} free of charge.</p>
      <h2>The service</h2>
      <ul>
        <li>ApplyFlow shows job posts collected from public sources. We do not employ anyone, we cannot guarantee that a job is still open, and job details come from the original site, so always check the employer's page before applying.</li>
        <li>Match scores and AI drafts are suggestions. You are responsible for what you send to employers; review every document before using it.</li>
        <li>Free accounts have fair-use limits, such as a daily number of AI requests. We may change limits or features.</li>
      </ul>
      <h2>Your responsibilities</h2>
      <ul>
        <li>Give truthful information about yourself and only upload documents you have the right to use.</li>
        <li>Keep your password safe. One account per person.</li>
        <li>Do not misuse the service: no scraping, attacks, automated sign-ups, or attempts to access other people's data.</li>
      </ul>
      <p>We may suspend accounts that break these rules.</p>
      <h2>No warranty</h2>
      <p>The service is provided "as is", without warranties. To the extent the law allows, we are not liable for lost opportunities, data loss or indirect damages. Keep your own copy of important documents.</p>
      <h2>Ending your account</h2>
      <p>You can delete your account at any time. We may stop the service with reasonable notice where possible.</p>
      <h2>Changes</h2>
      <p>We may update these terms; the date above shows the latest version. Contact: <Contact />.</p>
    </LegalShell>
  )
}
