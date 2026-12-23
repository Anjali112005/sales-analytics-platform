import { ArrowDown, ArrowUp, BadgeIndianRupee, Boxes, CircleDollarSign, Package, Percent, Receipt, ShoppingCart, TrendingUp, Users } from 'lucide-react'
import { show } from '../lib/format'

const ICONS = { profit: TrendingUp, profit_margin: Percent, orders: ShoppingCart, average_order_value: Receipt, quantity: Package, customers: Users, products: Boxes }
const SERIES = { revenue: 'revenue', profit: 'profit', profit_margin: 'margin', orders: 'orders', average_order_value: 'aov', quantity: 'quantity' }

function Spark({ values, color }) {
  const v = values.slice(-12).map((x) => Math.max(0, x || 0))
  const top = Math.max(...v, 1)
  return <span className="flex h-8 items-end gap-[3px]" aria-hidden="true">{v.map((x, i) => <span key={i} className="w-[5px] rounded-t-sm" style={{ height: `${Math.max(6, (x / top) * 100)}%`, background: color }} />)}</span>
}

/** Four card styles. The theme decides which one is used. */
export default function Kpis({ items, months, theme, currency }) {
  const style = theme.kpi
  const dark = theme.dark
  return (
    <div className="kpis">
      {items.map((k, i) => {
        const Icon = k.key === 'revenue' ? (currency === 'INR' ? BadgeIndianRupee : CircleDollarSign) : ICONS[k.key]
        const center = style === 'plain' ? 'text-center items-center' : ''
        const good = k.change > 0
        return (
          <div key={k.key} className="card flex items-center gap-3 p-3.5" style={style === 'edge' ? { borderLeft: `9px solid ${theme.vars.primary}` } : undefined}>
            {style === 'icon' && <span className="grid size-10 shrink-0 place-items-center rounded-full" style={{ background: theme.vars.primary, color: dark ? theme.vars.bg : '#fff' }}><Icon size={20} /></span>}
            <div className={`flex min-w-0 flex-1 flex-col ${center}`}>
              <span className="soft text-xs font-medium">{k.label}</span>
              <b className="text-[19px] leading-7 tabular-nums">{show(k.value, k.kind, currency)}</b>
              {k.change != null && (
                <span className="soft flex flex-wrap items-center gap-1 text-[11px]">
                  {k.change !== 0 && <span className="flex items-center font-semibold" style={{ color: good ? (dark ? '#4cc38a' : '#0f7a3d') : (dark ? '#ff8f87' : '#b3261e') }}>{good ? <ArrowUp size={12} /> : <ArrowDown size={12} />}<span className="sr-only">{good ? 'up' : 'down'}</span>{Math.abs(k.change)}{k.change_unit === '%' ? '%' : ' pts'}</span>}
                  {k.change === 0 ? 'Same ' : ''}{k.change_label}
                </span>
              )}
            </div>
            {style === 'spark' && SERIES[k.key] && months.length > 2 && <Spark values={months.map((m) => m[SERIES[k.key]])} color={theme.palette[i % 2]} />}
          </div>
        )
      })}
    </div>
  )
}
