import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { formatError } from "../utils/format";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const user = await login(username, password);
      navigate(`/${user.role.name}`);
    } catch (err) {
      setError(formatError(err, "Login failed"));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <header className="topbar">
        <div className="topbar-brand">
          <div className="topbar-title-row">
            <span className="topbar-logo">BatchLedger</span>
            <span className="topbar-sep">·</span>
            <span className="topbar-subtitle">Snack Factory ERP &amp; Movement Ledger</span>
          </div>
        </div>
      </header>
      <div className="container">
        <form className="card form-grid" onSubmit={handleSubmit}>
          <h2 style={{ margin: 0 }}>Sign In</h2>
          <p className="muted" style={{ margin: 0 }}>
            Enter your role credentials to open your workspace.
          </p>
          <label>
            Username
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="e.g. salesman.a"
              required
            />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>
          {error && <div className="alert alert-error">{error}</div>}
          <button type="submit" className="tap-btn" disabled={submitting}>
            {submitting ? "Signing in..." : "Sign in"}
          </button>
        </form>
      </div>
    </>
  );
}
