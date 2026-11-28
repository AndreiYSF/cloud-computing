import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import type { User, UserBrief } from '../api'

interface Props {
  projectId: number
  members: UserBrief[]
  isAdmin: boolean
  onChange: () => void
}

export default function MembersPanel({ projectId, members, isAdmin, onChange }: Props) {
  const [search, setSearch] = useState('')
  const [results, setResults] = useState<User[] | null>(null)
  const [error, setError] = useState('')

  const memberIds = new Set(members.map((m) => m.id))

  async function find(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      setResults(await api.get<User[]>(`/users?search=${encodeURIComponent(search)}`))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    }
  }

  async function run(action: () => Promise<unknown>) {
    setError('')
    try {
      await action()
      onChange()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    }
  }

  return (
    <section className="card">
      <h2>Membri ({members.length})</h2>
      <ul className="list">
        {members.map((m) => (
          <li key={m.id}>
            <div className="spacer">
              <div>{m.display_name}</div>
              <div className="muted small">{m.email}</div>
            </div>
            {isAdmin && (
              <button
                className="btn btn-sm btn-danger"
                onClick={() => run(() => api.delete(`/projects/${projectId}/members/${m.id}`))}
              >
                Scoate
              </button>
            )}
          </li>
        ))}
      </ul>

      {isAdmin && (
        <>
          <form className="row" onSubmit={find} style={{ marginTop: '1rem' }}>
            <input
              placeholder="Caută utilizator (nume / email)"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ flex: 1, width: 'auto' }}
            />
            <button className="btn">Caută</button>
          </form>
          {results && (
            <ul className="list">
              {results.filter((u) => !memberIds.has(u.id)).length === 0 && (
                <li className="muted small">Niciun utilizator nou găsit. Utilizatorii trebuie să-și creeze cont întâi.</li>
              )}
              {results
                .filter((u) => !memberIds.has(u.id))
                .map((u) => (
                  <li key={u.id}>
                    <div className="spacer">
                      <div>{u.display_name}</div>
                      <div className="muted small">{u.email}</div>
                    </div>
                    <button
                      className="btn btn-sm"
                      onClick={() =>
                        run(async () => {
                          await api.post(`/projects/${projectId}/members/${u.id}`)
                          setResults((r) => r?.filter((x) => x.id !== u.id) ?? null)
                        })
                      }
                    >
                      Adaugă
                    </button>
                  </li>
                ))}
            </ul>
          )}
        </>
      )}
      {error && <p className="error" style={{ marginTop: '0.75rem' }}>{error}</p>}
    </section>
  )
}
