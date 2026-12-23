import { toBlob } from 'html-to-image'
import { ArrowLeft, Bot, Check, CircleAlert, CircleCheck, Download, Info, Lightbulb, Loader2, Palette, RotateCcw } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Bars, Card, Donut, Heatmap, Monthly, Quarters, Trend } from '../components/Charts.jsx'
import Copilot from '../components/Copilot.jsx'
import Kpis from '../components/Kpis.jsx'
import { ErrorNote, Loading, TopBar } from '../components/ui.jsx'
import { api, download, errorText, saveBlob } from '../lib/api'
import { fileName, MONTHS } from '../lib/format'
import THEMES from '../lib/themes.json'

const LISTS = [['region', 'Region'], ['category', 'Category'], ['product', 'Product'], ['salesperson', 'Salesperson']]

function Filters({ options, value, onChange }) {
  const set = (k, v) => { const n = { ...value }; if (v) n[k] = v; else delete n[k]; onChange(n) }
  const Pick = ({ k, label, items }) => items?.length > 1 || value[k] ? (
    <label className="soft text-xs font-semibold">{label}<select className="mt-1 font-medium" value={Array.isArray(value[k]) ? value[k][0] : value[k] || ''} onChange={(e) => set(k, e.target.value && (LISTS.some((l) => l[0] === k) ? [e.target.value] : Number(e.target.value)))}><option value="">All</option>{items.map((i) => <option key={i[0]} value={i[0]}>{i[1]}</option>)}</select></label>
  ) : null
  const same = (a) => a?.map((x) => [x, x])
  return (
    <aside className="card filters self-start overflow-hidden" aria-label="Filters">
      <div className="band flex items-center justify-between px-3.5 py-2 text-sm font-bold">Filters{Object.keys(value).length > 0 && <button className="flex items-center gap-1 text-xs font-semibold underline" onClick={() => onChange({})}><RotateCcw size={12} />Clear</button>}</div>
      <div className="filter-list p-3.5">
        {Pick({ k: 'year', label: 'Year', items: same(options.year) })}
        {Pick({ k: 'quarter', label: 'Quarter', items: options.quarter?.map((q) => [q, `Q${q}`]) })}
        {Pick({ k: 'month', label: 'Month', items: options.month?.map((m) => [m, MONTHS[m - 1]]) })}
        {LISTS.map(([k, label]) => <span key={k} className="contents">{Pick({ k, label, items: same(options[k]) })}</span>)}
        {options.min_date && [['date_from', 'From'], ['date_to', 'To']].map(([k, label]) => <label key={k} className="soft text-xs font-semibold">{label}<input type="date" className="mt-1" min={options.min_date} max={options.max_date} value={value[k] || ''} onChange={(e) => set(k, e.target.value)} /></label>)}
      </div>
    </aside>
  )
}

const TONE = { good: [CircleCheck, '#0f7a3d', '#4cc38a'], bad: [CircleAlert, '#b3261e', '#ff8f87'], info: [Info, null, null] }

function Insights({ data, theme, className }) {
  return (
    <section className={`card p-4 ${className}`} style={{ background: theme.dark ? undefined : `color-mix(in srgb, ${theme.vars.soft} 60%, ${theme.vars.surface})` }}>
      <h3 className="mb-2">AI insights</h3>
      {!data ? <p className="soft flex items-center gap-2 py-6 text-sm"><Loader2 size={16} className="animate-spin" />Reading the results…</p> : data.error ? <p className="text-sm">{data.error}</p> : (
        <div className="grid gap-2.5 text-[13px] leading-relaxed">
          <p className="font-medium">{data.summary}</p>
          <ul className="grid gap-2">
            {data.insights.map((t) => <li key={t} className="flex gap-2"><Lightbulb size={16} className="mt-0.5 shrink-0" style={{ color: theme.vars.primary }} />{t}</li>)}
            {data.facts.slice(2, data.insights.length ? 6 : 10).map((f) => { const [Icon, light, dark] = TONE[f.tone]; return <li key={f.text} className="flex gap-2"><Icon size={16} className="mt-0.5 shrink-0" style={{ color: (theme.dark ? dark : light) || theme.vars.primary }} />{f.text}</li> })}
          </ul>
          {data.suggestions.length > 0 && <><b className="pt-1">Suggested next steps</b><ul className="grid list-disc gap-1.5 pl-5">{data.suggestions.map((s) => <li key={s}>{s}</li>)}</ul></>}
          <p className="soft text-xs">{data.source === 'gemini' ? 'Wording by Gemini. Every number comes from your file.' : 'Written by built-in rules. Every number comes from your file.'}</p>
        </div>
      )}
    </section>
  )
}

