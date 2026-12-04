import { useEffect, useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  ArrowDownToLine,
  ArrowRight,
  ArrowUpRight,
  Bell,
  Building2,
  Check,
  CheckCheck,
  ChevronRight,
  Download,
  Grid2X2,
  Home,
  List,
  MapPin,
  Plus,
  Search,
  SlidersHorizontal,
  UserRound,
  Wrench,
} from "lucide-react";
import { api, download, post } from "../api";
import {
  Badge,
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  Pagination,
} from "../components";
import { useApp } from "../context";
import { dateFr, initials, label, numberFr, statusOptions } from "../labels";
import type { Entity, Page } from "../types";
import { EntityForm } from "./EntityForm";
import { pageTitles } from "./Layout";

const descriptions: Record<string, string> = {
  clients: "Des relations suivies, du premier achat à chaque intervention.",
  technicians: "Les savoir-faire qui prennent soin de vos résidences.",
  residences: "Vos lieux de vie et les bâtiments qui les composent.",
  buildings: "Retrouvez les bâtiments de chaque résidence.",
  apartments: "Tous les détails de vos biens, au même endroit.",
  purchases:
    "Enregistrez les achats et conservez l’historique des propriétaires.",
  inspections: "Planifiez vos visites et documentez chaque observation.",
  anomalies: "Des observations précises pour des actions adaptées.",
  tickets: "Chaque demande mérite une réponse et un suivi.",
  interventions: "Organisez les travaux et suivez leur réalisation.",
  reports: "Les conclusions de vos inspections, prêtes à être partagées.",
  notifications: "Les nouvelles de votre patrimoine et de vos demandes.",
  audit: "La trace des actions importantes de votre organisation.",
};
const createLabels: Record<string, string> = {
  clients: "Nouveau client",
  technicians: "Nouveau technicien",
  residences: "Nouvelle résidence",
  buildings: "Nouveau bâtiment",
  zones: "Nouvelle zone",
  apartments: "Nouvel appartement",
  purchases: "Enregistrer un achat",
  inspections: "Planifier une inspection",
  anomalies: "Ajouter une anomalie",
  tickets: "Signaler un problème",
  interventions: "Nouvelle intervention",
};

function primary(row: Entity, kind: string) {
  return kind === "apartments"
    ? row.code || row.reference
    : kind === "buildings"
      ? row.label || row.name
    : kind === "purchases"
      ? row.reference
      : kind === "audit"
        ? row.action
        : row.title || row.name || row.reference;
}
function secondary(row: Entity, kind: string) {
  return ["clients", "technicians"].includes(kind)
    ? row.email
    : kind === "apartments"
      ? `${row.residence_name} · ${row.building_name}`
      : kind === "purchases"
        ? `${row.client_name} · ${row.apartment_code || row.apartment_reference}`
        : kind === "audit"
          ? row.detail
          : kind === "buildings"
            ? row.residence_name
            : row.residence_name || row.address || row.description;
}

