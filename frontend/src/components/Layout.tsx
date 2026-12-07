import { Link, Outlet, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { LEGACY_BASE } from "../config";

export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    await logout();
    navigate("/login");
  }

  return (
    <div className="app-shell">
      <header className="site-header">
        <Link className="brand" to="/">
          Chess Trainer
        </Link>
        <nav className="nav">
          <Link to="/">Training sets</Link>
          <a href={`${LEGACY_BASE}/analysis/`}>Analysis</a>
          <a href={`${LEGACY_BASE}/books/`}>Books</a>
          <a href={`${LEGACY_BASE}/review/`}>Review</a>
          <Link to="/rework">Re-work</Link>
        </nav>
        <div className="nav-user">
          <span>{user?.username}</span>
          <button type="button" onClick={handleLogout}>
            Log out
          </button>
        </div>
      </header>
      <main className="container">
        <Outlet />
      </main>
    </div>
  );
}
