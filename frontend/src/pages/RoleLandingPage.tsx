import { useAuth } from "../auth/AuthContext";

interface RoleLandingProps {
  title: string;
  summary: string;
}

export function RoleLandingPage({ title, summary }: RoleLandingProps) {
  const { user, logout } = useAuth();

  return (
    <>
      <header className="topbar">
        <h1>BatchLedger</h1>
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <span className="badge">{user?.role.name}</span>
          <span>{user?.full_name}</span>
          <button className="secondary" onClick={() => void logout()}>
            Logout
          </button>
        </div>
      </header>
      <main className="container">
        <div className="card">
          <h2 style={{ marginTop: 0 }}>{title}</h2>
          <p>{summary}</p>
          <p style={{ color: "#57534e", fontSize: "0.875rem" }}>
            Phase 1 skeleton active. Role routes and server-side RBAC are wired; domain
            workflows will be added across Phases 2–12.
          </p>
        </div>
      </main>
    </>
  );
}
