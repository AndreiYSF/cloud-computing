import { useState } from 'react'
import type { FormEvent } from 'react'
import type { Priority, Task, UserBrief } from '../api'
import { PRIORITY_LABEL, fromLocalInput, toLocalInput } from '../format'

export interface TaskFormValues {
  title: string
  description: string | null
  priority: Priority
  deadline: string | null
  assignee_id: number | null
}

interface Props {
  initial?: Task
  members: UserBrief[]
  submitLabel: string
  onSubmit: (values: TaskFormValues) => Promise<void>
  onCancel: () => void
}

export default function TaskForm({ initial, members, submitLabel, onSubmit, onCancel }: Props) {
  const [title, setTitle] = useState(initial?.title ?? '')
  const [description, setDescription] = useState(initial?.description ?? '')
  const [priority, setPriority] = useState<Priority>(initial?.priority ?? 'medium')
  const [deadline, setDeadline] = useState(toLocalInput(initial?.deadline ?? null))
  const [assignee, setAssignee] = useState(initial?.assignee ? String(initial.assignee.id) : '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await onSubmit({
        title,
        description: description || null,
        priority,
        deadline: fromLocalInput(deadline),
        assignee_id: assignee ? Number(assignee) : null,
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
      setBusy(false)
    }
  }

  return (
    <form className="stack" onSubmit={submit}>
      <label>
        Titlu
        <input value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} autoFocus />
      </label>
      <label>
        Descriere
        <textarea value={description} onChange={(e) => setDescription(e.target.value)} maxLength={10000} />
      </label>
      <div className="form-row">
        <label>
          Prioritate
          <select value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
            {(Object.keys(PRIORITY_LABEL) as Priority[]).map((p) => (
              <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>
            ))}
          </select>
        </label>
        <label>
          Deadline
          <input type="datetime-local" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
        </label>
        <label>
          Asignat
          <select value={assignee} onChange={(e) => setAssignee(e.target.value)}>
            <option value="">— nimeni —</option>
            {members.map((m) => (
              <option key={m.id} value={m.id}>{m.display_name}</option>
            ))}
          </select>
        </label>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button className="btn btn-primary" disabled={busy}>{submitLabel}</button>
        <button type="button" className="btn" onClick={onCancel}>Renunță</button>
      </div>
    </form>
  )
}
