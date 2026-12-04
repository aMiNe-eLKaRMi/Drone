import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppProvider, useApp } from "./context";
import { ErrorState, Loading } from "./components";
import { AuthPage } from "./pages/AuthPage";
import { Layout } from "./pages/Layout";
import { Dashboard } from "./pages/Dashboard";
import { RecordsPage } from "./pages/RecordsPage";
import { DetailPage } from "./pages/DetailPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SaadaPage } from "./pages/SaadaPage";
import { InspectionsPage } from "./pages/InspectionsPage";
import { AnomaliesPage } from "./pages/AnomaliesPage";
import { AiAnalysisPage } from "./pages/AiAnalysisPage";
import "./styles.css";

function App() {
  const { user, loading, startupError } = useApp();
  if (loading) return <Loading />;
  if (startupError)
    return (
      <ErrorState
        message={startupError}
        retry={() => window.location.reload()}
      />
    );
  return (
    <Routes>
      <Route
        path="/connexion"
        element={user ? <Navigate to="/app" replace /> : <AuthPage />}
      />
      <Route path="/activer" element={<AuthPage mode="activate" />} />
      <Route
        path="/mot-de-passe-oublie"
        element={<AuthPage mode="request" />}
      />
      <Route path="/reinitialiser" element={<AuthPage mode="reset" />} />
      <Route
        path="/app"
        element={user ? <Layout /> : <Navigate to="/connexion" replace />}
      >
        <Route index element={<Dashboard />} />
        <Route path="profil" element={<ProfilePage />} />
        <Route path="saada" element={<SaadaPage />} />
        {/* Saada missions for administrators; clients and technicians keep
            their own inspection list (they were shown the empty Saada page). */}
        <Route path="inspections" element={user?.role === "admin" ? <InspectionsPage /> : <RecordsPage kind="inspections" />} />
        <Route path="inspections-terrain" element={user?.role === "admin" ? <RecordsPage kind="inspections" /> : <Navigate to="/app/inspections" replace />} />
        <Route path="anomalies" element={<AnomaliesPage />} />
        <Route path="analyse-ia" element={user?.role === "admin" ? <AiAnalysisPage /> : <Navigate to="/app" replace />} />
        <Route path=":kind" element={<RecordsPage />} />
        <Route path=":kind/:id" element={<DetailPage />} />
      </Route>
      <Route
        path="*"
        element={<Navigate to={user ? "/app" : "/connexion"} replace />}
      />
    </Routes>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <AppProvider>
        <App />
      </AppProvider>
    </BrowserRouter>
  </React.StrictMode>,
);