export function RecordsPage({ kind: fixedKind }: { kind?: string } = {}) {
  const { kind: routeKind = "" } = useParams();
  // `/app/inspections` is the Saada page for administrators; their manual
  // inspections live under `/app/inspections-terrain` with this same list.
  const kind = fixedKind || routeKind;
  const { user, version, refresh, toast } = useApp();
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState<Page | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [search, setSearch] = useState(params.get("q") || "");
  const [form, setForm] = useState(false);
  const [grid, setGrid] = useState(
    ["residences", "apartments", "technicians"].includes(kind),
  );
  const navigate = useNavigate();
  const endpoint =
    kind === "clients" || kind === "technicians" ? "users" : kind;
  const page = Math.max(1, Number(params.get("page")) || 1);
  const status = params.get("status") || "";
  const query = params.get("q") || "";
  const admin = user!.role === "admin";
  const tech = user!.role === "technician";
  const canCreate =
    !!createLabels[kind] &&
    (admin ? kind !== "tickets" : kind === "tickets" && !tech);
  useEffect(() => {
    setForm(false);
    setSearch(params.get("q") || "");
    setGrid(["residences", "apartments", "technicians"].includes(kind));
  }, [kind]);
  useEffect(() => {
    setSearch(query);
  }, [query]);
  useEffect(() => {
    const timer = setTimeout(() => {
      if (search !== query) {
        const next = new URLSearchParams(params);
        search ? next.set("q", search) : next.delete("q");
        next.delete("page");
        setParams(next, { replace: true });
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [search, query, params, setParams]);
  useEffect(() => {
    if (!pageTitles[kind]) {
      setError("Cette page n’existe pas.");
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    const abort = new AbortController();
    const qs = new URLSearchParams({
      q: query,
      status,
      page: String(page),
      page_size: "12",
    });
    if (params.get("action")) qs.set("action", params.get("action")!);
    if (endpoint === "users")
      qs.set("role", kind === "clients" ? "client" : "technician");
    api<Page>(`/${endpoint}?${qs}`, { signal: abort.signal })
      .then(setData)
      .catch((e) => {
        if (e.name !== "AbortError") setError(e.message);
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [
    kind,
    endpoint,
    query,
    status,
    page,
    version,
    attempt,
    params.get("action"),
  ]);
  function updateParam(key: string, value: string) {
    const next = new URLSearchParams(params);
    value ? next.set(key, value) : next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next);
  }
  async function markAll() {
    try {
      await post("/notifications/read-all");
      refresh();
      toast("Toutes vos notifications sont lues.");
    } catch (e) {
      toast((e as Error).message, true);
    }
  }
  const personalTitle =
    !admin && kind === "apartments"
      ? "Mes biens"
      : !admin && kind === "tickets"
        ? "Mes signalements"
        : tech && kind === "interventions"
          ? "Mes interventions"
          : admin && kind === "inspections"
            ? // Admins reach this list at /app/inspections-terrain; /app/inspections is « Inspections Saada ».
              "Inspections terrain"
            : pageTitles[kind] || "Page introuvable";
  function card(row: Entity, index: number) {
    return (
      <Link
        className={`entity-card entity-card-${kind}`}
        to={`/app/${kind}/${row.id}`}
        key={row.id}
      >
        {kind === "residences" ? (
          <div className={`residence-art residence-art-${index % 3}`}>
            <div className="residence-sketch">
              <Building2 size={95} strokeWidth={0.8} />
              <Building2 size={65} strokeWidth={0.8} />
            </div>
            <span className="art-label">RÉSIDIA IMMOBILIER</span>
            <span className="card-arrow">
              <ArrowUpRight size={19} />
            </span>
          </div>
        ) : kind === "apartments" ? (
          <div className="apartment-card-top">
            <span className="apartment-icon">
              <Home size={27} strokeWidth={1.4} />
            </span>
            <span className={`ownership-tag ${row.owner_name ? "owned" : ""}`}>
              {row.owner_name ? "Propriétaire associé" : "Disponible"}
            </span>
          </div>
        ) : (
          <div className="person-card-top">
            <span className="avatar person-avatar">{initials(row.name)}</span>
            <Badge value={row.active ? "resolved" : "cancelled"}>
              {row.active ? "Actif" : "Désactivé"}
            </Badge>
          </div>
        )}
        <div className="entity-card-body">
          <span className="card-eyebrow">
            {kind === "residences"
              ? "RÉSIDENCE"
              : kind === "apartments"
                ? "APPARTEMENT"
                : row.specialty || "TECHNICIEN"}
          </span>
          <h3>{primary(row, kind)}</h3>
          <p>
            {kind === "residences" ? (
              <>
                <MapPin size={13} />
                {row.address}
              </>
            ) : (
              secondary(row, kind)
            )}
          </p>
          <div className="card-meta">
            {kind === "residences" ? (
              <>
                <span>
                  <Building2 size={15} />
                  {row.building_count} bâtiments
                </span>
                <span>
                  <Home size={15} />
                  {row.apartment_count} appartements
                </span>
              </>
            ) : kind === "apartments" ? (
              <>
                <span>{row.surface} m²</span>
                <span>{row.rooms} pièces</span>
                <span>Étage {row.floor}</span>
              </>
            ) : (
              <>
                <span>{row.phone || "Téléphone non renseigné"}</span>
              </>
            )}
          </div>
          {kind === "apartments" && (
            <div className="card-owner">
              <UserRound size={14} />
              {row.owner_name || "Aucun propriétaire associé"}
            </div>
          )}
          {kind === "technicians" && (
            <div className="card-owner">
              <Wrench size={14} />
              {row.activated ? "Compte activé" : "Activation en attente"}
            </div>
          )}
        </div>
      </Link>
    );
  }
  return (
    <>
      <PageHeader
        eyebrow={
          ["residences", "buildings", "apartments", "purchases"].includes(kind)
            ? "PATRIMOINE"
            : kind === "clients" || kind === "technicians"
              ? "ÉQUIPE & RELATIONS"
              : "SUIVI & MAINTENANCE"
        }
        title={personalTitle}
        description={
          !admin && kind === "inspections"
            ? "Les inspections publiées concernant vos appartements."
            : descriptions[kind] ||
              "Retrouvez les informations de votre espace."
        }
      >
        {kind === "notifications" && (
          <button className="btn btn-secondary" onClick={markAll}>
            <CheckCheck size={17} />
            Tout marquer comme lu
          </button>
        )}
        {canCreate && (
          <button className="btn btn-primary" onClick={() => setForm(true)}>
            <Plus size={17} />
            {createLabels[kind]}
          </button>
        )}
      </PageHeader>
      <section className="records-section">
        <div className="records-toolbar">
          <div className="records-count">
            <strong>{data?.total ?? "—"}</strong>{" "}
            {kind === "apartments"
              ? "bien(s)"
              : kind === "clients"
                ? "client(s)"
                : kind === "technicians"
                  ? "technicien(s)"
                  : "élément(s)"}
          </div>
          <div className="records-controls">
            <div className="search-field">
              <Search size={17} />
              <input
                aria-label="Rechercher dans cette liste"
                placeholder="Rechercher…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            {statusOptions[kind] && (
              <div className="filter-select">
                <SlidersHorizontal size={15} />
                <select
                  aria-label="Filtrer par état"
                  value={status}
                  onChange={(e) => updateParam("status", e.target.value)}
                >
                  <option value="">Tous les états</option>
                  {statusOptions[kind].map((s) => (
                    <option key={s} value={s}>
                      {label(s)}
                    </option>
                  ))}
                </select>
              </div>
            )}
            {["residences", "apartments", "technicians"].includes(kind) && (
              <div className="view-switch">
                <button
                  aria-label="Vue en cartes"
                  aria-pressed={grid}
                  className={grid ? "selected" : ""}
                  onClick={() => setGrid(true)}
                >
                  <Grid2X2 size={17} />
                </button>
                <button
                  aria-label="Vue en liste"
                  aria-pressed={!grid}
                  className={!grid ? "selected" : ""}
                  onClick={() => setGrid(false)}
                >
                  <List size={18} />
                </button>
              </div>
            )}
          </div>
        </div>
        {error ? (
          <ErrorState message={error} retry={() => setAttempt((a) => a + 1)} />
        ) : loading ? (
          <Loading text="Chargement des informations…" />
        ) : !data?.items.length ? (
          <Empty
            title={
              query || status
                ? "Aucun résultat pour ces critères"
                : "Votre espace est prêt"
            }
            description={
              query || status
                ? "Essayez une autre recherche ou un autre état."
                : "Les informations apparaîtront ici dès leur création."
            }
            action={
              canCreate ? (
                <button
                  className="btn btn-primary"
                  onClick={() => setForm(true)}
                >
                  <Plus size={16} />
                  {createLabels[kind]}
                </button>
              ) : undefined
            }
          />
        ) : kind === "notifications" ? (
          <div className="notification-list">
            {data.items.map((row) => (
              <div
                className={`notification-row ${!row.read_at ? "unread" : ""}`}
                key={row.id}
              >
                <span className="notification-row-icon">
                  <Bell size={20} />
                </span>
                <div>
                  <strong>{row.title}</strong>
                  <p>{row.body}</p>
                  <small>
                    {dateFr(row.created_at, {
                      day: "numeric",
                      month: "long",
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </small>
                </div>
                <div className="notification-row-actions">
                  {!row.read_at && (
                    <button
                      className="icon-btn"
                      aria-label="Marquer comme lue"
                      onClick={() =>
                        post(`/notifications/${row.id}/read`)
                          .then(refresh)
                          .catch((e) => toast(e.message, true))
                      }
                    >
                      <Check size={18} />
                    </button>
                  )}
                  {row.resource_type && (
                    <Link
                      className="btn btn-secondary btn-sm"
                      to={`/app/${row.resource_type === "users" ? "clients" : row.resource_type}/${row.resource_id}`}
                    >
                      Consulter
                      <ArrowUpRight size={14} />
                    </Link>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : grid &&
          ["residences", "apartments", "technicians"].includes(kind) ? (
          <div className="entity-grid">{data.items.map(card)}</div>
        ) : (
          <div className="table-scroll">
            <table className="records-table">
              <thead>
                <tr>
                  <th>
                    {kind === "purchases"
                      ? "RÉFÉRENCE DE L’ACHAT"
                      : kind === "audit"
                        ? "ACTION"
                        : kind === "clients"
                          ? "CLIENT"
                          : kind === "technicians"
                            ? "TECHNICIEN"
                            : kind === "apartments"
                              ? "APPARTEMENT"
                              : kind === "residences"
                                ? "RÉSIDENCE"
                                : "INTITULÉ / RÉFÉRENCE"}
                  </th>
                  <th>
                    {kind === "audit"
                      ? "AUTEUR"
                      : kind === "clients"
                        ? "TÉLÉPHONE"
                        : kind === "apartments"
                          ? "CARACTÉRISTIQUES"
                          : kind === "purchases"
                            ? "DATE D’ACHAT"
                            : kind === "inspections"
                              ? "DATE PRÉVUE"
                              : kind === "anomalies"
                                ? "GRAVITÉ"
                                : kind === "interventions"
                                  ? "TECHNICIEN"
                                  : kind === "reports"
                                    ? "PUBLICATION"
                                    : kind === "technicians"
                                      ? "SPÉCIALITÉ"
                                      : "INFORMATIONS"}
                  </th>
                  <th>{kind === "audit" ? "DATE" : "ÉTAT"}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.items.map((row) => (
                  <tr
                    key={row.id}
                    onClick={() => navigate(`/app/${kind}/${row.id}`)}
                  >
                    <td>
                      <div className="table-identity">
                        {["clients", "technicians"].includes(kind) && (
                          <span className="avatar table-avatar">
                            {initials(row.name)}
                          </span>
                        )}
                        <div>
                          <Link
                            className="table-main"
                            to={`/app/${kind}/${row.id}`}
                          >
                            {primary(row, kind)}
                          </Link>
                          <span className="table-sub">
                            {secondary(row, kind)}
                          </span>
                        </div>
                      </div>
                    </td>
                    <td>
                      {kind === "audit" ? (
                        row.actor_name
                      ) : kind === "clients" ? (
                        row.phone || "Non renseigné"
                      ) : kind === "technicians" ? (
                        row.specialty || "Non renseignée"
                      ) : kind === "apartments" ? (
                        `${row.surface} m² · ${row.rooms} pièces`
                      ) : kind === "purchases" ? (
                        dateFr(row.purchase_date)
                      ) : kind === "inspections" ? (
                        dateFr(row.scheduled_date)
                      ) : kind === "anomalies" ? (
                        <Badge value={row.severity} />
                      ) : kind === "interventions" ? (
                        <span className="technician-cell">
                          {row.technician_name && (
                            <span className="avatar tiny-avatar">
                              {initials(row.technician_name)}
                            </span>
                          )}
                          {row.technician_name || "À affecter"}
                        </span>
                      ) : kind === "reports" ? (
                        dateFr(row.published_at)
                      ) : kind === "buildings" ? (
                        `${row.apartment_count} appartements`
                      ) : kind === "residences" ? (
                        `${row.building_count} bâtiments`
                      ) : kind === "tickets" ? (
                        dateFr(row.created_at)
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>
                      {row.status ? (
                        <Badge value={row.status} />
                      ) : kind === "clients" || kind === "technicians" ? (
                        <Badge
                          value={
                            !row.active
                              ? "cancelled"
                              : row.activated
                                ? "resolved"
                                : "on_hold"
                          }
                        >
                          {!row.active
                            ? "Désactivé"
                            : row.activated
                              ? "Actif"
                              : "À activer"}
                        </Badge>
                      ) : kind === "purchases" ? (
                        <Badge value={row.ended_at ? "neutral" : "resolved"}>
                          {row.ended_at ? "Historique" : "Propriétaire actuel"}
                        </Badge>
                      ) : kind === "apartments" ? (
                        <Badge value={row.owner_name ? "resolved" : "neutral"}>
                          {row.owner_name ? "Associé" : "Disponible"}
                        </Badge>
                      ) : kind === "reports" ? (
                        <Badge value={row.published ? "resolved" : "neutral"}>
                          {row.published ? "Publié" : "Retiré"}
                        </Badge>
                      ) : kind === "audit" ? (
                        dateFr(row.created_at, {
                          day: "numeric",
                          month: "short",
                          hour: "2-digit",
                          minute: "2-digit",
                        })
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                    <td className="table-action-cell">
                      {kind === "email-deliveries" ? (
                        <button
                          className="btn btn-secondary btn-sm"
                          disabled={
                            row.status === "sent" || row.status === "expired"
                          }
                          onClick={(e) => {
                            e.stopPropagation();
                            post(`/email-deliveries/${row.id}/retry`)
                              .then(() => {
                                refresh();
                                toast(
                                  "Tentative enregistrée ; consultez le résultat.",
                                );
                              })
                              .catch((err) => toast(err.message, true));
                          }}
                        >
                          Réessayer l’envoi
                        </button>
                      ) : kind === "reports" ? (
                        <button
                          className="icon-btn"
                          aria-label="Télécharger le rapport PDF"
                          onClick={(e) => {
                            e.stopPropagation();
                            download(
                              `/reports/${row.id}/pdf`,
                              `${row.reference}.pdf`,
                            ).catch((err) => toast(err.message, true));
                          }}
                        >
                          <Download size={18} />
                        </button>
                      ) : (
                        <ChevronRight size={17} />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && !error && !loading && (
          <Pagination
            page={page}
            total={data.total}
            onChange={(p) => updateParam("page", String(p))}
          />
        )}
      </section>
      {form && (
        <EntityForm
          kind={kind}
          onClose={() => setForm(false)}
          onSaved={(row) => {
            if (
              !row.activation_link &&
              ["tickets", "inspections", "anomalies", "interventions"].includes(
                kind,
              )
            )
              navigate(`/app/${kind}/${row.id}`);
          }}
        />
      )}
    </>
  );
}
