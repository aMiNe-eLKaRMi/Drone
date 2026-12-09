import { useEffect, useMemo, useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Bell, BellRing, Building2, CalendarClock, CheckCheck, CheckCircle2, CircleSlash, Clock3, FileText, Home, Hourglass,
  Pencil, Play, Plus, Search, TriangleAlert, Wrench, X,
} from "lucide-react";
import { api, post } from "../../api";
import { useApp } from "../../context";
import type { InterventionSummary } from "../../hub";
import { fmtDate, fmtDateTime, fmtSlot, percent } from "../../hub";
import { EmptyState, Pill, Section, Skeleton, Stat } from "./ui";
import { StatusPill } from "./Interventions";

// ------------------------------------------------------------------ technician dashboard
type Stats = {
  total: number;
  statuses: Record<"completed" | "in_progress" | "planned" | "cancelled", number>;
  late: number;
  chart: Record<"completed" | "in_progress" | "late" | "planned" | "cancelled", number>;
  next: InterventionSummary[];
};
const SLICES = [
  { key: "completed", label: "Terminées", color: "#2f8a5b", icon: CheckCircle2 },
  { key: "in_progress", label: "En cours", color: "#2f6fb3", icon: Play },
  { key: "planned", label: "Planifiées ou en attente", color: "#b8860b", icon: Hourglass },
  { key: "late", label: "En retard", color: "#c2433d", icon: TriangleAlert },
  { key: "cancelled", label: "Annulées", color: "#8c968f", icon: CircleSlash },
] as const;

