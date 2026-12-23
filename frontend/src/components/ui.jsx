import { AlertCircle, ChartColumn, Loader2, LogOut } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { session } from '../lib/api'

export function Logo({ light }) {
  return (
    <span className="inline-flex items-center gap-2.5 font-bold leading-tight">
      <span className={`grid size-9 place-items-center rounded-lg ${light ? 'bg-white text-brand' : 'bg-brand text-white'}`}><ChartColumn size={20} /></span>
      <span className="text-sm">Sales Analytics<br /><span className="font-medium">AI + BI Platform</span></span>
    </span>
  )
}

export function TopBar({ children }) {
  const go = useNavigate()
  return (
    <header className="border-b border-line bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-3">
        <Link to="/" aria-label="Home"><Logo /></Link>
        <div className="flex items-center gap-3">
          {children}
          <button className="btn btn-line" onClick={() => { session.clear(); go('/login') }}><LogOut size={16} />Sign out</button>
        </div>
      </div>
    </header>
  )
}

export const Loading = ({ text = 'Loading' }) => (
  <div className="flex items-center justify-center gap-2 p-16 text-sm font-medium text-muted" role="status"><Loader2 className="animate-spin" size={18} />{text}…</div>
)

export const ErrorNote = ({ children }) => children ? (
  <p role="alert" className="flex items-start gap-2 rounded-lg bg-red-50 px-3 py-2.5 text-sm font-medium text-red-800"><AlertCircle size={17} className="mt-0.5 shrink-0" />{children}</p>
) : null

export function Confirm({ title, text, action, onYes, onClose }) {
  const ref = useRef()
  useEffect(() => { ref.current.showModal() }, [])
  return (
    <dialog ref={ref} onClose={onClose} className="m-auto w-[min(400px,90vw)] rounded-xl p-6 text-ink backdrop:bg-black/40">
      <h2 className="text-lg font-bold">{title}</h2>
      <p className="mt-2 text-sm leading-relaxed text-muted">{text}</p>
      <div className="mt-6 flex justify-end gap-2">
        <button className="btn btn-line" onClick={() => ref.current.close()}>Cancel</button>
        <button className="btn bg-red-700 text-white hover:bg-red-800" onClick={() => { onYes(); ref.current.close() }}>{action}</button>
      </div>
    </dialog>
  )
}
