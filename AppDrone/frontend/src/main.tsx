import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes, useParams } from "react-router-dom";
import { AppProvider, useApp } from "./context";
import { ErrorState, Loading } from "./components";
import { AuthPage } from "./pages/AuthPage";
import { Layout } from "./pages/Layout";
import { Dashboard } from "./pages/Dashboard";
import { RecordsPage } from "./pages/RecordsPage";
import { DetailPage } from "./pages/DetailPage";
import { ProfilePage } from "./pages/ProfilePage";
import "./styles.css";

// A-14: heavy admin pages (3D model, gallery, AI review) are split from the
// main bundle and loaded on first visit.
const SaadaPage = React.lazy(() => import("./pages/SaadaPage").then((m) => ({ default: m.SaadaPage })));
const InspectionsPage = React.lazy(() => import("./pages/InspectionsPage").then((m) => ({ default: m.InspectionsPage })));
import { InspectionExplorer } from "./pages/hub/InspectionExplorer";
import { InspectionDetail } from "./pages/hub/InspectionDetail";
import { ReportsPage } from "./pages/hub/Reports";
import { InterventionDetail, InterventionsList } from "./pages/hub/Interventions";
import { MyProperties, NotificationsPage, TechDashboard } from "./pages/hub/Spaces";
import { PageHeader } from "./components";
import "./hub.css";

// gg0108: pages a client or a technician may open; any other list redirects.
const CLIENT_KINDS = new Set(["apartments"]);

function InspectionsTerrain() {
  return (
    <div className="hx-page">
      <PageHeader eyebrow="SUIVI & MAINTENANCE" title="Inspections terrain"
        description="Une inspection par mission : toutes les sorties d’une même mission sont regroupées." />
      <InspectionExplorer variant="terrain" />
    </div>
  );
}
function ClientInspections() {
  return (
    <div className="hx-page">
      <PageHeader eyebrow="MON LOGEMENT" title="Inspections"
        description="Les inspections publiées concernant vos appartements." />
      <InspectionExplorer variant="client" />
    </div>
  );
}
function RoleGuard({ children }: { children: React.ReactNode }) {
  const { user } = useApp();
  const { kind = "" } = useParams();
  if (user?.role !== "admin" && !CLIENT_KINDS.has(kind)) return <Navigate to="/app" replace />;
  return <>{children}</>;
}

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
    <React.Suspense fallback={<Loading />}>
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
        <Route index element={user?.role === "client" ? <MyProperties /> : user?.role === "technician" ? <TechDashboard /> : <Dashboard />} />
        <Route path="profil" element={<ProfilePage />} />
        <Route path="saada" element={<SaadaPage />} />
        {/* Saada missions for administrators; clients and technicians keep
            their own inspection list (they were shown the empty Saada page). */}
        <Route path="inspections" element={user?.role === "admin" ? <InspectionsPage /> : user?.role === "client" ? <ClientInspections /> : <Navigate to="/app" replace />} />
        <Route path="inspections-terrain" element={user?.role === "admin" ? <InspectionsTerrain /> : <Navigate to="/app/inspections" replace />} />
        <Route path="inspections/:id" element={user?.role === "technician" ? <Navigate to="/app/interventions" replace /> : <InspectionDetail />} />
        <Route path="interventions" element={<InterventionsList />} />
        <Route path="interventions/:id" element={<InterventionDetail />} />
        <Route path="notifications" element={<NotificationsPage />} />
        {/* Former pages: anomalies are validated inside each inspection. */}
        <Route path="anomalies" element={<Navigate to="/app/inspections" replace />} />
        <Route path="anomalies/:id" element={<Navigate to="/app/inspections" replace />} />
        <Route path="analyse-ia" element={<Navigate to="/app/inspections" replace />} />
        <Route path="apartments" element={user?.role === "client" ? <MyProperties /> : user?.role === "admin" ? <RecordsPage kind="apartments" /> : <Navigate to="/app" replace />} />
        <Route path="reports" element={user?.role === "admin" ? <ReportsPage /> : <Navigate to="/app" replace />} />
        <Route path=":kind" element={<RoleGuard><RecordsPage /></RoleGuard>} />
        <Route path=":kind/:id" element={<RoleGuard><DetailPage /></RoleGuard>} />
      </Route>
      <Route
        path="*"
        element={<Navigate to={user ? "/app" : "/connexion"} replace />}
      />
    </Routes>
    </React.Suspense>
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
