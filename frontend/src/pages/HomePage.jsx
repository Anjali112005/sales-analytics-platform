import { ArrowRight, Download, FileSpreadsheet, Pencil, SlidersHorizontal, Trash2, UploadCloud } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Confirm, ErrorNote, Loading, TopBar } from '../components/ui.jsx'
import { api, download, errorText } from '../lib/api'
import { count, fileName, when } from '../lib/format'

function Upload() {
  const go = useNavigate()
  const input = useRef()
  const [over, setOver] = useState(false)
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState('')

  async function send(file) {
    if (!file || progress !== null) return
    setError('')
    if (!/\.(xlsx|xls|csv)$/i.test(file.name)) return setError('Only .xlsx, .xls and .csv files are supported')
    if (file.size > 10 * 1024 * 1024) return setError('This file is over 10 MB')
    const body = new FormData()
    body.append('file', file)
    setProgress(0)
    try {
      const r = await api.post('/datasets/upload', body, { onUploadProgress: (e) => setProgress(Math.round((e.loaded / (e.total || file.size)) * 100)) })
      go(`/data/${r.data.id}`)
    } catch (e) {
      setError(errorText(e))
      setProgress(null)
    }
  }

  return (
    <div className="grid grid-cols-1 gap-3">
      <button type="button" disabled={progress !== null} onClick={() => input.current.click()}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); send(e.dataTransfer.files[0]) }}
        className={`flex w-full flex-col items-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors ${over ? 'border-brand bg-brand-soft' : 'border-[#a9bdd6] bg-white hover:bg-brand-soft'}`}>
        <UploadCloud size={36} className="text-brand" />
        <span className="mt-3 text-lg font-bold">{progress === null ? 'Drop a sales file here, or click to choose' : progress < 100 ? `Uploading ${progress}%` : 'Reading your file…'}</span>
        <span className="mt-1 text-sm text-muted">Excel or CSV, up to 10 MB. Any column names work.</span>
        {progress !== null && <span className="mt-4 h-2 w-64 max-w-full overflow-hidden rounded-full bg-line"><span className="block h-full bg-brand transition-all" style={{ width: `${progress}%` }} /></span>}
      </button>
      <input ref={input} type="file" accept=".xlsx,.xls,.csv" hidden aria-label="Sales file" onChange={(e) => { send(e.target.files[0]); e.target.value = '' }} />
      <ErrorNote>{error}</ErrorNote>
    </div>
  )
}

export default function HomePage() {
  const [user, setUser] = useState(null)
  const [data, setData] = useState(null)
  const [reports, setReports] = useState([])
  const [error, setError] = useState('')
  const [ask, setAsk] = useState(null)
  const [edit, setEdit] = useState(null)

  const load = useCallback(() => Promise.all([api.get('/auth/me'), api.get('/datasets'), api.get('/reports')])
    .then(([u, d, r]) => { setUser(u.data); setData(d.data); setReports(r.data) })
    .catch((e) => { setError(errorText(e)); setData((d) => d || []) }), [])
  useEffect(() => { load() }, [load])

  const act = (promise) => { setError(''); return promise.then(load).catch((e) => setError(errorText(e))) }

  return (
    <>
      <TopBar>{user && <span className="hidden text-sm font-medium text-muted sm:block">{user.name}</span>}</TopBar>
      <main className="mx-auto grid max-w-6xl grid-cols-1 gap-8 px-5 py-8">
        <Upload />
        <ErrorNote>{error}</ErrorNote>
        <section>
          <h1 className="mb-3 text-xl font-bold">Your datasets</h1>
          {!data ? <Loading /> : !data.length ? <p className="panel p-6 text-sm text-muted">Nothing here yet. Upload a file to make your first dashboard.</p> : (
            <ul className="panel divide-y divide-line">
              {data.map((d) => (
                <li key={d.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
                  <FileSpreadsheet className="shrink-0 text-brand" />
                  <div className="min-w-0 flex-1 basis-56">
                    {edit?.id === d.id ? (
                      <form onSubmit={(e) => { e.preventDefault(); act(api.patch(`/datasets/${d.id}`, { name: edit.name })); setEdit(null) }}>
                        <input autoFocus className="field max-w-sm" aria-label="Dataset name" value={edit.name} required maxLength={80} onChange={(e) => setEdit({ ...edit, name: e.target.value })} onBlur={() => setEdit(null)} onKeyDown={(e) => e.key === 'Escape' && setEdit(null)} />
                      </form>
                    ) : <p className="truncate font-semibold">{d.name}</p>}
                    <p className="text-sm text-muted">{count(d.clean_rows ?? d.rows)} rows, {when(d.created_at)}{d.status !== 'ready' && ', not prepared yet'}</p>
                  </div>
                  <div className="flex items-center gap-1">
                    <button className="btn px-2.5 text-muted hover:bg-brand-soft" title="Rename" aria-label={`Rename ${d.name}`} onClick={() => setEdit({ id: d.id, name: d.name })}><Pencil size={17} /></button>
                    <button className="btn px-2.5 text-muted hover:bg-red-50 hover:text-red-700" title="Delete" aria-label={`Delete ${d.name}`} onClick={() => setAsk({ url: `/datasets/${d.id}`, title: 'Delete this dataset?', text: `"${d.name}", its dashboard, chat history and saved reports will be deleted. This can't be undone.` })}><Trash2 size={17} /></button>
                    {d.status === 'ready' && <Link to={`/data/${d.id}`} className="btn btn-line ml-1"><SlidersHorizontal size={16} />Data</Link>}
                    <Link to={d.status === 'ready' ? `/dashboard/${d.id}` : `/data/${d.id}`} className="btn btn-main ml-1">{d.status === 'ready' ? 'Dashboard' : 'Prepare'}<ArrowRight size={16} /></Link>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
        {reports.length > 0 && (
          <section>
            <h2 className="mb-3 text-xl font-bold">Report history</h2>
            <ul className="panel divide-y divide-line">
              {reports.map((r) => (
                <li key={r.id} className="flex items-center gap-3 px-5 py-3">
                  <div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold">{r.title}</p><p className="truncate text-sm text-muted">{r.dataset_name}, {when(r.created_at)}, {Math.round(r.size / 1024)} KB</p></div>
                  <button className="btn btn-line" onClick={() => act(download({ url: `/reports/${r.id}` }, `${fileName(r.title)}.pdf`))}><Download size={16} />PDF</button>
                  <button className="btn px-2.5 text-muted hover:bg-red-50 hover:text-red-700" aria-label={`Delete report ${r.title}`} onClick={() => setAsk({ url: `/reports/${r.id}`, title: 'Delete this report?', text: 'The saved PDF will be deleted. Your dataset stays.' })}><Trash2 size={17} /></button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
      {ask && <Confirm title={ask.title} text={ask.text} action="Delete" onClose={() => setAsk(null)} onYes={() => act(api.delete(ask.url))} />}
    </>
  )
}
