import { AlertTriangle, ArrowRight, CheckCircle2, Info, Loader2, XCircle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { ErrorNote, Loading, TopBar } from '../components/ui.jsx'
import { api, errorText } from '../lib/api'
import { count } from '../lib/format'

const OPTIONS = [
  ['drop_totals', 'Remove total rows', 'So "Grand Total" lines are not counted as sales'],
  ['drop_duplicates', 'Remove repeated rows', 'Turn off if two identical sales can be real'],
  ['standardise_text', 'Make spellings the same', '"laptop" and "LAPTOP" become "Laptop"'],
  ['fill_unknown', 'Mark empty names as "Unknown"', 'So those sales still appear in charts'],
]
const LEVEL = { error: [XCircle, 'text-red-700'], warning: [AlertTriangle, 'text-amber-700'], info: [Info, 'text-brand'] }

export default function PreparePage() {
  const { id } = useParams()
  const go = useNavigate()
  const [p, setP] = useState(null)
  const [mapping, setMapping] = useState({})
  const [options, setOptions] = useState({})
  const [dateOrder, setDateOrder] = useState('dmy')
  const [currency, setCurrency] = useState('INR')
  const [quality, setQuality] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const latest = useRef(0)

  function load(sheet) {
    setP(null)
    setError('')
    const n = ++latest.current
    api.get(`/datasets/${id}/prepare`, { params: { sheet } }).then(({ data }) => {
      if (n !== latest.current) return
      setP(data)
      setMapping(data.mapping)
      setOptions(data.options)
      setCurrency(data.currency)
      setDateOrder(data.quality.date_order === 'mdy' ? 'mdy' : 'dmy')
      setQuality(data.quality)
    }).catch((e) => setError(errorText(e)))
  }
  useEffect(() => load(), [id]) // eslint-disable-line

  function check(m, order) {
    const n = ++latest.current
    api.post(`/datasets/${id}/quality`, { sheet: p.sheet, mapping: m, date_order: order })
      .then((r) => { if (n === latest.current) setQuality(r.data) }).catch((e) => setError(errorText(e)))
  }
  function choose(field, column) {
    // A column can feed one field only, so picking it here frees it elsewhere.
    const m = Object.fromEntries(Object.entries(mapping).filter(([k, v]) => k !== field && v !== column))
    if (column) m[field] = column
    setMapping(m)
    check(m, dateOrder)
  }

  async function finish() {
    setBusy(true)
    setError('')
    try {
      await api.post(`/datasets/${id}/process`, { sheet: p.sheet, mapping, options, date_order: dateOrder, currency })
      go(`/dashboard/${id}`)
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
    }
  }

  if (!p) return <><TopBar />{error ? <main className="mx-auto max-w-3xl p-8"><ErrorNote>{error}</ErrorNote></main> : <Loading text="Checking your data" />}</>
  const usable = mapping.revenue || (mapping.quantity && mapping.unit_price)
  const columnField = Object.fromEntries(Object.entries(mapping).map(([k, v]) => [v, p.fields.find((f) => f.id === k)?.label]))

  return (
    <>
      <TopBar />
      <main className="mx-auto grid max-w-6xl grid-cols-1 gap-6 px-5 py-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold">Check your data</h1>
            <p className="mt-1 text-sm text-muted">{count(p.rows)} rows and {p.columns.length} columns found.{p.remembered && ' Using the column choices you confirmed last time.'}</p>
          </div>
          <button className="btn btn-main h-11 px-6" disabled={!usable || busy} onClick={finish}>{busy ? <><Loader2 size={17} className="animate-spin" />Cleaning</> : <>Create dashboard<ArrowRight size={17} /></>}</button>
        </div>
        <ErrorNote>{error || (!usable && 'Choose a Revenue column, or both Quantity and Unit Price')}</ErrorNote>
        {p.sheets.length > 1 && <label className="flex items-center gap-3 text-sm font-semibold">Sheet<select className="field max-w-60" value={p.sheet} onChange={(e) => load(e.target.value)}>{p.sheets.map((s) => <option key={s}>{s}</option>)}</select></label>}

        <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
          <section className="panel p-5">
            <h2 className="font-bold">Match your columns</h2>
            <p className="mt-1 mb-4 text-sm text-muted">These were detected from the names and the values. Change any that are wrong.</p>
            <div className="grid gap-x-5 gap-y-3 sm:grid-cols-2">
              {p.fields.map((f) => {
                const sure = p.mapping[f.id] === mapping[f.id] && p.confidence[f.id]
                return (
                  <label key={f.id} className="text-sm font-semibold">
                    <span className="mb-1 flex justify-between">{f.label}{mapping[f.id] && sure && sure < 0.9 ? <span className="font-medium text-amber-800">Please check</span> : null}</span>
                    <select className={`field font-normal ${mapping[f.id] ? '' : 'text-muted'}`} value={mapping[f.id] || ''} onChange={(e) => choose(f.id, e.target.value)}>
                      <option value="">Not in my file</option>
                      {p.columns.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
                    </select>
                  </label>
                )
              })}
            </div>
          </section>

          <div className="grid gap-6">
            <section className="panel p-5">
              <div className="flex items-center justify-between"><h2 className="font-bold">Data quality</h2><span className={`text-2xl font-bold ${quality.score >= 90 ? 'text-green-700' : quality.score >= 70 ? 'text-amber-700' : 'text-red-700'}`}>{quality.score}<span className="text-sm text-muted">/100</span></span></div>
              <ul className="mt-3 grid gap-2.5">
                {!quality.issues.length && <li className="flex gap-2 text-sm"><CheckCircle2 size={18} className="text-green-700" />No problems found.</li>}
                {quality.issues.map((i, n) => {
                  const [Icon, color] = LEVEL[i.level]
                  return <li key={n} className="flex gap-2 text-sm"><Icon size={18} className={`mt-0.5 shrink-0 ${color}`} /><span>{i.column && <b>{i.column}: </b>}{i.text}{i.kind !== 'date_order' && i.kind !== 'empty_columns' && <span className="text-muted"> ({count(i.count)})</span>}</span></li>
                })}
              </ul>
            </section>
            <section className="panel p-5">
              <h2 className="font-bold">Cleaning</h2>
              <div className="mt-3 grid gap-3">
                {OPTIONS.map(([k, label, hint]) => (
                  <label key={k} className="flex items-start gap-3 text-sm"><input type="checkbox" className="mt-0.5 size-4 accent-brand" checked={!!options[k]} onChange={(e) => setOptions({ ...options, [k]: e.target.checked })} /><span><b className="font-semibold">{label}</b><br /><span className="text-muted">{hint}</span></span></label>
                ))}
                <div className="grid grid-cols-2 gap-3 pt-1 text-sm font-semibold">
                  <label>Date style<select className="field mt-1 font-normal" value={dateOrder} onChange={(e) => { setDateOrder(e.target.value); check(mapping, e.target.value) }}><option value="dmy">Day first (31-12)</option><option value="mdy">Month first (12-31)</option></select></label>
                  <label>Currency<select className="field mt-1 font-normal" value={currency} onChange={(e) => setCurrency(e.target.value)}><option value="INR">₹ Rupee</option><option value="USD">$ Dollar</option></select></label>
                </div>
              </div>
            </section>
          </div>
        </div>

        <section className="panel overflow-hidden">
          <h2 className="px-5 py-4 font-bold">First {p.preview.length} rows</h2>
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Data preview">
            <table className="w-full text-left text-[13px]">
              <thead className="bg-brand-soft"><tr>{p.columns.map((c) => <th key={c.name} className="px-4 py-2.5 whitespace-nowrap align-top"><span className="font-semibold">{c.name}</span><br /><span className="font-medium text-muted">{columnField[c.name] ? `${c.type}, used as ${columnField[c.name]}` : `${c.type}, not used`}</span></th>)}</tr></thead>
              <tbody>{p.preview.map((r, i) => <tr key={i} className="border-t border-line">{r.map((v, j) => <td key={j} className="px-4 py-2 whitespace-nowrap">{v || <span className="text-[#8a97a9]">empty</span>}</td>)}</tr>)}</tbody>
            </table>
          </div>
        </section>
      </main>
    </>
  )
}
