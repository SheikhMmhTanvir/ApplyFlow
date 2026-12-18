/** Public pages: sign in, sign up, forgot / reset password, email verification. */
import { CheckCircle2, MailCheck } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { LoadingState } from '@/components/ui/states'
import { errorMessage } from '@/lib/api'
import {
  isEmailNotVerified,
  safeNext,
  useAuth,
  useForgotPassword,
  useLogin,
  usePublicConfig,
  useRegister,
  useResendVerificationForLogin,
  useResetPassword,
  useVerifyEmail,
} from '@/lib/auth'

export const MIN_PASSWORD = 8

export function AuthShell({ title, description, children, footer }: { title: string; description?: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="flex min-h-full flex-col items-center justify-center gap-6 p-4">
      <Link to="/" className="flex items-center gap-2">
        <img src="/favicon.svg" alt="" className="size-8" />
        <span className="text-xl font-semibold tracking-tight">ApplyFlow</span>
      </Link>
      <Card className="w-full max-w-md">
        <CardHeader>
          <h1 className="text-xl font-semibold">{title}</h1>
          {description && <CardDescription>{description}</CardDescription>}
        </CardHeader>
        <CardContent className="grid gap-4">{children}</CardContent>
      </Card>
      {footer && <div className="text-sm text-muted-foreground">{footer}</div>}
      <nav aria-label="Legal" className="flex gap-4 text-xs text-muted-foreground">
        <Link to="/privacy" className="hover:underline">Privacy</Link>
        <Link to="/terms" className="hover:underline">Terms</Link>
      </nav>
    </div>
  )
}

/** "Send the link again" for an account that has not confirmed its email (needs the email and password). */
function ResendConfirmation({ email, password }: { email: string; password: string }) {
  const resend = useResendVerificationForLogin()
  return (
    <div className="grid gap-2">
      {resend.isSuccess ? (
        <p role="status" className="rounded-md bg-emerald-500/10 p-2 text-sm text-emerald-700 dark:text-emerald-300">
          {resend.data.sent ? 'A new confirmation link is on its way. Check your inbox and spam folder.' : 'Your email is already confirmed. Sign in again.'}
        </p>
      ) : (
        <Button type="button" variant="outline" loading={resend.isPending} onClick={() => resend.mutate({ email, password })}>
          Resend confirmation email
        </Button>
      )}
      {resend.error ? <FormError error={resend.error} /> : null}
    </div>
  )
}

function FormError({ error }: { error: unknown }) {
  if (!error) return null
  return <p role="alert" className="rounded-md bg-destructive/10 p-2 text-sm text-destructive">{typeof error === 'string' ? error : errorMessage(error)}</p>
}

export function LoginPage() {
  const { user, isLoading } = useAuth()
  const login = useLogin()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const next = safeNext(params.get('next'))
  if (isLoading) return <div className="p-6"><LoadingState rows={2} /></div>
  if (user && !login.isSuccess) return <Navigate to={next} replace />

  const submit = (e: FormEvent) => {
    e.preventDefault()
    login.mutate({ email, password }, { onSuccess: () => navigate(next, { replace: true }) })
  }
  return (
    <AuthShell title="Sign in" description="Welcome back. Sign in to your job search workspace." footer={<>New here? <Link className="font-medium text-foreground underline" to="/register">Create an account</Link></>}>
      <form className="grid gap-4" onSubmit={submit}>
        <Field label="Email" htmlFor="login-email">
          <Input id="login-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password" htmlFor="login-password">
          <Input id="login-password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <FormError error={login.error} />
        {isEmailNotVerified(login.error) && <ResendConfirmation email={email} password={password} />}
        <Button type="submit" loading={login.isPending}>Sign in</Button>
        <Link to="/forgot-password" className="text-center text-sm text-muted-foreground hover:underline">Forgot your password?</Link>
      </form>
    </AuthShell>
  )
}