function Menu({ label, icon: Icon, children, busy }) {
  const ref = useRef()
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!open) return
    const close = (e) => { if (e.key === 'Escape' || (e.type === 'pointerdown' && !ref.current.contains(e.target))) setOpen(false) }
    document.addEventListener('pointerdown', close)
    document.addEventListener('keydown', close)
    return () => { document.removeEventListener('pointerdown', close); document.removeEventListener('keydown', close) }
  }, [open])
  return (
    <div className="relative" ref={ref}>
      <button className="btn btn-line" aria-expanded={open} disabled={busy} onClick={() => setOpen(!open)}>{busy ? <Loader2 size={16} className="animate-spin" /> : <Icon size={16} />}{label}</button>
      {open && <div className="panel absolute left-0 z-20 mt-2 w-64 p-1.5 shadow-xl sm:right-0 sm:left-auto" onClick={() => setOpen(false)}>{children}</div>}
    </div>
  )
}

export default function DashboardPage() {
  const { id } = useParams()
  const [meta, setMeta] = useState(null)
  const [title, setTitle] = useState('')
  const [themeId, setThemeId] = useState('executive-green')
  const [filters, setFilters] = useState(null)
  const [d, setD] = useState(null)
  const [insights, setInsights] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [chat, setChat] = useState(false)
  const board = useRef()
  const loaded = useRef(false)

  useEffect(() => {
    api.get(`/analytics/${id}`).then(({ data }) => { setMeta(data); setTitle(data.title); setThemeId(data.theme); setFilters(data.filters) }).catch((e) => setError(errorText(e)))
  }, [id])

  useEffect(() => { // new filters: recalculate everything
    if (!filters) return
    let live = true
    setInsights(null)
    api.post(`/analytics/${id}/generate`, filters).then((r) => { if (live) { setD(r.data); setError('') } }).catch((e) => live && setError(errorText(e)))
    const t = setTimeout(() => api.post(`/ai/insights/${id}`, filters).then((r) => live && setInsights(r.data)).catch((e) => live && setInsights({ error: errorText(e) })), 400)
    return () => { live = false; clearTimeout(t) }
  }, [id, filters])

  useEffect(() => { // save title, theme and filters shortly after a change
    if (!filters) return
    if (!loaded.current) { loaded.current = true; return }
    const t = setTimeout(() => api.put(`/analytics/${id}`, { title: title.trim() || 'Sales Performance Dashboard', theme: themeId, filters }).catch((e) => setError(errorText(e))), 700)
    return () => clearTimeout(t)
  }, [id, title, themeId, filters])

  const theme = useMemo(() => THEMES.find((t) => t.id === themeId) || THEMES[0], [themeId])
  const lightHeader = theme.vars.header === theme.vars.bg && !theme.dark && theme.id === 'soft-mint'
  const style = {
    ...Object.fromEntries(Object.entries(theme.vars).map(([k, v]) => [`--${k}`, v])),
    '--band': lightHeader ? theme.vars.primary : theme.dark ? theme.vars.soft : theme.vars.header, '--band-ink': theme.dark ? theme.vars.ink : '#fff', '--scheme': theme.dark ? 'dark' : 'light',
  }

  async function save(kind) {
    setBusy(true)
    setError('')
    const name = fileName(title)
    try {
      if (kind === 'png' || kind === 'jpg') {
        const blob = await toBlob(board.current, { pixelRatio: 2, type: kind === 'jpg' ? 'image/jpeg' : 'image/png', quality: 0.95, backgroundColor: theme.vars.bg })
        if (!blob) throw new Error()
        saveBlob(blob, `${name}.${kind}`)
      } else {
        await download({ method: 'post', url: `/reports/export/${id}/${kind}`, data: { title: title.trim() || 'Sales Performance Dashboard', theme: themeId, filters } }, kind === 'pdf' ? `${name}.pdf` : `${fileName(meta.name)} cleaned.${kind}`)
      }
    } catch (e) {
      setError(kind === 'png' || kind === 'jpg' ? "The image couldn't be made. Please try again" : errorText(e))
    }
    setBusy(false)
  }

  if (!meta || !d) return <><TopBar />{error ? <main className="mx-auto grid max-w-3xl gap-4 p-8"><ErrorNote>{error}</ErrorNote><Link className="btn btn-line w-fit" to={`/data/${id}`}>Check the data</Link></main> : <Loading text="Calculating" />}</>
  const c = meta.currency
  const item = 'flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm font-medium hover:bg-brand-soft'
  const small = [
    d.regions.length > 1 && ['Revenue by region', d.regions], d.products.length > 0 && ['Top 5 products by revenue', d.products], d.salespeople.length > 1 && ['Top salespeople by revenue', d.salespeople],
  ].filter(Boolean)
  const width = { 1: '', 2: 'w6', 3: 'w4' }[small.length]
  const donut = d.categories.length > 1
  const quarters = d.quarters.length > 1

  return (
    <div style={{ ...style, background: theme.vars.bg }} className="min-h-dvh">
      <div className="flex flex-wrap items-center gap-2 border-b border-line bg-white px-5 py-3">
        <Link to="/" className="btn btn-line"><ArrowLeft size={16} />Datasets</Link>
        <span className="min-w-0 flex-1 basis-32 truncate text-sm font-semibold">{meta.name}</span>
        <Menu label="Theme" icon={Palette}>{THEMES.map((t) => <button key={t.id} className={item} aria-pressed={t.id === themeId} onClick={() => setThemeId(t.id)}><span className="flex overflow-hidden rounded border border-line">{[t.vars.header, ...t.palette.slice(0, 3)].map((x, i) => <span key={i} className="h-5 w-3.5" style={{ background: x }} />)}</span><span className="flex-1">{t.name}</span>{t.id === themeId && <Check size={16} />}</button>)}</Menu>
        <Menu label="Download" icon={Download} busy={busy}>{[['pdf', 'PDF report'], ['png', 'Dashboard image (PNG)'], ['jpg', 'Dashboard image (JPG)'], ['csv', 'Cleaned data (CSV)'], ['xlsx', 'Cleaned data (Excel)']].map(([k, l]) => <button key={k} className={item} onClick={() => save(k)}>{l}</button>)}</Menu>
        <button className="btn btn-main" onClick={() => setChat(true)}><Bot size={17} />Ask Copilot</button>
      </div>
      {error && <div className="px-5 pt-4"><ErrorNote>{error}</ErrorNote></div>}
      <main ref={board} className="dash">
        <header className="px-5 py-5" style={{ background: 'var(--header)', color: 'var(--headerInk)' }}>
          <input aria-label="Dashboard title" value={title} maxLength={80} onChange={(e) => setTitle(e.target.value)} className="w-full rounded bg-transparent text-center text-lg font-bold sm:text-[28px]" />
          <p className="mt-1 text-center text-sm">{meta.options.min_date ? `Sales from ${new Date(meta.options.min_date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })} to ${new Date(meta.options.max_date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}` : meta.name}</p>
        </header>
        <div className={`dash-body p-4 ${theme.filters}`}>
          <Filters options={meta.options} value={filters} onChange={setFilters} />
          {d.empty ? <div className="card grid place-items-center gap-3 p-16 text-center"><p>No sales match these filters.</p><button className="btn btn-line" onClick={() => setFilters({})}>Clear filters</button></div> : (
            <div className="grid min-w-0 content-start gap-3.5">
              <Kpis items={d.kpis} months={d.monthly} theme={theme} currency={c} />
              <div className="dash-grid">
                {d.trend.length > 1 && <Trend rows={d.trend} unit={d.trend_unit} theme={theme} currency={c} className={donut ? 'w7' : ''} />}
                {donut && <Donut rows={d.categories} theme={theme} currency={c} className={d.trend.length > 1 ? 'w5' : ''} />}
                {small.map(([name, rows]) => <Card key={name} title={name} className={width}><Bars rows={rows} theme={theme} currency={c} /></Card>)}
                {quarters && <Quarters rows={d.quarters} theme={theme} currency={c} className={d.heatmap ? 'w5' : ''} />}
                {d.heatmap && <Heatmap data={d.heatmap} theme={theme} currency={c} className={quarters ? 'w7' : ''} />}
                {d.monthly.length > 0 && <Monthly rows={d.monthly} currency={c} className="w7" />}
                <Insights data={insights} theme={theme} className={d.monthly.length > 0 ? 'w5' : ''} />
              </div>
            </div>
          )}
        </div>
      </main>
      {chat && <div style={style}><Copilot id={id} theme={theme} currency={c} onClose={() => setChat(false)} /></div>}
    </div>
  )
}
