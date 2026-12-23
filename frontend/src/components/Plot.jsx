import Plotly from 'plotly.js-basic-dist-min'
import { useEffect, useRef } from 'react'
import { short } from '../lib/format'

/** A small React wrapper around Plotly: redraws on new data and resizes with its card. */
export default function Plot({ data, layout, height = 250, label, theme }) {
  const ref = useRef()
  useEffect(() => {
    const v = theme.vars
    const axis = { gridcolor: v.line, zerolinecolor: v.line, linecolor: v.line, tickfont: { color: v.muted }, fixedrange: true, automargin: true }
    Plotly.react(ref.current, data, {
      font: { family: 'Montserrat Variable, sans-serif', size: 11, color: v.ink }, paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
      margin: { l: 8, r: 8, t: 8, b: 8 }, height, showlegend: false, hoverlabel: { bgcolor: v.ink, font: { color: v.surface, family: 'Montserrat Variable, sans-serif' }, bordercolor: v.ink },
      ...layout, xaxis: { ...axis, showgrid: false, ...layout?.xaxis }, yaxis: { ...axis, ...layout?.yaxis },
    }, { displayModeBar: false, responsive: false })
  }, [data, layout, height, theme])
  useEffect(() => {
    const el = ref.current
    const watch = new ResizeObserver(() => { if (el.offsetWidth && el._fullLayout) Plotly.Plots.resize(el) })
    watch.observe(el)
    return () => { watch.disconnect(); Plotly.purge(el) }
  }, [])
  return <div ref={ref} role="img" aria-label={label} style={{ height }} />
}

export const OTHER = '#8793a1'

/** Round axis steps written the Indian way (₹5L, ₹1Cr) instead of Plotly's 0.5M. */
export function moneyTicks(values, currency) {
  const max = Math.max(...values, 0), min = Math.min(...values, 0)
  const rough = (max - min || 1) / 4
  const unit = 10 ** Math.floor(Math.log10(rough))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * unit).find((s) => s >= rough)
  const ticks = []
  for (let t = Math.floor(min / step) * step; t <= Math.ceil(max / step) * step + step / 2; t += step) ticks.push(Math.abs(t) < step / 1e6 ? 0 : t)
  return { tickvals: ticks, ticktext: ticks.map((t) => short(t, currency)), range: [ticks[0], ticks.at(-1) * 1.02] }
}
