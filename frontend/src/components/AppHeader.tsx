import React from "react";
import { useAuth } from "../auth/AuthContext";

interface AppHeaderProps {
  subtitle: string;
  extra?: React.ReactNode;
}

export function AppHeader({ subtitle, extra }: AppHeaderProps) {
  const { user, logout } = useAuth();

  return (
    <header className="topbar">
      <div className="topbar-brand">
        <div className="topbar-title-row">
          <span className="topbar-logo">BatchLedger</span>
          <span className="topbar-sep">·</span>
          <span className="topbar-subtitle">{subtitle}</span>
        </div>
      </div>
      <div className="topbar-actions">
        {extra}
        {user && (
          <div className="topbar-user">
            <span className="badge badge-header">{user.role.name}</span>
            <span className="topbar-username">{user.full_name}</span>
          </div>
        )}
        <button type="button" className="btn-header" onClick={() => void logout()}>
          Logout
        </button>
      </div>
    </header>
  );
}