export function TechDashboard() {
  const { user, version } = useApp();
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Stats>("/hub/technician/stats").then(setStats).catch((e: Error) => setError(e.message));
  }, [version]);
  return (
    <div className="hx-page">
      <header className="hx-page-head">
        <div>
          <span className="hx-kicker">Tableau de bord</span>
          <h1>Bonjour, {user?.name.split(" ")[0]}</h1>
          <p>Vos interventions, calculées à partir de vos affectations réelles.</p>
        </div>
        <Link to="/app/interventions" className="btn btn-primary"><Wrench size={16} /> Mes interventions</Link>
      </header>
      {error && <div className="hx-alert hx-alert-error" role="alert">{error}</div>}
      {!stats ? <Skeleton rows={2} height={140} /> : (
        <>
          <div className="hx-stats hx-stats-6">
            <Stat label="Interventions au total" value={stats.total} />
            <Stat label="Terminées" value={stats.statuses.completed} tone="green" />
            <Stat label="En cours" value={stats.statuses.in_progress} tone="blue" />
            <Stat label="En retard" value={stats.late} tone="red" hint="Indicateur transversal" />
            <Stat label="Annulées" value={stats.statuses.cancelled} tone="neutral" />
            <Stat label="Planifiées ou en attente" value={stats.statuses.planned} tone="amber" />
          </div>
          <div className="hx-two-col">
            <Section title="Répartition par statut" subtitle="Catégories exclusives : une intervention en retard n’est comptée qu’en « En retard ».">
              {stats.total ? <Donut data={stats.chart} total={stats.total} /> : (
                <EmptyState icon={<Wrench size={24} />} title="Aucune intervention" text="Le diagramme apparaîtra dès votre première affectation." />
              )}
            </Section>
            <Section title="Prochaines interventions">
              {!stats.next.length ? <p className="hx-muted-line">Aucune intervention à venir.</p> : (
                <ul className="hx-row-list">
                  {stats.next.map((iv) => (
                    <li key={iv.id}>
                      <Link to={`/app/interventions/${iv.id}`}>
                        <span><strong>{iv.title}</strong><small>{fmtSlot(iv.start, iv.end, iv.date)} · Bâtiment {iv.building.code}</small></span>
                        <StatusPill iv={iv} />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Section>
          </div>
        </>
      )}
    </div>
  );
}

function Donut({ data, total }: { data: Stats["chart"]; total: number }) {
  const [hover, setHover] = useState<string | null>(null);
  const r = 70;
  const c = 2 * Math.PI * r;
  const gap = 2;
  const parts = SLICES.map((s) => ({ ...s, value: data[s.key] })).filter((s) => s.value > 0);
  let offset = 0;
  const arcs = parts.map((s) => {
    const len = (s.value / total) * c;
    const arc = { ...s, dash: Math.max(0, len - (parts.length > 1 ? gap : 0)), offset };
    offset += len;
    return arc;
  });
  const focus = parts.find((p) => p.key === hover);
  return (
    <div className="hx-donut">
      <svg viewBox="0 0 200 200" role="img" aria-label={`Répartition de ${total} interventions par statut`}>
        <circle cx="100" cy="100" r={r} fill="none" stroke="#eef1ec" strokeWidth="26" />
        {arcs.map((a) => (
          <circle key={a.key} cx="100" cy="100" r={r} fill="none" stroke={a.color} strokeWidth={hover === a.key ? 30 : 26}
            strokeDasharray={`${a.dash} ${c - a.dash}`} strokeDashoffset={-a.offset} transform="rotate(-90 100 100)"
            onMouseEnter={() => setHover(a.key)} onMouseLeave={() => setHover(null)} className="hx-donut-arc">
            <title>{`${a.label} : ${a.value} (${percent(a.value, total)} %)`}</title>
          </circle>
        ))}
        <text x="100" y="96" textAnchor="middle" className="hx-donut-value">{focus ? focus.value : total}</text>
        <text x="100" y="118" textAnchor="middle" className="hx-donut-label">{focus ? `${focus.label.split(" ")[0]} · ${percent(focus.value, total)} %` : "interventions"}</text>
      </svg>
      <table className="hx-legend">
        <caption className="sr-only">Interventions par statut</caption>
        <tbody>
          {SLICES.map((s) => {
            const Icon = s.icon;
            return (
              <tr key={s.key} onMouseEnter={() => setHover(s.key)} onMouseLeave={() => setHover(null)} className={hover === s.key ? "is-hover" : ""}>
                <th scope="row"><i style={{ background: s.color }} aria-hidden /> <Icon size={14} aria-hidden /> {s.label}</th>
                <td>{data[s.key]}</td>
                <td>{percent(data[s.key], total)} %</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// ------------------------------------------------------------------ client properties
type Property = {
  id: number; code: string; display_code: string; reference: string; floor: number; floor_label: string;
  surface: number | null; rooms: number | null;
  building: { id: number; code: string | null; name: string; residence: string };
  owner?: { id: number; name: string } | null;
  last_inspection: { id: number; title: string; date: string } | null;
  next_intervention: { id: number; title: string; start: string | null; status: string } | null;
  link?: "owner" | "associated";
  removable?: boolean;
};

function PropertyCard({ p, action }: { p: Property; action?: ReactNode }) {
  return (
    <article className="hx-card hx-property">
      <div className="hx-property-head">
        <span className="hx-property-icon"><Home size={20} /></span>
        <div>
          <h3>Bâtiment {p.building.code} · Appartement {p.code}</h3>
          <small>{p.building.residence} · {p.floor_label}</small>
        </div>
        {action}
      </div>
      <dl className="hx-card-facts">
        <div><dt>Référence</dt><dd className="hx-mono">{p.reference}</dd></div>
        {(p.surface || p.rooms) && <div><dt>Caractéristiques</dt><dd>{[p.surface ? `${p.surface} m²` : "", p.rooms ? `${p.rooms} pièce(s)` : ""].filter(Boolean).join(" · ")}</dd></div>}
        <div><dt><FileText size={14} /> Dernière inspection</dt><dd>{p.last_inspection ? <Link to={`/app/inspections/${p.last_inspection.id}`}>{fmtDate(p.last_inspection.date)}</Link> : "Aucune inspection publiée"}</dd></div>
        <div><dt><CalendarClock size={14} /> Prochaine intervention</dt><dd>{p.next_intervention ? <Link to={`/app/interventions/${p.next_intervention.id}`}>{fmtDateTime(p.next_intervention.start)}</Link> : "Aucune"}</dd></div>
        {p.owner !== undefined && p.link && <div><dt>Lien</dt><dd>{p.link === "owner" ? "Propriétaire (acte d’achat)" : "Associé par l’administrateur"}</dd></div>}
      </dl>
    </article>
  );
}

export function MyProperties() {
  const { user, version } = useApp();
  const [rows, setRows] = useState<Property[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Property[]>("/hub/me/properties").then(setRows).catch((e: Error) => setError(e.message));
  }, [version]);
  return (
    <div className="hx-page">
      <header className="hx-page-head">
        <div>
          <span className="hx-kicker">Bonjour, {user?.name.split(" ")[0]}</span>
          <h1>Mes biens</h1>
          <p>Vos biens, leur dernière inspection et la prochaine intervention prévue.</p>
        </div>
      </header>
      {error && <div className="hx-alert hx-alert-error" role="alert">{error}</div>}
      {!rows ? <Skeleton rows={3} height={170} /> : !rows.length ? (
        <EmptyState icon={<Home size={26} />} title="Aucun bien associé" text="Contactez votre gestionnaire pour associer vos appartements à votre compte." />
      ) : (
        <div className="hx-card-grid">{rows.map((p) => <PropertyCard key={p.id} p={p} />)}</div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ admin: client apartments
export function ClientApartmentsPanel({ clientId }: { clientId: number }) {
  const { toast, refresh } = useApp();
  const [rows, setRows] = useState<Property[] | null>(null);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const load = () => api<Property[]>(`/hub/clients/${clientId}/apartments`).then(setRows).catch((e: Error) => setError(e.message));
  useEffect(() => { void load(); }, [clientId]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Section title="Appartements associés" subtitle="Biens dont ce client est propriétaire ou auxquels il est associé."
      action={<button className="btn btn-secondary btn-sm" onClick={() => setEditing(true)}><Pencil size={15} /> Modifier les appartements associés</button>}>
      {error && <div className="hx-alert hx-alert-error">{error}</div>}
      {!rows ? <Skeleton rows={2} height={110} /> : !rows.length ? (
        <p className="hx-muted-line">Aucun appartement associé.</p>
      ) : (
        // Columns follow the number of apartments: 2 → two halves, 4 → 2 × 2, 3 or more → three columns.
        <div className="hx-client-apts" data-odd={rows.length > 1 && rows.length % 2 === 1 ? "" : undefined} style={{ "--cols": rows.length === 4 ? 2 : Math.min(rows.length, 3) } as CSSProperties}>
          {rows.map((p) => <PropertyCard key={p.id} p={p} />)}
        </div>
      )}
      {editing && rows && (
        <AssociationEditor clientId={clientId} current={rows} onClose={() => setEditing(false)}
          onSaved={(next, summary) => { setRows(next); setEditing(false); toast(summary); refresh(); }} />
      )}
    </Section>
  );
}

type SearchRow = { id: number; code: string; reference: string; floor: number; floor_label: string;
  building: { id: number; code: string | null; name: string }; owner: string | null; associated_clients: string[] };

function AssociationEditor({ clientId, current, onClose, onSaved }: {
  clientId: number; current: Property[]; onClose: () => void; onSaved: (rows: Property[], summary: string) => void;
}) {
  const owned = new Set(current.filter((c) => c.link === "owner").map((c) => c.id));
  const [chosen, setChosen] = useState<Set<number>>(new Set(current.filter((c) => c.link === "associated").map((c) => c.id)));
  const [q, setQ] = useState("");
  const [building, setBuilding] = useState("");
  const [data, setData] = useState<{ items: SearchRow[]; buildings: { id: number; code: string | null; name: string; residence: string }[] } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => {
      api<typeof data>(`/hub/apartments/search?q=${encodeURIComponent(q)}${building ? `&building=${building}` : ""}`).then(setData).catch(() => setData(null));
    }, 200);
    return () => clearTimeout(t);
  }, [q, building]);
  const labels = useMemo(() => new Map(current.map((c) => [c.id, `${c.building.code} · ${c.code}`])), [current]);
  data?.items.forEach((i) => labels.set(i.id, `${i.building.code} · ${i.code}`));
  async function save() {
    setBusy(true);
    try {
      const r = await post<{ added: number[]; removed: number[]; apartments: Property[] }>(`/hub/clients/${clientId}/apartments`, { apartment_ids: [...chosen] });
      onSaved(r.apartments, `${r.added.length} ajouté(s), ${r.removed.length} retiré(s).`);
    } catch (e) {
      alert((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="hx-modal-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="hx-modal hx-modal-wide" role="dialog" aria-modal="true" aria-labelledby="assoc-title">
        <header className="hx-modal-head">
          <div><h2 id="assoc-title">Modifier les appartements associés</h2><p>Les biens possédés par acte d’achat restent associés et ne peuvent pas être retirés ici.</p></div>
          <button className="icon-btn" aria-label="Fermer" onClick={onClose}><X size={20} /></button>
        </header>
        <div className="hx-modal-body">
          <div className="hx-chip-row" aria-label="Sélection">
            {[...owned].map((id) => <span key={id} className="hx-chip hx-chip-strong">{labels.get(id)} · propriétaire</span>)}
            {[...chosen].map((id) => (
              <span key={id} className="hx-chip">{labels.get(id) || `#${id}`}
                <button aria-label={`Retirer ${labels.get(id)}`} onClick={() => setChosen((s) => { const n = new Set(s); n.delete(id); return n; })}><X size={13} /></button></span>
            ))}
            {!owned.size && !chosen.size && <span className="hx-muted-line">Aucun appartement sélectionné.</span>}
          </div>
          <div className="hx-form-grid">
            <label className="hx-field"><span>Rechercher</span>
              <span className="hx-search"><Search size={16} /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ex. : A01, H, B08…" /></span></label>
            <label className="hx-field"><span>Bâtiment</span>
              <select value={building} onChange={(e) => setBuilding(e.target.value)}>
                <option value="">Tous les bâtiments</option>
                {data?.buildings.map((b) => <option key={b.id} value={b.id}>{b.residence} · Bâtiment {b.code}</option>)}
              </select></label>
          </div>
          <ul className="hx-pick-list hx-scroll">
            {data?.items.map((a) => {
              const on = chosen.has(a.id) || owned.has(a.id);
              return (
                <li key={a.id}>
                  <label className={`hx-pick-row ${on ? "is-on" : ""}`}>
                    <input type="checkbox" aria-label={`Bâtiment ${a.building.code} · ${a.code}`} checked={on} disabled={owned.has(a.id)}
                      onChange={() => setChosen((s) => { const n = new Set(s); if (n.has(a.id)) n.delete(a.id); else n.add(a.id); return n; })} />
                    <span><strong><Building2 size={14} /> Bâtiment {a.building.code} · {a.code}</strong>
                      <small>{a.floor_label} · {a.reference}{a.owner ? ` · propriétaire : ${a.owner}` : ""}{a.associated_clients.length ? ` · associé à : ${a.associated_clients.join(", ")}` : ""}</small></span>
                  </label>
                </li>
              );
            })}
            {data && !data.items.length && <li className="hx-muted-line">Aucun appartement trouvé.</li>}
          </ul>
        </div>
        <footer className="hx-modal-foot">
          <button className="btn btn-ghost" onClick={onClose}>Annuler</button>
          <button className="btn btn-primary" disabled={busy} onClick={save}><Plus size={16} /> Enregistrer les associations</button>
        </footer>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ notifications
type Notice = { id: number; title: string; body: string; category: string; link: string; read: boolean; created_at: string };
const NOTICE_ICON: Record<string, typeof Bell> = {
  inspection_published: FileText, report_available: FileText, intervention_proposed: CalendarClock,
  slot_changed: Clock3, postpone_requested: Clock3, slot_accepted: CheckCircle2, slot_confirmed: CheckCircle2,
  intervention_cancelled: CircleSlash, intervention_completed: CheckCircle2, intervention_assigned: Wrench,
};

export function NotificationsPage() {
  const { refresh, version } = useApp();
  const navigate = useNavigate();
  const [data, setData] = useState<{ unread: number; items: Notice[] } | null>(null);
  const [only, setOnly] = useState(false);
  const [error, setError] = useState("");
  const load = () => api<{ unread: number; items: Notice[] }>("/hub/notifications").then(setData).catch((e: Error) => setError(e.message));
  useEffect(() => { void load(); }, [version]);
  async function markAll() {
    try { await post("/hub/notifications/read-all"); refresh(); await load(); } catch (e) { setError((e as Error).message); }
  }
  async function markRead(id: number) {
    try { await post(`/hub/notifications/${id}/read`); refresh(); await load(); } catch (e) { setError((e as Error).message); }
  }
  async function open(n: Notice) {
    try {
      if (!n.read) await post(`/hub/notifications/${n.id}/read`);
    } catch (e) {
      setError((e as Error).message);
      return;
    }
    refresh();
    if (n.link) void navigate(n.link);
    else void load();
  }
  const list = (data?.items || []).filter((n) => !only || !n.read);
  return (
    <div className="hx-page">
      <header className="hx-page-head">
        <div>
          <span className="hx-kicker">Suivi</span>
          <h1>Notifications</h1>
          <p>{data ? `${data.unread} non lue${data.unread > 1 ? "s" : ""}` : "Chargement…"}</p>
        </div>
        <div className="hx-inline">
          <button className="btn btn-ghost" onClick={() => setOnly((v) => !v)}>{only ? "Tout afficher" : "Non lues uniquement"}</button>
          <button className="btn btn-secondary" disabled={!data?.unread} onClick={() => void markAll()}>
            <CheckCheck size={16} /> Tout marquer comme lu
          </button>
        </div>
      </header>
      {error && <div className="hx-alert hx-alert-error" role="alert">{error}</div>}
      {!data ? <Skeleton rows={4} height={72} /> : !list.length ? (
        <EmptyState icon={<BellRing size={26} />} title={only ? "Aucune notification non lue" : "Aucune notification"} text="Vous serez averti ici des nouvelles inspections, rapports et rendez-vous." />
      ) : (
        <ul className="hx-notices">
          {list.map((n) => {
            const Icon = NOTICE_ICON[n.category] || Bell;
            return (
              <li key={n.id} className={n.read ? "" : "is-unread"}>
                <button onClick={() => void open(n)}>
                  <span className="hx-notice-icon"><Icon size={18} /></span>
                  <span className="hx-notice-text"><strong>{n.title}</strong><span>{n.body}</span><small>{fmtDateTime(n.created_at)}</small></span>
                  {!n.read && <Pill tone="blue">Nouveau</Pill>}
                </button>
                {!n.read && <button className="icon-btn" aria-label="Marquer comme lue" onClick={() => void markRead(n.id)}><CheckCheck size={16} /></button>}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

