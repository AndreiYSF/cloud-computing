import { useEffect, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { api } from '../api'
import type { Role, User } from '../api'
import { useAuth } from '../auth'

export default function UsersPage() {
  const { user: me } = useAuth()
  const [users, setUsers] = useState<User[] | null>(null)
  const [search, setSearch] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    if (me?.role !== 'admin') return
    const timer = setTimeout(() => {
      api
        .get<User[]>(`/users?search=${encodeURIComponent(search)}`)
        .then(setUsers)
        .catch((err) => setError(err.message))
    }, 250)
    return () => clearTimeout(timer)
  }, [search, me])

  if (me?.role !== 'admin') return <Navigate to="/" replace />

  async function changeRole(user: User, role: Role) {
    setError('')
    try {
      const updated = await api.patch<User>(`/users/${user.id}`, { role })
      setUsers((list) => list?.map((u) => (u.id === updated.id ? updated : u)) ?? null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eroare')
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Utilizatori</h1>
          <p className="muted">Schimbă rolurile utilizatorilor. Primul cont creat e Admin.</p>
        </div>
      </div>
      <section className="card">
        <div className="filters">
          <input placeholder="Caută după nume sau email" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        {error && <p className="error">{error}</p>}
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Nume</th>
                <th>Email</th>
                <th>Rol</th>
              </tr>
            </thead>
            <tbody>
              {users?.map((u) => (
                <tr key={u.id}>
                  <td>{u.display_name}</td>
                  <td className="muted">{u.email}</td>
                  <td>
                    <select
                      value={u.role}
                      disabled={u.id === me.id}
                      onChange={(e) => changeRole(u, e.target.value as Role)}
                      aria-label={`Rol ${u.display_name}`}
                      style={{ width: 'auto' }}
                    >
                      <option value="member">Member</option>
                      <option value="admin">Admin</option>
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {users?.length === 0 && <p className="empty">Niciun utilizator găsit.</p>}
      </section>
    </>
  )
}
