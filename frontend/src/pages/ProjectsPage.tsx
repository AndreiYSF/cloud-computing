import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import type { Project } from '../api'

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<Project[]>('/projects').then(setProjects).catch((err) => setError(err.message))
  }, [])

  return (
    <>
      <div className="page-header">
        <h1>Proiecte</h1>
      </div>
      {error && <p className="error">{error}</p>}
      {projects?.length === 0 && <p className="empty">Nu ești membru în niciun proiect încă.</p>}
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
