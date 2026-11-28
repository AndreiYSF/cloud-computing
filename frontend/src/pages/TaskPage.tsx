import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import type { Comment, Project, Task, TaskStatus, UserBrief } from '../api'
import { useAuth } from '../auth'
import Attachments from '../components/Attachments'
import TaskForm from '../components/TaskForm'
import type { TaskFormValues } from '../components/TaskForm'
import { PRIORITY_LABEL, STATUS_LABEL, formatDateTime, isOverdue } from '../format'

export default function TaskPage() {
  const { taskId } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const [task, setTask] = useState<Task | null>(null)
  const [project, setProject] = useState<Project | null>(null)
  const [members, setMembers] = useState<UserBrief[]>([])
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(false)

  useEffect(() => {
    api
      .get<Task>(`/tasks/${taskId}`)
      .then((t) => {
        setTask(t)
        api.get<Project>(`/projects/${t.project_id}`).then(setProject).catch(() => {})
        api.get<UserBrief[]>(`/projects/${t.project_id}/members`).then(setMembers).catch(() => {})
      })
      .catch((err) => setError(err.message))
  }, [taskId])

  if (error && !task) return <p className="error">{error}</p>
  if (!task || !user) return <p className="muted">Se încarcă…</p>

  const isAdmin = user.role === 'admin'
  const canChangeStatus = isAdmin || task.assignee?.id === user.id

  async function changeStatus(status: TaskStatus) {
    setError('')
    try {
      setTask(await api.patch<Task>(`/tasks/${taskId}`, { status }))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    }
  }

  async function save(values: TaskFormValues) {
    setTask(await api.patch<Task>(`/tasks/${taskId}`, values))
    setEditing(false)
  }

  async function remove() {
    if (!task || !confirm('Ștergi task-ul?')) return
    try {
      await api.delete(`/tasks/${taskId}`)
      navigate(`/projects/${task.project_id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <div className="breadcrumb">
            <Link to="/">Proiecte</Link> / <Link to={`/projects/${task.project_id}`}>{project?.name ?? '…'}</Link> /
          </div>
          <h1>{task.title}</h1>
        </div>
        {isAdmin && !editing && (
          <div className="row">
            <button className="btn" onClick={() => setEditing(true)}>Editează</button>
            <button className="btn btn-danger" onClick={remove}>Șterge</button>
          </div>
        )}
      </div>

      {error && <p className="error">{error}</p>}

      <div className="split">
        <div className="stack">
          <section className="card">
            {editing ? (
              <TaskForm
                initial={task}
                members={members}
                submitLabel="Salvează"
                onSubmit={save}
                onCancel={() => setEditing(false)}
              />
            ) : (
              <>
                <h2>Descriere</h2>
                {task.description ? <p className="description">{task.description}</p> : <p className="muted">Fără descriere.</p>}
              </>
            )}
          </section>
          <Attachments taskId={task.id} user={user} />
          <Comments taskId={task.id} />
        </div>

        <aside className="card">
          <dl className="meta">
            <dt>Status</dt>
            <dd>
              {canChangeStatus ? (
                <select value={task.status} onChange={(e) => changeStatus(e.target.value as TaskStatus)} aria-label="Status">
                  {(Object.keys(STATUS_LABEL) as TaskStatus[]).map((s) => (
                    <option key={s} value={s}>{STATUS_LABEL[s]}</option>
                  ))}
                </select>
              ) : (
                <span className={`badge badge-${task.status}`}>{STATUS_LABEL[task.status]}</span>
              )}
            </dd>
            <dt>Prioritate</dt>
            <dd><span className={`badge badge-${task.priority}`}>{PRIORITY_LABEL[task.priority]}</span></dd>
            <dt>Deadline</dt>
            <dd className={isOverdue(task.deadline, task.status) ? 'overdue' : ''}>{formatDateTime(task.deadline)}</dd>
            <dt>Asignat</dt>
            <dd>{task.assignee?.display_name ?? '—'}</dd>
            <dt>Creat</dt>
            <dd>{formatDateTime(task.created_at)}</dd>
            <dt>Actualizat</dt>
            <dd>{formatDateTime(task.updated_at)}</dd>
          </dl>
        </aside>
      </div>
    </>
  )
}

function Comments({ taskId }: { taskId: number }) {
  const [comments, setComments] = useState<Comment[]>([])
  const [body, setBody] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    api.get<Comment[]>(`/tasks/${taskId}/comments`).then(setComments).catch((err) => setError(err.message))
  }, [taskId])

  useEffect(load, [load])

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.post(`/tasks/${taskId}/comments`, { body })
      setBody('')
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2>Comentarii ({comments.length})</h2>
      {comments.length === 0 && <p className="muted">Niciun comentariu încă.</p>}
      {comments.map((c) => (
        <div key={c.id} className="comment">
          <div className="comment-meta">
            <strong>{c.author.display_name}</strong> · {formatDateTime(c.created_at)}
          </div>
          <div className="comment-body">{c.body}</div>
        </div>
      ))}
      <form className="stack" onSubmit={submit} style={{ marginTop: '1rem' }}>
        <textarea
          placeholder="Scrie un comentariu…"
          value={body}
          onChange={(e) => setBody(e.target.value)}
          required
          maxLength={5000}
        />
        {error && <p className="error">{error}</p>}
        <div>
          <button className="btn btn-primary" disabled={busy || !body.trim()}>Trimite</button>
        </div>
      </form>
    </section>
  )
}
