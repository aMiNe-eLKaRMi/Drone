import { useEffect, useState } from "react";
import {
  Link,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  Activity,
  ArrowDownLeft,
  ArrowUpRight,
  Bell,
  Building2,
  CalendarCheck2,
  ChevronDown,
  CircleHelp,
  ClipboardList,
  FileCheck2,
  Home,
  LayoutDashboard,
  Leaf,
  LogOut,
  Menu,
  Mail,
  Plus,
  Search,
  Settings2,
  ShieldCheck,
  Users,
  UserRound,
  Wrench,
  X,
  TriangleAlert,
} from "lucide-react";
import { api } from "../api";
import { Brand } from "../components";
import { useApp } from "../context";
import { initials, label } from "../labels";
import type { Page } from "../types";
import { EntityForm } from "./EntityForm";

export const pageTitles: Record<string, string> = {
  clients: "Clients",
  technicians: "Techniciens",
  residences: "Résidences",
  buildings: "Bâtiments",
  zones: "Zones communes",
  reopens: "Demandes de reprise",
  "email-deliveries": "Envois email",
  apartments: "Appartements",
  purchases: "Achats & propriétaires",
  inspections: "Inspections",
  anomalies: "Anomalies",
  tickets: "Signalements",
  interventions: "Interventions",
  reports: "Rapports",
  notifications: "Notifications",
  audit: "Journal d’activité",
  profil: "Mon profil",
};
const iconMap: Record<string, typeof Home> = {
  clients: Users,
  technicians: Wrench,
  residences: Building2,
  buildings: Building2,
  zones: Building2,
  reopens: Wrench,
  "email-deliveries": Mail,
  apartments: Home,
  purchases: ArrowDownLeft,
  inspections: CalendarCheck2,
  anomalies: TriangleAlert,
  tickets: ClipboardList,
  interventions: Wrench,
  reports: FileCheck2,
  notifications: Bell,
  audit: Activity,
};

