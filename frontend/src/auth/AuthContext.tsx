import React, { createContext, useContext, useEffect, useState } from "react";
import { apiFetch } from "../api/client";

export type RoleName = "salesman" | "admin" | "production" | "auditor" | "owner";

export interface AuthUser {
  id: number;
  username: string;
  full_name: string;
  is_active: boolean;
  role: {
    id: number;
    name: RoleName;
    description: string;
  };
}

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<AuthUser>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<AuthUser>("/auth/me")
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  async function login(username: string, password: string): Promise<AuthUser> {
    const loggedIn = await apiFetch<AuthUser>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    setUser(loggedIn);
    return loggedIn;
  }

  async function logout(): Promise<void> {
    await apiFetch<void>("/auth/logout", { method: "POST" });
    setUser(null);
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