export function RegisterPage() {
  const { user } = useAuth()
  const config = usePublicConfig()
  const register = useRegister()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  // The landing page's hero form passes the visitor's email along, so they don't type it twice.
  const [email, setEmail] = useState(() => (params.get('email') ?? '').slice(0, 254))
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [accept, setAccept] = useState(false)
  const [localError, setLocalError] = useState('')
  if (user && !register.isSuccess) return <Navigate to="/" replace />

  const submit = (e: FormEvent) => {
    e.preventDefault()
    setLocalError('')
    if (password.length < MIN_PASSWORD) return setLocalError(`Use at least ${MIN_PASSWORD} characters for your password.`)
    if (password !== confirm) return setLocalError('The two passwords do not match.')
    if (!accept) return setLocalError('Please accept the terms and privacy policy.')
    register.mutate({ email, password, accept_terms: accept }, {
      onSuccess: (r) => {
        if (!r.verification_required) navigate('/profile?welcome=1', { replace: true })
      },
    })
  }
  const closed = config.data && !config.data.allow_signups
  if (register.data?.verification_required) {
    return (
      <AuthShell title="Check your email" footer={<>Already confirmed? <Link className="font-medium text-foreground underline" to="/login">Sign in</Link></>}>
        <div className="flex flex-col items-center gap-2 text-center">
          <MailCheck className="size-8 text-primary" />
          <p>We sent a confirmation link to <strong>{register.data.user.email}</strong>.</p>
          <p className="text-sm text-muted-foreground">Open it to activate your account. You can sign in after that. Check your spam folder too.</p>
        </div>
        <ResendConfirmation email={email} password={password} />
      </AuthShell>
    )
  }
  return (
    <AuthShell
      title="Create your account"
      description="Free. Find jobs from many sites in one place, track applications and get help writing them."
      footer={<>Already have an account? <Link className="font-medium text-foreground underline" to="/login">Sign in</Link></>}
    >
      {closed && <p className="rounded-md bg-amber-500/10 p-2 text-sm text-amber-700 dark:text-amber-300">Sign-ups are closed at the moment.</p>}
      <form className="grid gap-4" onSubmit={submit}>
        <Field label="Email" htmlFor="reg-email">
          <Input id="reg-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password" htmlFor="reg-password" hint={`At least ${MIN_PASSWORD} characters. A short sentence is easy to remember.`}>
          <Input id="reg-password" type="password" autoComplete="new-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Field label="Repeat password" htmlFor="reg-confirm">
          <Input id="reg-confirm" type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        </Field>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-0.5 size-4 accent-[var(--primary)]" checked={accept} onChange={(e) => setAccept(e.target.checked)} />
          <span>I agree to the <Link to="/terms" className="underline" target="_blank">terms of use</Link> and the <Link to="/privacy" className="underline" target="_blank">privacy policy</Link>.</span>
        </label>
        <FormError error={localError || register.error} />
        <Button type="submit" loading={register.isPending} disabled={!!closed}>Create account</Button>
      </form>
    </AuthShell>
  )
}

export function ForgotPasswordPage() {
  const forgot = useForgotPassword()
  const [email, setEmail] = useState('')
  return (
    <AuthShell title="Reset your password" description="Enter your email and we will send you a link to choose a new password." footer={<Link className="underline" to="/login">Back to sign in</Link>}>
      {forgot.isSuccess ? (
        <div className="flex flex-col items-center gap-2 text-center">
          <MailCheck className="size-8 text-primary" />
          <p>{forgot.data.message}</p>
          <p className="text-sm text-muted-foreground">The link works for one hour. Check your spam folder too.</p>
        </div>
      ) : (
        <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); forgot.mutate(email) }}>
          <Field label="Email" htmlFor="forgot-email">
            <Input id="forgot-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <FormError error={forgot.error} />
          <Button type="submit" loading={forgot.isPending}>Send reset link</Button>
        </form>
      )}
    </AuthShell>
  )
}

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const reset = useResetPassword()
  const navigate = useNavigate()
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [localError, setLocalError] = useState('')
  const submit = (e: FormEvent) => {
    e.preventDefault()
    setLocalError('')
    if (password.length < MIN_PASSWORD) return setLocalError(`Use at least ${MIN_PASSWORD} characters for your password.`)
    if (password !== confirm) return setLocalError('The two passwords do not match.')
    reset.mutate({ token, password }, { onSuccess: () => navigate('/', { replace: true }) })
  }
  return (
    <AuthShell title="Choose a new password" footer={<Link className="underline" to="/forgot-password">Request a new link</Link>}>
      {!token ? <FormError error="This link is missing its token. Request a new reset link." /> : (
        <form className="grid gap-4" onSubmit={submit}>
          <Field label="New password" htmlFor="reset-password">
            <Input id="reset-password" type="password" autoComplete="new-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Field label="Repeat new password" htmlFor="reset-confirm">
            <Input id="reset-confirm" type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </Field>
          <FormError error={localError || reset.error} />
          <Button type="submit" loading={reset.isPending}>Save new password</Button>
        </form>
      )}
    </AuthShell>
  )
}

export function VerifyEmailPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const verify = useVerifyEmail()
  const started = useRef(false)
  useEffect(() => {
    if (token && !started.current) {
      started.current = true
      verify.mutate(token)
    }
  }, [token, verify])
  return (
    <AuthShell title="Confirm your email">
      {!token ? <FormError error="This link is missing its token." /> : verify.isPending || verify.isIdle ? <LoadingState rows={1} label="Confirming" /> : verify.isSuccess ? (
        <div className="flex flex-col items-center gap-3 text-center">
          <CheckCircle2 className="size-8 text-emerald-600" />
          <CardTitle>Your email is confirmed</CardTitle>
          <p className="text-sm text-muted-foreground">Your account is active and you are signed in.</p>
          <Button asChild><Link to="/profile?welcome=1">Go to ApplyFlow</Link></Button>
        </div>
      ) : (
        <>
          <FormError error={verify.error} />
          <p className="text-sm text-muted-foreground">Go to the sign-in page, enter your email and password, and use “Resend confirmation email” to get a new link.</p>
          <Button asChild variant="outline"><Link to="/login">Go to sign in</Link></Button>
        </>
      )}
    </AuthShell>
  )
}
