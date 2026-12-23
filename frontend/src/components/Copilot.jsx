import { Bot, Loader2, SendHorizontal, Trash2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, errorText } from '../lib/api'
import { Bars } from './Charts.jsx'
import { Confirm } from './ui.jsx'

const IDEAS = ['Which product generated the highest revenue?', 'Compare this month and last month', 'Show the top five products', 'What caused the revenue decline?']

function Answer({ m, theme, currency }) {
  const a = m.answer
  const bars = a.chart && a.chart.rows.length <= 12
  return (
    <div className="card grid gap-3 p-3.5 text-sm leading-relaxed">
      <p>{a.text}</p>
      {bars && <Bars rows={a.chart.rows} kind={a.chart.kind} theme={theme} currency={currency} />}
      {a.table && (!bars || a.table.columns.length > 2) && <div className="max-h-72 overflow-auto"><table><thead><tr className="soft">{a.table.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead><tbody>{a.table.rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{v}</td>)}</tr>)}</tbody></table></div>}
      {a.how && <p className="soft text-xs">Calculated from your file: {a.how[0].toLowerCase() + a.how.slice(1)}. Question read by {m.source === 'gemini' ? 'Gemini' : 'built-in rules'}.</p>}
    </div>
  )
}

export default function Copilot({ id, theme, currency, onClose }) {
  const [chat, setChat] = useState(null)
  const [text, setText] = useState('')
  const [waiting, setWaiting] = useState('')
  const [error, setError] = useState('')
  const [ask, setAsk] = useState(false)
  const end = useRef()
  const box = useRef()

  useEffect(() => {
    api.get(`/ai/copilot/${id}/history`).then((r) => setChat(r.data)).catch((e) => { setError(errorText(e)); setChat([]) })
    box.current.focus()
  }, [id])
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [chat, waiting])

  async function send(question) {
    question = question.trim()
    if (question.length < 2 || waiting) return
    setWaiting(question)
    setText('')
    setError('')
    try {
      const { data } = await api.post(`/ai/copilot/${id}`, { question })
      setChat((c) => [...(c || []), data])
    } catch (e) {
      setError(errorText(e))
      setText(question)
    }
    setWaiting('')
  }
  const Mine = ({ children }) => <p className="ml-auto w-fit max-w-[85%] rounded-xl rounded-br-sm px-3.5 py-2 text-sm font-medium" style={{ background: theme.vars.primary, color: theme.dark ? theme.vars.bg : '#fff' }}>{children}</p>

  return (
    <aside className="dash drawer fixed inset-y-0 right-0 z-30 flex w-full max-w-[430px] flex-col shadow-2xl" aria-label="AI Business Copilot" onKeyDown={(e) => e.key === 'Escape' && !ask && onClose()} style={{ background: theme.vars.soft }}>
      <div className="flex items-center gap-2 px-4 py-3" style={{ background: theme.vars.surface, borderBottom: `1px solid ${theme.vars.line}` }}>
        <Bot size={22} style={{ color: theme.vars.primary }} /><div className="flex-1"><b className="text-sm">AI Business Copilot</b><p className="soft text-xs">Answers use the whole file, not the filters</p></div>
        {chat?.length > 0 && <button className="btn px-2.5" aria-label="Clear chat" title="Clear chat" onClick={() => setAsk(true)}><Trash2 size={17} /></button>}
        <button className="btn px-2.5" aria-label="Close Copilot" onClick={onClose}><X size={19} /></button>
      </div>
      <div className="flex-1 overflow-y-auto p-4" aria-live="polite">
        <div className="grid gap-3">
          {chat && !chat.length && !waiting && <><p className="text-sm">Ask about your sales in plain English. Try one of these:</p>{IDEAS.map((i) => <button key={i} className="card px-3.5 py-2.5 text-left text-sm font-medium hover:underline" onClick={() => send(i)}>{i}</button>)}</>}
          {chat?.map((m) => <div key={m.id} className="grid gap-3"><Mine>{m.question}</Mine><Answer m={m} theme={theme} currency={currency} /></div>)}
          {waiting && <><Mine>{waiting}</Mine><p className="soft flex items-center gap-2 text-sm"><Loader2 size={16} className="animate-spin" />Calculating…</p></>}
          {error && <p role="alert" className="card p-3 text-sm font-medium">{error}</p>}
          <span ref={end} />
        </div>
      </div>
      <form className="flex gap-2 p-3" style={{ background: theme.vars.surface, borderTop: `1px solid ${theme.vars.line}` }} onSubmit={(e) => { e.preventDefault(); send(text) }}>
        <input ref={box} value={text} maxLength={400} onChange={(e) => setText(e.target.value)} placeholder="Ask a question" aria-label="Ask a question" className="h-11 min-w-0 flex-1 rounded-lg px-3 text-sm" style={{ background: theme.vars.surface, border: `1px solid ${theme.vars.line}`, color: theme.vars.ink }} />
        <button className="btn h-11" aria-label="Send" disabled={!!waiting || text.trim().length < 2} style={{ background: theme.vars.primary, color: theme.dark ? theme.vars.bg : '#fff' }}><SendHorizontal size={18} /></button>
      </form>
      {ask && <Confirm title="Clear this chat?" text="All questions and answers for this dataset will be deleted." action="Clear chat" onClose={() => setAsk(false)} onYes={() => api.delete(`/ai/copilot/${id}/history`).then(() => setChat([])).catch((e) => setError(errorText(e)))} />}
    </aside>
  )
}
