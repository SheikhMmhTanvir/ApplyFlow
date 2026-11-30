/**
 * End-to-end smoke test: drives the real UI against a running backend.
 *
 *   BASE_URL=http://localhost:5173 CV_PATH=./sample-cv.pdf node e2e/smoke.mjs
 *
 * Requires Playwright (npx playwright install chromium) and a backend started in demo mode
 * with an empty database. Screenshots are written to e2e/screenshots/.
 */
import { mkdirSync } from 'node:fs'
import { chromium } from 'playwright'

const BASE = process.env.BASE_URL ?? 'http://localhost:5173'
const CV = process.env.CV_PATH
const OUT = new URL('./screenshots/', import.meta.url).pathname
mkdirSync(OUT, { recursive: true })

const results = []
const consoleErrors = []
const step = async (name, fn) => {
  try {
    await fn()
    results.push(['PASS', name])
  } catch (err) {
    results.push(['FAIL', name, String(err).split('\n').slice(0, 3).join(' / ') + ' @ ' + page.url()])
    await page.screenshot({ path: `${OUT}FAIL-${name.replace(/\W+/g, '-')}.png`, fullPage: true }).catch(() => {})
  }
}

const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {})
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true })
const page = await context.newPage()
page.on('console', (m) => m.type() === 'error' && consoleErrors.push(m.text()))
page.on('pageerror', (e) => consoleErrors.push(String(e)))
const toast = (text) => page.locator('[data-sonner-toast]', { hasText: text }).first().waitFor({ timeout: 15000 })
// Routes are lazy-loaded inside a router transition, so the old page can stay interactive for a moment.
// The URL updates before the new page renders, so wait for its heading too.
const nav = async (name, path, heading) => {
  await page.getByRole('link', { name }).click()
  await page.waitForURL((u) => u.pathname === path)
  await page.getByRole('heading', { level: 1, name: heading }).waitFor()
}
const shot = (name) => page.screenshot({ path: `${OUT}${name}.png`, fullPage: true })

await step('dashboard loads with empty state', async () => {
  await page.goto(BASE)
  await page.getByRole('heading', { name: 'Dashboard' }).waitFor()
  await page.getByText('Jobs discovered').waitFor()
  await shot('01-dashboard-empty')
})

await step('profile form saves verified data', async () => {
  await page.getByRole('link', { name: 'Candidate Profile' }).click()
  await page.getByLabel('Full name').fill('Test Candidate')
  await page.getByLabel('Email').fill('not-an-email')
  await page.getByRole('button', { name: 'Save profile' }).first().click()
  await page.getByText('Invalid email').waitFor()
  await page.getByLabel('Email').fill('test.candidate@example.com')
  await page.getByLabel('Skills', { exact: true }).fill('Python, FastAPI, Django, SQL, PostgreSQL, Git')
  await page.getByLabel('Preferred job titles').fill('Python Backend Developer, Software Engineer Intern, Junior Software Engineer')
  await page.getByLabel('Preferred locations').fill('Chattogram, Dhaka, Remote')
  await page.getByLabel('CGPA').fill('3.62/4.00')
  await page.getByLabel('Internship').check()
  await page.getByLabel('Full-time').check()
  await page.getByLabel('Availability').fill('immediately')
  await page.getByRole('button', { name: 'Add' }).nth(1).click() // projects
  await page.locator('#prj-0-name').fill('Task API')
  await page.locator('#prj-0-tech').fill('FastAPI, PostgreSQL')
  await page.getByRole('button', { name: 'Save profile' }).first().click()
  await toast('Profile saved')
  await shot('02-profile')
})

if (CV) {
  await step('resume upload and parse', async () => {
    await page.getByRole('link', { name: 'Resume Manager' }).click()
    await page.getByLabel('Resume file').setInputFiles(CV)
    await toast('Resume uploaded')
    await page.getByText('Parsed').first().waitFor()
    await page.getByLabel('CGPA (exactly as on your CV)').waitFor()
    await shot('03-resumes')
  })
}

await step('sync jobs from dashboard', async () => {
  await page.getByRole('link', { name: 'Dashboard' }).click()
  await page.getByRole('button', { name: 'Sync jobs now' }).click()
  await toast('Synced')
  await page.getByText('High-scoring opportunities').waitFor()
  await shot('04-dashboard-synced')
})

await step('job discovery search, filter and save', async () => {
  await page.getByRole('link', { name: 'Job Discovery' }).click()
  await page.getByTestId('job-card').first().waitFor()
  await page.getByLabel('Search jobs').fill('FastAPI')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await page.getByRole('group', { name: 'Work arrangement' }).getByRole('button', { name: 'Remote' }).click()
  await page.waitForTimeout(800)
  const cards = await page.getByTestId('job-card').count()
  if (cards < 1) throw new Error('no results for FastAPI + remote')
  await page.getByTestId('job-card').first().getByRole('button', { name: 'Save' }).click()
  await toast('Saved to your application tracker')
  await shot('05-jobs')
})

await step('job details and match calculation', async () => {
  await page.getByTestId('job-card').first().getByRole('link').first().click()
  await page.getByText('Match analysis').waitFor()
  await page.getByRole('button', { name: /Recalculate|Calculate match/ }).click()
  await page.getByText('Matched skills').waitFor()
  await shot('06-job-detail')
})

