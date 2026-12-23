import { useMemo } from 'react'
import { money, short, show } from '../lib/format'
import Plot, { moneyTicks, OTHER } from './Plot.jsx'

const Key = ({ items }) => <div className="soft flex gap-4 text-xs font-medium">{items.map(([name, color]) => <span key={name} className="flex items-center gap-1.5"><span className="size-2.5 rounded-full" style={{ background: color }} />{name}</span>)}</div>

export function Card({ title, className = '', legend, children }) {
  return <section className={`card p-4 ${className}`}><div className="mb-2 flex flex-wrap items-center justify-between gap-2"><h3>{title}</h3>{legend}</div>{children}</section>
}

export function Trend({ rows, unit, theme, currency, className }) {
  const [a, b] = theme.palette
  const profit = rows[0].profit != null
  const { data, layout } = useMemo(() => {
    const line = (key, name, color) => ({
      x: rows.map((r) => r.period), y: rows.map((r) => r[key] ?? 0), name, type: 'scatter', mode: rows.length > 24 ? 'lines' : 'lines+markers',
      line: { color, width: 2.2 }, marker: { size: 8, color, line: { color: theme.vars.surface, width: 2 } }, text: rows.map((r) => money(r[key], currency)), hovertemplate: `${name}: %{text}<extra></extra>`,
    })
    const step = Math.ceil(rows.length / 12)
    const shown = rows.filter((_, i) => i % step === 0)
    return {
      data: [line('revenue', 'Revenue', a), ...(profit ? [line('profit', 'Profit', b)] : [])],
      layout: { hovermode: 'x unified', xaxis: { type: 'category', tickvals: shown.map((r) => r.period), ticktext: shown.map((r) => r.label) }, yaxis: moneyTicks(rows.flatMap((r) => [r.revenue, r.profit ?? 0]), currency) },
    }
  }, [rows, theme, currency, a, b, profit])
  return (
    <Card title={`Revenue${profit ? ' and profit' : ''} by ${unit}`} className={className} legend={profit && <Key items={[['Revenue', a], ['Profit', b]]} />}>
      <Plot theme={theme} data={data} layout={layout} height={270} label={`Line chart of revenue by ${unit}. The monthly summary table has the same figures.`} />
    </Card>
  )
}

export function Donut({ rows, theme, currency, className }) {
  const total = rows.reduce((s, r) => s + r.value, 0)
  const colors = rows.map((r, i) => (r.other || i >= theme.palette.length ? OTHER : theme.palette[i]))
  const data = useMemo(() => [{
    type: 'pie', labels: rows.map((r) => r.name), values: rows.map((r) => r.value), hole: 0.62, sort: false, direction: 'clockwise', textinfo: 'none',
    marker: { colors, line: { color: theme.vars.surface, width: 2 } }, text: rows.map((r) => money(r.value, currency)), hovertemplate: '%{label}<br>%{text} (%{percent})<extra></extra>',
  }], [rows, theme, currency]) // eslint-disable-line
  return (
    <Card title="Revenue by category" className={className}>
      <div className="flex h-[270px] flex-wrap content-center items-center justify-center gap-x-5 gap-y-2">
        <div className="relative w-[180px]">
          <Plot theme={theme} data={data} height={180} label="Donut chart of revenue by category. The list beside it has the same figures." />
          <div className="pointer-events-none absolute inset-0 grid place-content-center text-center"><span className="soft text-[11px]">Total</span><b className="text-[15px]">{short(total, currency)}</b></div>
        </div>
        <ul className="grid min-w-36 flex-1 gap-2 text-[13px]">{rows.map((r, i) => <li key={r.name} className="flex items-center gap-2"><span className="size-2.5 shrink-0 rounded-full" style={{ background: colors[i] }} /><span className="min-w-0 flex-1 truncate" title={r.name}>{r.name}</span><b className="font-semibold tabular-nums">{((r.value / total) * 100).toFixed(1)}%</b></li>)}</ul>
      </div>
    </Card>
  )
}

