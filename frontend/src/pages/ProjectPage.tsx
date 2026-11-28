import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import type { Priority, Project, Task, TaskStatus, UserBrief } from '../api'
import { useAuth } from '../auth'
import MembersPanel from '../components/MembersPanel'
import TaskForm from '../components/TaskForm'
import type { TaskFormValues } from '../components/TaskForm'
import { PRIORITY_LABEL, STATUS_LABEL, formatDateTime, isOverdue } from '../format'

export default function ProjectPage() {
  const { projectId } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const isAdmin = user?.role === 'admin'

  const [project, setProject] = useState<Project | null>(null)
  const [members, setMembers] = useState<UserBrief[]>([])
  const [tasks, setTasks] = useState<Task[] | null>(null)
  const [error, setError] = useState('')
  const [status, setStatus] = useState<TaskStatus | ''>('')
  const [priority, setPriority] = useState<Priority | ''>('')
  const [assignee, setAssignee] = useState('')
  const [creating, setCreating] = useState(false)
  const [editing, setEditing] = useState(false)

  const loadMembers = useCallback(() => {
    api.get<UserBrief[]>(`/projects/${projectId}/members`).then(setMembers).catch(() => {})
  }, [projectId])

  const loadTasks = useCallback(() => {
    const params = new URLSearchParams()
    if (status) params.set('status', status)
    if (priority) params.set('priority', priority)
    if (assignee) params.set('assignee', assignee)
    api
      .get<Task[]>(`/projects/${projectId}/tasks?${params}`)
      .then(setTasks)
      .catch((err) => setError(err.message))
  }, [projectId, status, priority, assignee])

  useEffect(() => {
    api.get<Project>(`/projects/${projectId}`).then(setProject).catch((err) => setError(err.message))
    loadMembers()
  }, [projectId, loadMembers])

  useEffect(loadTasks, [loadTasks])

  async function createTask(values: TaskFormValues) {
    await api.post(`/projects/${projectId}/tasks`, values)
    setCreating(false)
    loadTasks()
  }

  async function deleteProject() {
    if (!confirm('Ștergi proiectul cu toate task-urile lui?')) return
    try {
      await api.delete(`/projects/${projectId}`)
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    }
  }

  if (error && !project) return <p className="error">{error}</p>
  if (!project) return <p className="muted">Se încarcă…</p>

  return (
    <>
      <div className="page-header">
        <div>
          <div className="breadcrumb"><Link to="/">Proiecte</Link> /</div>
          <h1>{project.name}</h1>
          {project.description && <p className="muted description">{project.description}</p>}
        </div>
        {isAdmin && !editing && (
          <div className="row">
            <button className="btn" onClick={() => setEditing(true)}>Editează</button>
            <button className="btn btn-danger" onClick={deleteProject}>Șterge</button>
          </div>
        )}
      </div>

      {editing && (
        <ProjectEditForm
          project={project}
          onSaved={(p) => {
            setProject(p)
            setEditing(false)
          }}
          onCancel={() => setEditing(false)}
        />
      )}

      {error && <p className="error">{error}</p>}

      <div className="split">
        <section className="card">
          <div className="row" style={{ marginBottom: '0.75rem' }}>
            <h2 style={{ margin: 0 }}>Task-uri</h2>
            <span className="spacer" />
            {isAdmin && !creating && (
              <button className="btn btn-primary btn-sm" onClick={() => setCreating(true)}>Task nou</button>
            )}
          </div>

          {creating && (
            <div className="card" style={{ marginBottom: '1rem', background: 'var(--surface-2)' }}>
              <TaskForm members={members} submitLabel="Creează task" onSubmit={createTask} onCancel={() => setCreating(false)} />
            </div>
          )}

          <div className="filters">
            <select value={status} onChange={(e) => setStatus(e.target.value as TaskStatus | '')} aria-label="Status">
              <option value="">Orice status</option>
              {(Object.keys(STATUS_LABEL) as TaskStatus[]).map((s) => (
                <option key={s} value={s}>{STATUS_LABEL[s]}</option>
              ))}
            </select>
            <select value={priority} onChange={(e) => setPriority(e.target.value as Priority | '')} aria-label="Prioritate">
              <option value="">Orice prioritate</option>
              {(Object.keys(PRIORITY_LABEL) as Priority[]).map((p) => (
                <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>
              ))}
            </select>
            <select value={assignee} onChange={(e) => setAssignee(e.target.value)} aria-label="Asignat">
              <option value="">Oricine</option>
              <option value="me">Asignate mie</option>
              {members.map((m) => (
                <option key={m.id} value={m.id}>{m.display_name}</option>
              ))}
            </select>
          </div>

          {tasks?.length === 0 && <p className="empty">Niciun task.</p>}
          {tasks && tasks.length > 0 && (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Titlu</th>
                    <th>Status</th>
                    <th>Prioritate</th>
                    <th>Deadline</th>
                    <th>Asignat</th>
                  </tr>
                </thead>
                <tbody>
                  {tasks.map((task) => (
                    <tr key={task.id}>
                      <td><Link to={`/tasks/${task.id}`}>{task.title}</Link></td>
                      <td><span className={`badge badge-${task.status}`}>{STATUS_LABEL[task.status]}</span></td>
                      <td><span className={`badge badge-${task.priority}`}>{PRIORITY_LABEL[task.priority]}</span></td>
                      <td className={isOverdue(task.deadline, task.status) ? 'overdue' : ''}>{formatDateTime(task.deadline)}</td>
                      <td>{task.assignee?.display_name ?? <span className="muted">—</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <MembersPanel
          projectId={project.id}
          members={members}
          isAdmin={isAdmin}
          onChange={() => {
            loadMembers()
            loadTasks()
          }}
        />
      </div>
    </>
  )
}

function ProjectEditForm({
  project,
  onSaved,
  onCancel,
}: {
  project: Project
  onSaved: (project: Project) => void
  onCancel: () => void
}) {
  const [name, setName] = useState(project.name)
  const [description, setDescription] = useState(project.description ?? '')
  const [error, setError] = useState('')

  async function save(event: FormEvent) {
    event.preventDefault()
    try {
      onSaved(await api.patch<Project>(`/projects/${project.id}`, { name, description: description || null }))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    }
  }

  return (
    <form className="card stack" onSubmit={save} style={{ marginBottom: '1.5rem' }}>
      <label>
        Nume
        <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} />
      </label>
      <label>
        Descriere
        <textarea value={description} onChange={(e) => setDescription(e.target.value)} maxLength={5000} />
      </label>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button className="btn btn-primary">Salvează</button>
        <button type="button" className="btn" onClick={onCancel}>Renunță</button>
      </div>
    </form>
  )
}
