import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Building2, Camera, ClipboardCheck, FileText, Film, RotateCcw, Search, SearchX, TriangleAlert } from "lucide-react";
import { api } from "../../api";
import { useApp } from "../../context";
import type { Facets, InspectionSummary, Option } from "../../hub";
import { apartmentList, fmtDate } from "../../hub";
import { EmptyState, Pill, Skeleton } from "./ui";
import { Pagination } from "../../components";

const PAGE_SIZE = 12;

const FILTERS: { key: keyof Facets; label: string; all: string }[] = [
  { key: "building", label: "Bâtiment", all: "Tous les bâtiments" },
  { key: "apartment", label: "Appartement", all: "Tous les appartements" },
  { key: "inspection", label: "Inspection", all: "Toutes les inspections" },
  { key: "status", label: "Statut", all: "Tous les statuts" },
  { key: "defect", label: "Type de défaut", all: "Tous les types" },
];
// Inspections terrain: building, apartment, status, defect type. Clients: building, apartment, inspection, defect type.
const VISIBLE: Record<"terrain" | "client", (keyof Facets)[]> = {
  terrain: ["building", "apartment", "status", "defect"],
  client: ["building", "apartment", "inspection", "defect"],
};
const STATE_TONE: Record<string, string> = { to_validate: "amber", in_progress: "blue", ready: "blue", validated: "green", published: "forest" };
const REPORT_LABEL: Record<string, string> = {
  none: "Aucun rapport", generated: "Généré, non publié", published: "Publié", outdated: "À actualiser",
};