/** Horizontal bars in plain HTML: names and values are always readable. */
export function Bars({ rows, theme, currency, kind = 'money' }) {
  const top = Math.max(...rows.map((r) => Math.abs(r.value)), 1)
  return (
    <ul className="grid gap-3">{rows.map((r) => (
      <li key={r.name} className="text-[13px]" title={`${r.name}: ${show(r.value, kind, currency)}`}>
        <div className="mb-1 flex justify-between gap-3"><span className="truncate">{r.name}</span><b className="font-semibold tabular-nums">{show(r.value, kind, currency)}</b></div>
        <div className="h-3 rounded-r" style={{ background: theme.vars.soft }}><div className="h-full rounded-r" style={{ width: `${(Math.abs(r.value) / top) * 100}%`, background: r.value < 0 ? '#c2413b' : theme.palette[0] }} /></div>
      </li>
    ))}</ul>
  )
}

export function Quarters({ rows, theme, currency, className }) {
  const [a, b] = theme.palette
  const profit = rows[0].profit != null
  const { data, layout } = useMemo(() => {
    const bar = (key, name, color) => ({ type: 'bar', name, x: rows.map((r) => r.label), y: rows.map((r) => r[key] ?? 0), marker: { color, cornerradius: 4 }, customdata: rows.map((r) => money(r[key], currency)),
      text: rows.map((r) => short(r[key] ?? 0, currency)), textposition: 'outside', textangle: 0, textfont: { size: 10, color: theme.vars.ink }, cliponaxis: false, hovertemplate: `${name}: %{customdata}<extra></extra>` })
    const y = moneyTicks(rows.flatMap((r) => [r.revenue, r.profit ?? 0]), currency)
    y.range = [y.range[0], y.range[1] * 1.08] // room for the labels
    return { data: [bar('revenue', 'Revenue', a), ...(profit ? [bar('profit', 'Profit', b)] : [])], layout: { bargap: 0.35, bargroupgap: 0.08, margin: { l: 8, r: 8, t: 20, b: 8 }, xaxis: { type: 'category' }, yaxis: y } }
  }, [rows, theme, currency, a, b, profit])
  return <Card title="Quarterly performance" className={className} legend={profit && <Key items={[['Revenue', a], ['Profit', b]]} />}><Plot theme={theme} data={data} layout={layout} height={230} label="Bar chart of revenue by quarter" /></Card>
}

export function Heatmap({ data, theme, currency, className }) {
  const top = Math.max(...data.values.flat(), 1)
  return (
    <Card title="Revenue by region and category" className={className}>
      <div className="overflow-x-auto"><table style={{ borderCollapse: 'separate', borderSpacing: 3 }}>
        <thead><tr><th className="soft">Region</th>{data.columns.map((c) => <th key={c} className="soft">{c}</th>)}</tr></thead>
        <tbody>{data.rows.map((r, i) => <tr key={r}><td style={{ border: 0 }}>{r}</td>{data.values[i].map((v, j) => {
          const p = Math.max(0, v) / top
          return <td key={j} title={`${r}, ${data.columns[j]}: ${money(v, currency)}`} style={{ border: 0, borderRadius: 5, background: `color-mix(in srgb, ${theme.palette[0]} ${Math.round(6 + p * (theme.dark ? 55 : 94))}%, ${theme.vars.surface})`, color: p > 0.75 && !theme.dark ? '#fff' : theme.vars.ink }}>{short(v, currency)}</td>
        })}</tr>)}</tbody>
      </table></div>
    </Card>
  )
}

export function Monthly({ rows, currency, className }) {
  const cols = [['Revenue', 'revenue', 'money'], ...(rows[0].profit != null ? [['Profit', 'profit', 'money'], ['Margin', 'margin', 'percent']] : []), ['Orders', 'orders', 'count'], ...(rows[0].quantity != null ? [['Quantity', 'quantity', 'count']] : []), ['Avg. order', 'aov', 'money']]
  return (
    <section className={`card overflow-hidden ${className}`}>
      <h3 className="band px-4 py-2.5">Monthly summary</h3>
      <div className="overflow-x-auto"><table>
        <thead><tr className="soft"><th>Month</th>{cols.map((c) => <th key={c[0]}>{c[0]}</th>)}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r.period}><td>{r.label}</td>{cols.map(([n, k, kind]) => <td key={n}>{show(r[k], kind, currency)}</td>)}</tr>)}</tbody>
      </table></div>
    </section>
  )
}
