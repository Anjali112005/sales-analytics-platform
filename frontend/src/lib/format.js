const SYMBOL = { INR: '₹', USD: '$' }
const locale = (c) => (c === 'INR' ? 'en-IN' : 'en-US')

export function count(n, c = 'INR') {
  return n == null ? '–' : Number(n).toLocaleString(locale(c), { maximumFractionDigits: 1 })
}
export function money(n, c = 'INR') {
  if (n == null) return '–'
  const d = Math.abs(n) >= 1000 ? 0 : 2
  return (n < 0 ? '-' : '') + SYMBOL[c] + Math.abs(n).toLocaleString(locale(c), { minimumFractionDigits: d, maximumFractionDigits: d })
}
export function short(n, c = 'INR') {
  const steps = c === 'INR' ? [[1e7, 'Cr'], [1e5, 'L'], [1e3, 'K']] : [[1e9, 'B'], [1e6, 'M'], [1e3, 'K']]
  const s = steps.find(([size]) => Math.abs(n) >= size)
  return (n < 0 ? '-' : '') + SYMBOL[c] + (s ? +(Math.abs(n) / s[0]).toFixed(1) + s[1] : Math.round(Math.abs(n)))
}
export function show(n, kind, c) {
  if (n == null) return '–'
  return kind === 'money' ? money(n, c) : kind === 'percent' ? `${n.toFixed(1)}%` : count(n, c)
}
export const when = (d) => new Date(d).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
export const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
export const fileName = (s) => s.replace(/[^\p{L}\p{N} _-]/gu, '').trim() || 'dashboard'