export function Layout() {
  const { user, logout, toast, version } = useApp();
  const [mobile, setMobile] = useState(false);
  const [unread, setUnread] = useState(0);
  const [search, setSearch] = useState("");
  const [create, setCreate] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const admin = user!.role === "admin";
  const tech = user!.role === "technician";
  const current = location.pathname.split("/")[2] || "";
  useEffect(() => {
    setMobile(false);
  }, [location.pathname]);
  useEffect(() => {
    const load = () =>
      api<{ count: number }>("/notifications/unread-count")
        .then((data) => setUnread(data.count))
        .catch(() => {});
    load();
    const timer = setInterval(load, 30000);
    return () => clearInterval(timer);
  }, [version]);
  const groups = admin
    ? [
        {
          title: "PATRIMOINE",
          items: [
            "residences",
            "buildings",
            "zones",
            "apartments",
            "purchases",
          ],
        },
        {
          title: "SUIVI & MAINTENANCE",
          items: [
            "inspections",
            "anomalies",
            "tickets",
            "interventions",
            "reports",
            "reopens",
          ],
        },
        {
          title: "ÉQUIPE & RELATIONS",
          items: ["clients", "technicians", "email-deliveries"],
        },
      ]
    : tech
      ? [{ title: "MON ACTIVITÉ", items: ["interventions", "inspections"] }]
      : [
          {
            title: "MON PATRIMOINE",
            items: ["apartments", "inspections", "reports"],
          },
          {
            title: "MES DEMANDES",
            items: ["tickets", "interventions", "reopens"],
          },
        ];
  function navTitle(kind: string) {
    if (!admin && kind === "apartments") return "Mes biens";
    if (!admin && kind === "tickets") return "Mes signalements";
    if (tech && kind === "interventions") return "Mes interventions";
    return pageTitles[kind];
  }
  return (
    <div className="app-shell">
      {mobile && (
        <button
          className="sidebar-scrim"
          aria-label="Fermer le menu"
          onClick={() => setMobile(false)}
        />
      )}
      <aside className={`sidebar ${mobile ? "sidebar-open" : ""}`}>
        <Link to="/app" className="brand-link">
          <Brand light />
        </Link>
        <button
          className="mobile-close icon-btn"
          aria-label="Fermer le menu"
          onClick={() => setMobile(false)}
        >
          <X size={20} />
        </button>
        <div className="workspace-label">
          <span className="workspace-icon">
            <Building2 size={16} />
          </span>
          <div>
            Résidia Immobilier<small>{label(user!.role)}</small>
          </div>
          <ChevronDown size={13} />
        </div>
        <nav>
          <NavLink
            end
            to="/app"
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
          >
            <LayoutDashboard size={18} />
            <span>Tableau de bord</span>
          </NavLink>
          {groups.map((group) => (
            <div className="nav-group" key={group.title}>
              <div className="nav-group-title">{group.title}</div>
              {group.items.map((kind) => {
                const Icon = iconMap[kind];
                return (
                  <NavLink
                    to={`/app/${kind}`}
                    key={kind}
                    className={({ isActive }) =>
                      `nav-item ${isActive ? "active" : ""}`
                    }
                  >
                    <Icon size={18} />
                    <span>{navTitle(kind)}</span>
                  </NavLink>
                );
              })}
            </div>
          ))}
          <div className="nav-group">
            <div className="nav-group-title">MON ESPACE</div>
            <NavLink
              to="/app/notifications"
              className={({ isActive }) =>
                `nav-item ${isActive ? "active" : ""}`
              }
            >
              <Bell size={18} />
              <span>Notifications</span>
              {unread > 0 && <b className="nav-count">{unread}</b>}
            </NavLink>
            {admin && (
              <NavLink
                to="/app/audit"
                className={({ isActive }) =>
                  `nav-item ${isActive ? "active" : ""}`
                }
              >
                <Activity size={18} />
                <span>Journal d’activité</span>
              </NavLink>
            )}
            <NavLink
              to="/app/profil"
              className={({ isActive }) =>
                `nav-item ${isActive ? "active" : ""}`
              }
            >
              <UserRound size={18} />
              <span>Mon profil</span>
            </NavLink>
          </div>
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-note">
            <Leaf size={20} />
            <p>
              Un patrimoine suivi.
              <br />
              <strong>Une confiance durable.</strong>
            </p>
            <span>À vos côtés, chaque jour.</span>
          </div>
          <button
            className="sidebar-user"
            onClick={() => navigate("/app/profil")}
          >
            <span className="avatar">{initials(user!.name)}</span>
            <span>
              <strong>{user!.name}</strong>
              <small>{label(user!.role)}</small>
            </span>
            <Settings2 size={16} />
          </button>
          <button
            className="logout"
            onClick={() => logout().catch((e) => toast(e.message, true))}
          >
            <LogOut size={15} />
            Se déconnecter
          </button>
        </div>
      </aside>
      <div className="app-main">
        <header className="topbar">
          <div className="breadcrumb">
            <button
              className="mobile-menu icon-btn"
              aria-label="Ouvrir le menu"
              onClick={() => setMobile(true)}
            >
              <Menu size={22} />
            </button>
            <span>
              {admin
                ? "Espace administrateur"
                : tech
                  ? "Espace technicien"
                  : "Espace client"}
            </span>
            <span className="breadcrumb-separator">/</span>
            <strong>{pageTitles[current] || "Tableau de bord"}</strong>
          </div>
          <div className="topbar-actions">
            <form
              className="global-search"
              onSubmit={(e) => {
                e.preventDefault();
                if (search.trim()) {
                  navigate(
                    `/app/${tech ? "interventions" : "apartments"}?q=${encodeURIComponent(search.trim())}`,
                  );
                  setSearch("");
                }
              }}
            >
              <Search size={16} />
              <input
                aria-label="Rechercher un bien ou une intervention"
                placeholder={
                  tech ? "Rechercher une intervention…" : "Rechercher un bien…"
                }
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <kbd>↵</kbd>
            </form>
            <Link
              className="notification-button icon-btn"
              to="/app/notifications"
              aria-label={`${unread} notifications non lues`}
            >
              <Bell size={20} />
              {unread > 0 && <span />}
            </Link>
            <span className="topbar-divider" />
            <Link to="/app/profil" className="avatar topbar-avatar">
              {initials(user!.name)}
            </Link>
          </div>
        </header>
        <main className="page-content">
          <Outlet />
        </main>
        <footer className="app-footer">
          <span>© {new Date().getFullYear()} Résidia</span>
          <span>
            <span className="connection-dot" /> Votre patrimoine, en confiance.
          </span>
        </footer>
      </div>
      {create && (
        <EntityForm
          kind={admin ? "interventions" : "tickets"}
          onClose={() => setCreate(false)}
        />
      )}
    </div>
  );
}
