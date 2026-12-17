import { Download, KeyRound, LogOut, ShieldCheck, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'

import { PageHeader } from '@/components/common'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { api, errorMessage } from '@/lib/api'
import { useAuth, useChangePassword, useDeleteAccount, useLogout, useResendVerification } from '@/lib/auth'
import { MIN_PASSWORD } from '@/pages/auth/AuthPages'

async function downloadExport() {
  const data = await api.get<unknown>('/account/export')
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
  const a = document.createElement('a')
  a.href = url
  a.download = 'applyflow-my-data.json'
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

export default function AccountPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const logout = useLogout()
  const resend = useResendVerification()
  const change = useChangePassword()
  const del = useDeleteAccount()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [delPassword, setDelPassword] = useState('')
  const [delConfirm, setDelConfirm] = useState('')
  const [exporting, setExporting] = useState(false)
  if (!user) return null

  const submitChange = (e: FormEvent) => {
    e.preventDefault()
    if (next.length < MIN_PASSWORD) return void toast.error(`Use at least ${MIN_PASSWORD} characters.`)
    change.mutate(
      { current_password: current, new_password: next },
      {
        onSuccess: () => {
          setCurrent('')
          setNext('')
          toast.success('Password changed. Other devices were signed out.')
        },
        onError: (err) => toast.error(errorMessage(err)),
      },
    )
  }

  return (
    <div className="grid gap-6">
      <PageHeader title="Account" description="Your sign-in, email, data and account." />
      <Card>
        <CardHeader>
          <CardTitle>Signed in as {user.email}</CardTitle>
          <CardDescription className="flex flex-wrap items-center gap-2">
            {user.email_verified ? (
              <Badge className="bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"><ShieldCheck className="mr-1 size-3" /> Email confirmed</Badge>
            ) : (
              <Badge className="bg-amber-500/15 text-amber-700 dark:text-amber-300">Email not confirmed</Badge>
            )}
            {user.is_admin && <Badge>Admin</Badge>}
            <span>AI requests today: {user.ai_used_today}{user.ai_daily_limit ? ` of ${user.ai_daily_limit}` : ' (no limit)'}</span>
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {!user.email_verified && (
            <Button variant="outline" loading={resend.isPending} onClick={() => resend.mutate(undefined, { onSuccess: (r) => toast.success(r.sent ? 'Confirmation email sent. Check your inbox and spam folder.' : 'Email is not set up on this server yet.'), onError: (e) => toast.error(errorMessage(e)) })}>
              Resend confirmation email
            </Button>
          )}
          <Button variant="outline" loading={logout.isPending} onClick={() => logout.mutate(undefined, { onSettled: () => navigate('/login') })}><LogOut /> Sign out</Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><KeyRound className="size-4" /> Change password</CardTitle>
          <CardDescription>Other devices are signed out after a change.</CardDescription>
        </CardHeader>
        <CardContent>
          <form className="grid max-w-md gap-3" onSubmit={submitChange}>
            <Field label="Current password" htmlFor="cur-pw"><Input id="cur-pw" type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} /></Field>
            <Field label="New password" htmlFor="new-pw" hint={`At least ${MIN_PASSWORD} characters.`}><Input id="new-pw" type="password" autoComplete="new-password" required value={next} onChange={(e) => setNext(e.target.value)} /></Field>
            <div><Button type="submit" loading={change.isPending}>Change password</Button></div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><Download className="size-4" /> Download my data</CardTitle>
          <CardDescription>A JSON file with your profile, applications, documents, notifications and settings. CV files can be downloaded from the Resume Manager.</CardDescription>
        </CardHeader>
        <CardContent>
          <Button variant="outline" loading={exporting} onClick={async () => { setExporting(true); try { await downloadExport() } catch (e) { toast.error(errorMessage(e)) } finally { setExporting(false) } }}>
            <Download /> Download my data
          </Button>
        </CardContent>
      </Card>

      <Card className="border-destructive/40">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-destructive"><Trash2 className="size-4" /> Delete account</CardTitle>
          <CardDescription>Permanently deletes your account, profile, CV files, applications, documents and settings. This cannot be undone.</CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="grid max-w-md gap-3"
            onSubmit={(e) => {
              e.preventDefault()
              del.mutate({ password: delPassword, confirm: delConfirm }, { onSuccess: () => navigate('/login', { replace: true }), onError: (err) => toast.error(errorMessage(err)) })
            }}
          >
            <Field label="Your password" htmlFor="del-pw"><Input id="del-pw" type="password" autoComplete="current-password" required value={delPassword} onChange={(e) => setDelPassword(e.target.value)} /></Field>
            <Field label='Type "DELETE" to confirm' htmlFor="del-confirm"><Input id="del-confirm" required value={delConfirm} onChange={(e) => setDelConfirm(e.target.value)} /></Field>
            <div><Button type="submit" variant="destructive" disabled={delConfirm.trim().toUpperCase() !== 'DELETE' || !delPassword} loading={del.isPending}>Delete my account</Button></div>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
