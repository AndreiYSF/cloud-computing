import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import type { Project } from '../api'
import { useAuth } from '../auth'

export default function ProjectsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [projects, setProjects] = useState<Project[] | null>(null)
  const [error, setError] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.get<Project[]>('/projects').then(setProjects).catch((err) => setError(err.message))
  }, [])

  async function createProject(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const project = await api.post<Project>('/projects', { name, description: description || null })
      navigate(`/projects/${project.id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
      setBusy(false)
    }
  }

  const isAdmin = user?.role === 'admin'

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Proiecte</h1>
          <p className="muted">{isAdmin ? 'Toate proiectele din sistem.' : 'Proiectele în care ești membru.'}</p>
        </div>
        {isAdmin && !showForm && (
          <button className="btn btn-primary" onClick={() => setShowForm(true)}>Proiect nou</button>
        )}
      </div>

      {error && <p className="error">{error}</p>}

      {showForm && (
        <form className="card stack" onSubmit={createProject} style={{ marginBottom: '1.5rem' }}>
          <h2>Proiect nou</h2>
          <label>
            Nume
            <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} autoFocus />
          </label>
          <label>
            Descriere
            <textarea value={description} onChange={(e) => setDescription(e.target.value)} maxLength={5000} />
          </label>
          <div className="row">
            <button className="btn btn-primary" disabled={busy}>Creează</button>
            <button type="button" className="btn" onClick={() => setShowForm(false)}>Renunță</button>
          </div>
        </form>
      )}

      {projects === null && !error && <p className="muted">Se încarcă…</p>}
      {projects?.length === 0 && (
        <p className="empty card">
          {isAdmin ? 'Nu există proiecte. Creează primul proiect.' : 'Nu ești membru în niciun proiect încă.'}
        </p>
      )}
      <div className="grid">
        {projects?.map((project) => (
          <Link key={project.id} to={`/projects/${project.id}`} className="card project-card">
            <h3>{project.name}</h3>
            {project.description && <p>{project.description}</p>}
          </Link>
        ))}
      </div>
    </>
  )
}