export function InspectionExplorer({ variant }: { variant: "terrain" | "client" }) {
  const { user, version } = useApp();
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState<{ items: InspectionSummary[]; facets: Facets } | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState(params.get("q") || "");
  const [page, setPage] = useState(1);
  const top = useRef<HTMLDivElement>(null);
  const visibleFilters = useMemo(() => FILTERS.filter((f) => VISIBLE[variant].includes(f.key)), [variant]);
  const query = useMemo(() => {
    const search = new URLSearchParams();
    for (const f of visibleFilters) {
      const value = params.get(f.key);
      if (value) search.set(f.key, value);
    }
    if (params.get("q")) search.set("q", params.get("q")!);
    return search.toString();
  }, [params, visibleFilters]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api<{ items: InspectionSummary[]; facets: Facets }>(`/hub/inspections${query ? `?${query}` : ""}`)
      .then((d) => active && (setData(d), setError("")))
      .catch((e: Error) => active && setError(e.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [query, version]);
  useEffect(() => setPage(1), [query]);

  useEffect(() => {
    const timer = setTimeout(() => {
      const next = new URLSearchParams(params);
      if (q.trim()) next.set("q", q.trim());
      else next.delete("q");
      if (next.toString() !== params.toString()) setParams(next, { replace: true });
    }, 300);
    return () => clearTimeout(timer);
  }, [q]); // eslint-disable-line react-hooks/exhaustive-deps

  function choose(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  }
  function reset() {
    setQ("");
    setParams(new URLSearchParams(), { replace: true });
  }
  const active = visibleFilters.some((f) => params.get(f.key)) || !!params.get("q");
  const options = (key: keyof Facets): Option[] => {
    const list = data?.facets[key] || [];
    const current = params.get(key);
    if (current && !list.some((o) => String(o.value) === current))
      return [{ value: current, label: "Sélection actuelle (aucun résultat)", count: 0 }, ...list];
    return list;
  };

  // Client-side pagination of the inspections terrain list (the API returns the filtered set with its facets).
  const paged = variant === "terrain";
  const current = Math.min(page, Math.max(1, Math.ceil((data?.items.length || 0) / PAGE_SIZE)));
  return (
    <div className="hx-explorer" ref={top}>
      <div className="hx-filterbar" role="search">
        <label className="hx-search">
          <Search size={16} aria-hidden />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Rechercher une inspection…" aria-label="Rechercher une inspection" />
        </label>
        <div className="hx-filter-grid" data-count={visibleFilters.length}>
          {visibleFilters.map((f) => {
            const list = options(f.key);
            return (
              <label key={f.key} className="hx-filter">
                <span>{f.label}</span>
                <select
                  value={params.get(f.key) || ""}
                  onChange={(e) => choose(f.key, e.target.value)}
                  disabled={!list.length && !params.get(f.key)}
                  aria-label={f.label}
                >
                  <option value="">{list.length ? f.all : "Aucune valeur disponible"}</option>
                  {list.map((o) => (
                    <option key={String(o.value)} value={String(o.value)}>
                      {o.label}{f.key !== "inspection" && o.count ? ` (${o.count})` : ""}
                    </option>
                  ))}
                </select>
              </label>
            );
          })}
        </div>
        <div className="hx-filterbar-foot">
          <span aria-live="polite">
            {loading ? "Mise à jour…" : `${data?.items.length ?? 0} inspection${(data?.items.length ?? 0) > 1 ? "s" : ""}`}
          </span>
          <button className="btn btn-secondary btn-sm" onClick={reset} disabled={!active}>
            <RotateCcw size={15} /> Réinitialiser les filtres
          </button>
        </div>
      </div>

      {error && <div className="hx-alert hx-alert-error" role="alert">{error}</div>}
      {loading && !data ? (
        <Skeleton rows={4} height={150} />
      ) : data && !data.items.length ? (
        <EmptyState
          icon={<SearchX size={26} />}
          title={active ? "Aucune inspection ne correspond" : variant === "client" ? "Aucune inspection publiée" : "Aucune inspection"}
          text={active ? "Modifiez ou réinitialisez les filtres pour élargir la recherche."
            : variant === "client" ? "Les inspections apparaîtront ici dès qu’un rapport concernant vos biens sera publié."
              : "Les inspections apparaîtront ici après l’import des missions du drone."}
          action={active ? <button className="btn btn-secondary" onClick={reset}>Réinitialiser les filtres</button> : undefined}
        />
      ) : (
        <div className={`hx-card-grid ${loading ? "is-refreshing" : ""}`}>
          {(paged ? data!.items.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE) : data?.items)?.map((item) => (
            <InspectionCard key={item.id} item={item} admin={user?.role === "admin"} />
          ))}
        </div>
      )}
      {paged && data && data.items.length > PAGE_SIZE && (
        <Pagination page={current} total={data.items.length} pageSize={PAGE_SIZE}
          onChange={(n) => { setPage(n); top.current?.scrollIntoView?.({ behavior: "smooth", block: "start" }); }} />
      )}
    </div>
  );
}

function InspectionCard({ item, admin }: { item: InspectionSummary; admin: boolean }) {
  const incomplete = item.coverage.complete === false;
  return (
    <Link to={`/app/inspections/${item.id}`} className="hx-card hx-inspection-card">
      <div className="hx-card-top">
        <span className="hx-card-kicker">{item.reference} · {fmtDate(item.date)}</span>
        <Pill tone={STATE_TONE[item.validation_state] || "neutral"}>{item.validation_label}</Pill>
      </div>
      <h3>{item.title}</h3>
      <dl className="hx-card-facts">
        <div><dt><Building2 size={14} /> Bâtiments</dt><dd>{item.buildings.map((b) => b.code || b.name).join(", ") || "—"}</dd></div>
        <div><dt>Appartements</dt><dd>{item.apartments.length ? apartmentList(item.apartments) : "Non identifiés"}</dd></div>
      </dl>
      {incomplete && admin && (
        <p className="hx-card-warning"><TriangleAlert size={14} /> Couverture obtenue : {item.coverage.photographed_points ?? 0} / {item.coverage.planned_points} points</p>
      )}
      <ul className="hx-card-metrics">
        <li title="Photographies"><Camera size={15} /> {item.photo_count}{item.matching_photos !== undefined ? ` (${item.matching_photos} filtrées)` : ""}</li>
        {admin && <li title="Vidéos"><Film size={15} /> {item.video_count}</li>}
        <li title="Constats (anomalies présumées)"><TriangleAlert size={15} /> {item.findings_count} constat{item.findings_count > 1 ? "s" : ""}</li>
        <li title="Anomalies validées"><ClipboardCheck size={15} /> {item.validated_anomalies} validée{item.validated_anomalies > 1 ? "s" : ""}</li>
      </ul>
      <div className="hx-card-foot">
        {admin && <span className="hx-progress-mini" aria-label={`${item.validated_count} photographies validées sur ${item.photo_count}`}>
          <span style={{ width: `${item.photo_count ? (item.validated_count / item.photo_count) * 100 : 0}%` }} />
        </span>}
        <span className="hx-report-state"><FileText size={14} /> {REPORT_LABEL[item.report.state] || item.report.state}{item.report.version ? ` · V${item.report.version}` : ""}</span>
      </div>
    </Link>
  );
}
