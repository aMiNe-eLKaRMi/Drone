import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  ArrowUpRight,
  Building2,
  CalendarDays,
  CalendarPlus,
  Check,
  CheckCircle2,
  ChevronRight,
  Circle,
  ClipboardCheck,
  Clock3,
  Home,
  Plus,
  TriangleAlert,
  Users,
  Wrench,
} from "lucide-react";
import { api } from "../api";
import {
  Badge,
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  Panel,
} from "../components";
import { useApp } from "../context";
import { dateFr, label, numberFr } from "../labels";
import type { DashboardData } from "../types";
import { ActionCenter } from "./ActionCenter";
import { EntityForm } from "./EntityForm";

const severityColors: Record<string, string> = {
  critical: "#a74d42",
  high: "#d78d52",
  medium: "#dbb65c",
  low: "#8aaf92",
};
const statusColors: Record<string, string> = {
  to_schedule: "#dce4df",
  planned: "#96b7a2",
  in_progress: "#285d4c",
  on_hold: "#dabb75",
  completed: "#a2c974",
  closed: "#c3dcad",
};

export function Dashboard() {
  const { user, version } = useApp();
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [form, setForm] = useState("");
  const navigate = useNavigate();
  useEffect(() => {
    const abort = new AbortController();
    setError("");
    api<DashboardData>("/dashboard", { signal: abort.signal })
      .then(setData)
      .catch((e) => {
        if (e.name !== "AbortError") setError(e.message);
      });
    return () => abort.abort();
  }, [version, attempt]);
  if (error)
    return (
      <ErrorState message={error} retry={() => setAttempt((a) => a + 1)} />
    );
  if (!data) return <Loading />;
  const admin = user!.role === "admin";
  const tech = user!.role === "technician";
  const m = data.metrics;
  const metrics = admin
    ? [
        
        {
          title: "Clients accompagnés",
          value: m.clients,
          icon: Users,
          caption: "Une relation de proximité",
          link: "clients",
          tone: "blue",
        },
        {
          title: "Anomalies ouvertes",
          value: m.anomalies,
          icon: TriangleAlert,
          caption: "À examiner ou en traitement",
          link: "anomalies",
          tone: "orange",
        },
        {
          title: "Interventions actives",
          value: m.interventions,
          icon: Wrench,
          caption: `${m.overdue} en retard · ${m.awaiting_validation} à valider`,
          link: "interventions",
          tone: "purple",
        },
      ]
    : tech
      ? [
          {
            title: "Interventions actives",
            value: m.interventions,
            icon: Wrench,
            caption: "Vos missions en cours",
            link: "interventions",
            tone: "green",
          },
          {
            title: "Interventions en retard",
            value: m.overdue,
            icon: Clock3,
            caption: "À traiter en priorité",
            link: "interventions",
            tone: "orange",
          },
          {
            title: "Missions terminées",
            value: m.completed,
            icon: CheckCircle2,
            caption: "Terminées ou clôturées",
            link: "interventions",
            tone: "blue",
          },
          {
            title: "Biens concernés",
            value: m.apartments,
            icon: Home,
            caption: "Vos zones d’intervention",
            link: "interventions",
            tone: "purple",
          },
        ]
      : [
          
          {
            title: "Mes signalements ouverts",
            value: m.tickets,
            icon: ClipboardCheck,
            caption: "Des demandes prises en charge",
            link: "tickets",
            tone: "blue",
          },
          {
            title: "Anomalies à suivre",
            value: m.anomalies,
            icon: TriangleAlert,
            caption: "Observations publiées",
            link: "inspections",
            tone: "orange",
          },
          {
            title: "Interventions actives",
            value: m.interventions,
            icon: Wrench,
            caption: "Pour vos appartements",
            link: "interventions",
            tone: "purple",
          },
        ];
  const totalInterventions = data.breakdown.reduce(
    (sum, b) => sum + b.count,
    0,
  );
  let angle = 0;
  const gradient = data.breakdown
    .map((b) => {
      const start = angle;
      angle += (b.count / (totalInterventions || 1)) * 100;
      return `${statusColors[b.status] || "#ddd"} ${start}% ${angle}%`;
    })
    .join(",");
  const anomalyTotal = data.severity.reduce((sum, s) => sum + s.count, 0);
  const p = data.portfolio || {};
  return (
    <>
      <PageHeader
        eyebrow="VOTRE PATRIMOINE, EN UN REGARD"
        title={`Bonjour, ${user!.name.split(" ")[0]} ${tech ? "👋" : ""}`}
        description={
          admin
            ? "Gardez une longueur d’avance sur l’entretien de vos résidences."
            : tech
              ? "Vos interventions, vos priorités. Tout est ici."
              : "Retrouvez vos biens et suivez leur entretien en toute sérénité."
        }
      >
        <span className="today-chip">
          <CalendarDays size={16} />
          {dateFr(data.today, {
            day: "numeric",
            month: "long",
            year: "numeric",
          })}
        </span>
        {!tech && (
          <button
            className="btn btn-primary"
            onClick={() => setForm(admin ? "interventions" : "tickets")}
          >
            <Plus size={17} />
            {admin ? "Nouvelle intervention" : "Signaler un problème"}
          </button>
        )}
      </PageHeader>
      <section className="overview-strip" aria-label="Vue d’ensemble">
        {[
          ["Résidences", p.residences, "residences"],
          ["Bâtiments", p.buildings, "buildings"],
          ["Appartements", p.apartments, "apartments"],
          ["Inspections en cours", p.inspections_active, "inspections"],
          ["Inspections terminées", p.inspections_completed, "inspections"],
          ["Inspections interrompues", p.inspections_failed, "inspections"],
          ["Anomalies détectées", p.anomalies, "anomalies"],
        ].map(([name, value, link]) => (
          <Link key={String(name)} to={`/app/${link}`} className="overview-item">
            <strong>{numberFr(Number(value ?? 0))}</strong>
            <span>{name}</span>
          </Link>
        ))}
      </section>
      <ActionCenter />
      <div className="stats-grid">
        {metrics.map(({ title, value, icon: Icon, caption, link, tone }) => (
          <Link to={`/app/${link}`} className="stat-card" key={title}>
            <div className="stat-top">
              <span>{title}</span>
              <span className={`stat-icon ${tone}`}>
                <Icon size={19} strokeWidth={1.7} />
              </span>
            </div>
            <div className="stat-number">
              {numberFr(value)}
              <ArrowUpRight size={17} />
            </div>
            <div className="stat-caption">
              <span className={`mini-dot ${tone}`} />
              {caption}
            </div>
          </Link>
        ))}
      </div>
      {!tech && (
        <div className="dashboard-middle">
          <section className="panel inspection-status-panel" aria-labelledby="inspection-status-title">
            <div className="panel-head-inline">
              <div>
                <h2 id="inspection-status-title">{admin ? "Inspections par drone" : "Mes inspections"}</h2>
                <p>{admin ? "État des missions lancées depuis l’application." : "Les visites qui concernent vos logements."}</p>
              </div>
              <Link to={`/app/${admin ? "inspections" : "inspections"}`} className="text-link">
                {admin ? "Préparer une inspection" : "Tout voir"} <ArrowRight size={16} />
              </Link>
            </div>
            <dl className="inspection-status-list">
              {(admin
                ? [
                    ["En cours", p.missions_active, "running"],
                    ["Prêtes à lancer", p.missions_ready, "ready"],
                    ["Terminées", p.missions_finished, "done"],
                    ["En échec ou à reprendre", p.missions_failed, "failed"],
                  ]
                : [
                    ["Prévues ou en cours", p.inspections_active, "running"],
                    ["Terminées", p.inspections_completed, "done"],
                    ["Interrompues", p.inspections_failed, "failed"],
                  ]
              ).map(([name, value, tone]) => (
                <div key={String(name)} className={`inspection-status ${tone}`}>
                  <dt>{name}</dt>
                  <dd>{numberFr(Number(value ?? 0))}</dd>
                </div>
              ))}
            </dl>
          </section>
          <Panel
            title="Anomalies à suivre"
            subtitle="Répartition par niveau de gravité"
            action={
              <Link
                className="panel-icon-link"
                to={`/app/${admin ? "anomalies" : "inspections"}`}
                aria-label="Voir les anomalies"
              >
                <ArrowUpRight size={18} />
              </Link>
            }
            className="severity-panel"
          >
            <div className="severity-total">
              <strong>{anomalyTotal}</strong>
              <span>
                anomalie{anomalyTotal > 1 ? "s" : ""} ouverte
                {anomalyTotal > 1 ? "s" : ""}
              </span>
            </div>
            <div className="severity-bar">
              {["critical", "high", "medium", "low"].map((s) => {
                const c =
                  data.severity.find((x) => x.severity === s)?.count || 0;
                return (
                  <div
                    key={s}
                    title={`${label(s)} : ${c}`}
                    style={{
                      width: `${(c / (anomalyTotal || 1)) * 100}%`,
                      background: severityColors[s],
                    }}
                  />
                );
              })}
            </div>
            <div className="severity-legend">
              {["critical", "high", "medium", "low"].map((s) => (
                <div key={s}>
                  <span>
                    <i style={{ background: severityColors[s] }} />
                    {label(s)}
                  </span>
                  <strong>
                    {data.severity.find((x) => x.severity === s)?.count || 0}
                  </strong>
                </div>
              ))}
            </div>
          </Panel>
        </div>
      )}
      <div className="dashboard-main-grid">
        <Panel
          title={
            tech ? "Mes prochaines interventions" : "Les interventions à suivre"
          }
          subtitle="Le point sur les missions en cours"
          action={
            <Link className="text-link" to="/app/interventions">
              Tout voir <ArrowUpRight size={15} />
            </Link>
          }
          className="interventions-panel"
        >
          {data.interventions.length ? (
            <div className="table-scroll">
              <table className="dashboard-table">
                <thead>
                  <tr>
                    <th>INTERVENTION</th>
                    <th>PRIORITÉ</th>
                    <th>ÉCHÉANCE</th>
                    <th>STATUT</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {data.interventions.map((row) => (
                    <tr
                      key={row.id}
                      onClick={() => navigate(`/app/interventions/${row.id}`)}
                    >
                      <td>
                        <Link
                          to={`/app/interventions/${row.id}`}
                          className="table-main"
                        >
                          {row.title}
                        </Link>
                        <span className="table-sub">
                          {row.residence_name} · {row.apartment_code || row.apartment_reference}
                        </span>
                      </td>
                      <td>
                        <span className={`priority priority-${row.priority}`}>
                          <i />
                          {label(row.priority)}
                        </span>
                      </td>
                      <td
                        className={
                          row.due_at &&
                          new Date(row.due_at + "Z").getTime() < Date.now() &&
                          !["completed", "closed"].includes(row.status)
                            ? "overdue"
                            : ""
                        }
                      >
                        {row.due_at
                          ? dateFr(row.due_at, {
                              day: "numeric",
                              month: "short",
                            })
                          : "À définir"}
                      </td>
                      <td>
                        <Badge value={row.status} />
                      </td>
                      <td>
                        <ChevronRight size={15} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty
              title="Tout est à jour"
              description="Vos prochaines interventions apparaîtront ici."
            />
          )}
        </Panel>
        <Panel
          title="Suivi des interventions"
          subtitle="Une vue sur leur avancement"
          className="progress-panel"
        >
          <div
            className="donut-chart"
            style={{
              background: totalInterventions
                ? `conic-gradient(${gradient})`
                : "#edf0eb",
            }}
          >
            <div>
              <strong>{totalInterventions}</strong>
              <span>au total</span>
            </div>
          </div>
          <div className="donut-legend">
            {data.breakdown.map((b) => (
              <div key={b.status}>
                <span>
                  <i style={{ background: statusColors[b.status] }} />
                  {label(b.status)}
                </span>
                <strong>{b.count}</strong>
              </div>
            ))}
          </div>
        </Panel>
      </div>
      <div className="dashboard-bottom-grid">
        {!tech && (
          <Panel
            title={
              admin ? "Prochaines inspections" : "Inspections publiées à suivre"
            }
            subtitle={
              admin
                ? "Les visites à votre agenda"
                : "Les informations partagées avec vous"
            }
            action={
              admin ? (
                <button
                  className="text-link"
                  onClick={() => setForm("inspections")}
                >
                  <Plus size={15} /> Planifier
                </button>
              ) : (
                <Link className="text-link" to="/app/inspections">
                  Tout voir <ArrowUpRight size={15} />
                </Link>
              )
            }
          >
            {data.inspections.length ? (
              <div className="inspection-list">
                {data.inspections.slice(0, 3).map((i) => (
                  <Link
                    to={`/app/inspections/${i.id}`}
                    className="inspection-row"
                    key={i.id}
                  >
                    <div className="date-tile">
                      <span>
                        {dateFr(i.scheduled_date, { month: "short" }).replace(
                          ".",
                          "",
                        )}
                      </span>
                      <strong>
                        {new Date(`${i.scheduled_date}T12:00:00`).getDate()}
                      </strong>
                    </div>
                    <div>
                      <strong>{i.title}</strong>
                      <span>
                        {i.residence_name} · {i.building_name}
                      </span>
                      <small>
                        <span className="mini-dot green" />
                        {i.responsible_name}
                      </small>
                    </div>
                    <ChevronRight size={17} />
                  </Link>
                ))}
              </div>
            ) : (
              <Empty
                title="Agenda à jour"
                description={
                  admin
                    ? "Planifiez votre prochaine inspection pour anticiper l’entretien."
                    : "Vos prochains rapports apparaîtront dès leur publication."
                }
              />
            )}
          </Panel>
        )}
        <Panel
          title="Dernière activité"
          subtitle="Ce qui bouge dans votre espace"
          action={
            <Link
              className="text-link"
              to={`/app/${admin ? "audit" : "notifications"}`}
            >
              Tout voir <ArrowUpRight size={15} />
            </Link>
          }
        >
          <div className="activity-list">
            {data.activity.length ? (
              data.activity.slice(0, 4).map((a, index) => (
                <div className="activity-item" key={a.id}>
                  <span className={`activity-icon activity-${index % 3}`}>
                    {index % 3 === 0 ? (
                      <Wrench size={15} />
                    ) : index % 3 === 1 ? (
                      <ClipboardCheck size={15} />
                    ) : (
                      <CheckCircle2 size={15} />
                    )}
                  </span>
                  <div>
                    <strong>{a.action || a.title}</strong>
                    <p>{a.detail || a.body || a.actor_name}</p>
                    <small>
                      {dateFr(a.created_at, {
                        day: "numeric",
                        month: "short",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                      {a.actor_name ? ` · ${a.actor_name}` : ""}
                    </small>
                  </div>
                </div>
              ))
            ) : (
              <Empty title="Aucune activité pour le moment" />
            )}
          </div>
        </Panel>
      </div>
      {form && <EntityForm kind={form} onClose={() => setForm("")} />}
    </>
  );
}
