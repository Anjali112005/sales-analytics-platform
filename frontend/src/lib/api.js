import axios from 'axios'

export const api = axios.create({ baseURL: (import.meta.env.VITE_API_URL || 'http://localhost:8000') + '/api' })

// "Remember me" keeps the session after the browser closes.
const stores = () => [localStorage, sessionStorage]
export const session = {
  get: () => stores().map((s) => s.getItem('token')).find(Boolean),
  set: (token, remember) => { session.clear(); (remember ? localStorage : sessionStorage).setItem('token', token) },
  clear: () => stores().forEach((s) => s.removeItem('token')),
}

api.interceptors.request.use((c) => {
  const t = session.get()
  if (t) c.headers.Authorization = `Bearer ${t}`
  return c
})
api.interceptors.response.use((r) => r, (e) => {
  if (e.response?.status === 401 && session.get()) {
    session.clear()
    window.location.assign('/login')
  }
  return Promise.reject(e)
})

export function errorText(e) {
  const d = e.response?.data?.detail
  if (typeof d === 'string') return d
  return e.response ? 'Something went wrong. Please try again' : "The server can't be reached. Check that the backend is running"
}

export function saveBlob(blob, name) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 5000)
}

export async function download(config, name) {
  try {
    const r = await api({ ...config, responseType: 'blob' })
    saveBlob(r.data, name)
  } catch (e) {
    // With blob responses the error message arrives as a blob too.
    if (e.response?.data instanceof Blob) {
      try { e.response.data = JSON.parse(await e.response.data.text()) } catch { e.response.data = {} }
    }
    throw e
  }
}
