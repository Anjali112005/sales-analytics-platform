import { Loader2, Lock, Mail, User } from 'lucide-react'
import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Logo } from '../components/ui.jsx'
import { api, errorText, session } from '../lib/api'

function Password({ id, autoComplete, value, onChange }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="auth-input">
      <Lock size={18} aria-hidden="true" />
      <input id={id} type={open ? 'text' : 'password'} placeholder="Password" aria-label="Password" autoComplete={autoComplete} required
        minLength={autoComplete === 'new-password' ? 8 : 1} maxLength={128} value={value} onChange={onChange} />
      <button type="button" className="text-xs font-bold text-brand" onClick={() => setOpen(!open)} aria-label={open ? 'Hide password' : 'Show password'}>{open ? 'HIDE' : 'SHOW'}</button>
    </div>
  )
}

function Form({ signup, hidden, onDone }) {
  const [f, setF] = useState({ name: '', email: '', password: '' })
  const [remember, setRemember] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const r = await api.post(signup ? '/auth/register' : '/auth/login', signup ? f : { email: f.email, password: f.password })
      session.set(r.data.token, remember)
      onDone()
    } catch (err) {
      setError(errorText(err))
      setBusy(false)
    }
  }

  return (
    <form className="auth-form" inert={hidden} onSubmit={submit}>
      <h1 className="text-[28px] font-bold">{signup ? 'Create account' : 'Sign in'}</h1>
      <p className="mt-1.5 mb-6 text-sm text-muted">{signup ? 'Set up your private workspace.' : 'Use your email and password.'}</p>
      <div className="grid grid-cols-1 gap-3.5">
        {signup && <div className="auth-input"><User size={18} aria-hidden="true" /><input placeholder="Full name" aria-label="Full name" autoComplete="name" required minLength={2} maxLength={60} value={f.name} onChange={set('name')} /></div>}
        <div className="auth-input"><Mail size={18} aria-hidden="true" /><input type="email" placeholder="Email" aria-label="Email" autoComplete="email" required value={f.email} onChange={set('email')} /></div>
        <Password autoComplete={signup ? 'new-password' : 'current-password'} value={f.password} onChange={set('password')} />
      </div>
      {signup && <p className="mt-2 text-xs text-muted">At least 8 characters.</p>}
      <label className="mt-4 flex w-fit items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-brand" checked={remember} onChange={(e) => setRemember(e.target.checked)} />Remember me</label>
      <button className="btn btn-main mt-5 h-12 w-full text-[15px]" disabled={busy}>{busy && <Loader2 size={18} className="animate-spin" />}{signup ? 'Sign up' : 'Sign in'}</button>
      <p role="alert" className="mt-3 min-h-5 text-sm font-medium text-red-700">{error}</p>
    </form>
  )
}

export default function AuthPage() {
  const go = useNavigate()
  const signup = useLocation().pathname === '/signup'
  if (session.get()) return <Navigate to="/" replace />
  const done = () => go('/', { replace: true })
  return (
    <main className="auth-page">
      <div className={`auth-card ${signup ? 'up' : ''}`}>
        <Form hidden={signup} onDone={done} />
        <Form signup hidden={!signup} onDone={done} />
        <aside className="auth-panel">
          <i /><i /><i />
          <div className="auth-copy in" inert={signup}>
            <Logo light />
            <h2 className="mt-5 text-3xl font-bold max-md:text-2xl">Welcome back</h2>
            <p className="mt-2 max-w-72 text-sm leading-relaxed">Turn a sales spreadsheet into a dashboard you can question.</p>
            <button className="btn mt-6 h-11 border-2 border-white px-8 text-white hover:bg-white hover:text-brand max-md:mt-4" onClick={() => go('/signup')}>Sign up</button>
          </div>
          <div className="auth-copy new" inert={!signup}>
            <Logo light />
            <h2 className="mt-5 text-3xl font-bold max-md:text-2xl">Already with us?</h2>
            <p className="mt-2 max-w-72 text-sm leading-relaxed">Sign in to open your saved dashboards and reports.</p>
            <button className="btn mt-6 h-11 border-2 border-white px-8 text-white hover:bg-white hover:text-brand max-md:mt-4" onClick={() => go('/login')}>Sign in</button>
          </div>
        </aside>
      </div>
    </main>
  )
}
