import React from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { RoleName, useAuth } from "./auth/AuthContext";
import { LoginPage } from "./pages/LoginPage";
import { RoleLandingPage } from "./pages/RoleLandingPage";

function RequireRole({
  allowed,
  children,
}: {
  allowed: RoleName[];
  children: React.ReactElement;
}) {
  const { user, loading } = useAuth();
  if (loading) {
    return <div className="container">Loading session...</div>;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (!allowed.includes(user.role.name)) {
    return <Navigate to={`/${user.role.name}`} replace />;
  }
  return children;
}

function HomeRedirect() {
  const { user, loading } = useAuth();
  if (loading) {
    return <div className="container">Loading session...</div>;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <Navigate to={`/${user.role.name}`} replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/salesman"
        element={
          <RequireRole allowed={["salesman"]}>
            <RoleLandingPage
              title="Salesman Mobile Workspace"
              summary="Quick order capture, offline outbox queue, and own customer sales."
            />
          </RequireRole>
        }
      />
      <Route
        path="/admin"
        element={
          <RequireRole allowed={["admin"]}>
            <RoleLandingPage
              title="Admin Desk"
              summary="Orders inbox, stock coverage checks, GST invoicing, dispatch, payments, and masters."
            />
          </RequireRole>
        }
      />
      <Route
        path="/production"
        element={
          <RequireRole allowed={["production"]}>
            <RoleLandingPage
              title="Production Floor"
              summary="Purchases/GRN, raw & packaging stock, and production runs with live variance."
            />
          </RequireRole>
        }
      />
      <Route
        path="/auditor"
        element={
          <RequireRole allowed={["auditor"]}>
            <RoleLandingPage
              title="Auditor Portal (Read-Only)"
              summary="GSTR-1/3B, registers, stock ledger, variance, and Excel/CSV/PDF exports."
            />
          </RequireRole>
        }
      />
      <Route
        path="/owner"
        element={
          <RequireRole allowed={["owner"]}>
            <RoleLandingPage
              title="Owner Dashboard"
              summary="Daily orders, low-stock & variance alerts, packet costing, and receivables."
            />
          </RequireRole>
        }
      />
      <Route path="*" element={<HomeRedirect />} />
    </Routes>
  );
}
