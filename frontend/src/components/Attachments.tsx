import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { Attachment, User } from '../api'
import { formatDateTime, formatSize } from '../format'

const MAX_MB = 10

export default function Attachments({ taskId, user }: { taskId: number; user: User }) {
  const [items, setItems] = useState<Attachment[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  const load = useCallback(() => {
    api.get<Attachment[]>(`/tasks/${taskId}/attachments`).then(setItems).catch((err) => setError(err.message))
  }, [taskId])

  useEffect(load, [load])

  async function upload(file: File) {
    setError('')
    if (file.size > MAX_MB * 1024 * 1024) {
      setError(`Fișierul depășește ${MAX_MB} MB.`)
      return
    }
    setBusy(true)
    try {
      const form = new FormData()
      form.append('file', file)
      await api.post(`/tasks/${taskId}/attachments`, form)
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    } finally {
      setBusy(false)
      if (input.current) input.current.value = ''
    }
  }

  async function download(attachment: Attachment) {
    setError('')
    try {
      // The API checks access and returns a short-lived link (SAS in Azure)
      const { url } = await api.get<{ url: string }>(`/attachments/${attachment.id}/download`)
      window.location.assign(url)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    }
  }

  async function remove(attachment: Attachment) {
    if (!confirm(`Ștergi „${attachment.file_name}”?`)) return
    try {
      await api.delete(`/attachments/${attachment.id}`)
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    }
  }

  return (
    <section className="card">
      <div className="row" style={{ marginBottom: '0.5rem' }}>
        <h2 style={{ margin: 0 }}>Atașamente ({items.length})</h2>
        <span className="spacer" />
        <label className="btn btn-sm" style={{ display: 'inline-block' }}>
          {busy ? 'Se încarcă…' : 'Adaugă fișier'}
          <input
            ref={input}
            type="file"
            hidden
            disabled={busy}
            onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
          />
        </label>
      </div>
      {items.length === 0 && <p className="muted">Niciun fișier atașat.</p>}
      <ul className="list">
        {items.map((a) => (
          <li key={a.id}>
            <div className="spacer">
              <button className="btn btn-ghost btn-sm" style={{ padding: 0, color: 'var(--primary)' }} onClick={() => download(a)}>
                {a.file_name}
              </button>
              <div className="muted small">
                {formatSize(a.size)} · {a.uploader.display_name} · {formatDateTime(a.created_at)}
              </div>
            </div>
            {(user.role === 'admin' || a.uploader.id === user.id) && (
              <button className="btn btn-sm btn-danger" onClick={() => remove(a)}>Șterge</button>
            )}
          </li>
        ))}
      </ul>
      {error && <p className="error" style={{ marginTop: '0.5rem' }}>{error}</p>}
    </section>
  )
}
