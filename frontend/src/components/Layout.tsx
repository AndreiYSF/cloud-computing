import { Link, NavLink, Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth'

export default function Layout() {
  const { user, loading, logout } = useAuth()
  const location = useLocation()

  if (loading) return <div className="page-loading">Se încarcă…</div>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />

  return (
    <div className="app">
      <header className="topbar">
        <Link to="/" className="brand">
          <span className="brand-mark" aria-hidden="true">✓</span> TaskFlow
        </Link>
        <nav className="nav">
          <NavLink to="/" end>Proiecte</NavLink>
          {user.role === 'admin' && <NavLink to="/users">Utilizatori</NavLink>}
        </nav>
        <div className="user-box">
          <span className="user-name">{user.display_name}</span>
          <span className={`badge badge-${user.role}`}>{user.role === 'admin' ? 'Admin' : 'Member'}</span>
          <button className="btn btn-ghost" onClick={logout}>Ieșire</button>
        </div>
      </header>
      <main className="content">
        <Outlet />
      </main>
    </div>
  )
}
