import { Moon, Sun } from 'lucide-react'
import { useEffect, useState } from 'react'

import { PageHeader } from '@/components/common'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { ErrorState, LoadingState } from '@/components/ui/states'
import { useTheme } from '@/hooks/theme'
import { useAuth } from '@/lib/auth'
import { useSettings, useUpdateSettings } from '@/lib/queries'
import { label } from '@/lib/utils'

const WEIGHT_KEYS = ['skills', 'title', 'location', 'experience'] as const

export default function SettingsPage() {
  const settings = useSettings()
  const update = useUpdateSettings()
  const { theme, toggle } = useTheme()
  const { isAdmin } = useAuth()
  const [weights, setWeights] = useState<Record<string, number>>({ skills: 45, title: 25, location: 15, experience: 15 })
  const [threshold, setThreshold] = useState(60)
  const [autoSave, setAutoSave] = useState(70)

  useEffect(() => {
    if (!settings.data) return
    setWeights(settings.data.match_weights)
    setThreshold(settings.data.match_threshold)
    setAutoSave(settings.data.auto_save_threshold)
  }, [settings.data])

  if (settings.isLoading) return <LoadingState rows={4} />
  if (settings.isError || !settings.data) return <ErrorState error={settings.error} onRetry={() => settings.refetch()} />
  const total = WEIGHT_KEYS.reduce((n, k) => n + (Number(weights[k]) || 0), 0)
  const runtime = settings.data.runtime

  return (
    <div className="grid gap-6">
      <PageHeader title="Settings" description="Your personal matching and notification preferences." />
      <Card>
        <CardHeader>
          <CardTitle>Match scoring weights</CardTitle>
          <CardDescription>Weights are normalized, so they do not need to add up to 100 (current total: {total}). Saving re-scores all jobs for you.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4">
          <div className="grid gap-3 sm:grid-cols-4">
            {WEIGHT_KEYS.map((k) => (
              <Field key={k} label={`${label(k)} (${total ? Math.round((100 * (Number(weights[k]) || 0)) / total) : 0}%)`} htmlFor={`w-${k}`}>
                <Input id={`w-${k}`} type="number" min={0} max={100} value={weights[k]} onChange={(e) => setWeights((w) => ({ ...w, [k]: Number(e.target.value) }))} />
              </Field>
            ))}
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Match threshold" htmlFor="s-threshold" hint="Jobs at or above this score count as matching and trigger notifications.">
              <Input id="s-threshold" type="number" min={0} max={100} value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} />
            </Field>
            <Field label="Auto-save threshold" htmlFor="s-autosave" hint="The automation pipeline saves jobs at or above this score.">
              <Input id="s-autosave" type="number" min={0} max={100} value={autoSave} onChange={(e) => setAutoSave(Number(e.target.value))} />
            </Field>
          </div>
          <div className="flex gap-2">
            <Button disabled={total <= 0} loading={update.isPending} onClick={() => update.mutate({ match_weights: weights as never, match_threshold: threshold, auto_save_threshold: autoSave })}>
              Save settings
            </Button>
            <Button variant="outline" onClick={() => setWeights({ skills: 45, title: 25, location: 15, experience: 15 })}>Reset to 45/25/15/15</Button>
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Email reminders</CardTitle>
          <CardDescription>Get deadline, interview and follow-up reminders by email as well as in the app. Needs a confirmed email address.</CardDescription>
        </CardHeader>
        <CardContent>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-[var(--primary)]"
              checked={!!settings.data.email_notifications}
              onChange={(e) => update.mutate({ email_notifications: e.target.checked })}
            />
            Email me reminders
          </label>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Appearance</CardTitle></CardHeader>
        <CardContent>
          <Button variant="outline" onClick={toggle}>{theme === 'dark' ? <Sun /> : <Moon />} Switch to {theme === 'dark' ? 'light' : 'dark'} theme</Button>
        </CardContent>
      </Card>
      {isAdmin && <Card>
        <CardHeader>
          <CardTitle>Runtime configuration</CardTitle>
          <CardDescription>Change these in the backend <code>.env</code> file and restart. Secrets are never sent to the browser.</CardDescription>
        </CardHeader>
        <CardContent>
          <dl className="grid gap-2 text-sm sm:grid-cols-2">
            {Object.entries(runtime).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between gap-2 rounded-md border px-3 py-2">
                <dt className="text-muted-foreground">{label(k)}</dt>
                <dd>{typeof v === 'boolean' ? <Badge className={v ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' : ''}>{v ? 'on' : 'off'}</Badge> : Array.isArray(v) ? v.join(', ') || '—' : String(v || '—')}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
      </Card>}
    </div>
  )
}