await step('matches page', async () => {
  await page.getByRole('link', { name: 'Job Matches' }).click()
  await page.getByRole('table').waitFor()
  await page.getByRole('row').nth(2).getByRole('button', { name: 'Save' }).click()
  await toast('Saved to your application tracker')
  await shot('07-matches')
})

await step('tracker: open card, add note, generate documents', async () => {
  await page.getByRole('link', { name: 'Application Tracker' }).click()
  await page.getByTestId('column-saved').getByRole('button').first().click()
  await page.getByLabel('Add a note').fill('Recruiter is responsive')
  await page.getByRole('button', { name: 'Save note' }).click()
  await toast('Application updated')
  await page.getByRole('button', { name: 'Generate all documents' }).click()
  await toast('Resume, cover letter and answers generated')
  await shot('08-tracker-dialog')
  await page.getByRole('button', { name: 'Close' }).click()
})

await step('cover letter: generate, approve, download', async () => {
  await nav('Cover Letters', '/cover-letters', 'Cover Letter Generator')
  await page.getByLabel('Select application').selectOption({ index: 1 })
  await page.getByLabel('Tone').selectOption('technical')
  await page.getByRole('button', { name: 'Generate cover letter' }).click()
  await toast('Generated')
  await page.getByRole('button', { name: 'Approve for use' }).click()
  await toast('Approved')
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'PDF' }).click()])
  if (!download.suggestedFilename().endsWith('.pdf')) throw new Error('unexpected download ' + download.suggestedFilename())
  await shot('09-cover-letter')
})

await step('resume tailoring page', async () => {
  await nav('AI Resume Tailoring', '/tailoring', 'AI Resume Tailoring')
  await page.getByLabel('Select application').selectOption({ index: 1 })
  await page.getByRole('button', { name: 'Generate tailored resume' }).click()
  await toast('Generated')
  await page.getByText('What was tailored').waitFor()
  await page.getByRole('button', { name: /Move .* down/ }).first().click()
  await page.getByRole('button', { name: 'Save edits' }).click()
  await toast('Saved')
  await shot('10-tailoring')
})

await step('question assistant page', async () => {
  await nav('Question Assistant', '/answers', 'Application Question Assistant')
  await page.getByLabel('Select application').selectOption({ index: 1 })
  await page.getByRole('button', { name: 'Prepare answers' }).click()
  await toast('Generated')
  await page.getByLabel('When can you join?').waitFor()
  await shot('11-answers')
})

await step('submission requires confirmation', async () => {
  await page.getByRole('link', { name: 'Application Tracker' }).click()
  await page.getByTestId('job-card').count()
  await page.locator('[data-testid^="column-"] button').first().click()
  await page.getByRole('button', { name: 'I have submitted this application' }).click()
  await page.getByRole('button', { name: 'Yes, I submitted it' }).click()
  await toast('Marked as applied')
  await page.getByRole('button', { name: 'Close' }).click()
  await page.getByTestId('column-applied').getByRole('button').first().waitFor()
  await shot('12-tracker-board')
})

await step('automation center pipeline', async () => {
  await page.getByRole('link', { name: 'Automation Center' }).click()
  await page.getByRole('button', { name: /Run pipeline/ }).click()
  await toast('Automation finished')
  await page.getByText('Synchronization log').waitFor()
  await shot('13-automation')
})

await step('notifications', async () => {
  await page.getByRole('link', { name: /Notifications/ }).click()
  await page.getByRole('heading', { name: 'Notifications' }).waitFor()
  await shot('14-notifications')
})

await step('analytics', async () => {
  await page.getByRole('link', { name: 'Analytics' }).click()
  await page.getByText('Weekly activity').waitFor()
  await page.locator('.recharts-surface').first().waitFor()
  await shot('15-analytics')
})

await step('settings and dark theme', async () => {
  await page.getByRole('link', { name: 'Settings' }).click()
  await page.getByLabel(/Skills \(/).fill('50')
  await page.getByRole('button', { name: 'Save settings' }).click()
  await toast('Settings saved')
  await page.getByRole('button', { name: 'Switch to dark theme' }).first().click()
  await page.getByRole('link', { name: 'Dashboard' }).click()
  await page.getByText('High-scoring opportunities').waitFor()
  await shot('16-dashboard-dark')
})

await step('mobile layout', async () => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: 'Open menu' }).click()
  await page.getByRole('link', { name: 'Job Discovery' }).click()
  await page.getByTestId('job-card').first().waitFor()
  await shot('17-mobile-jobs')
})

await browser.close()
for (const r of results) console.log(r.join(' | '))
const relevantErrors = consoleErrors.filter((e) => !/Failed to load resource: the server responded with a status of (403|409|422)/.test(e))
console.log(`console errors: ${relevantErrors.length}`)
relevantErrors.slice(0, 10).forEach((e) => console.log('  ' + e))
const failed = results.filter((r) => r[0] === 'FAIL').length
console.log(`${results.length - failed} passed, ${failed} failed`)
process.exit(failed || relevantErrors.length ? 1 : 0)
