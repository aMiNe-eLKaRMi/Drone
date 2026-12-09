import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Download, Eye, FileText, RefreshCw, Send, X } from "lucide-react";
import { api, post } from "../../api";
import { useApp } from "../../context";
import type { ApartmentRef, BuildingRef } from "../../hub";
import { apartmentList, fmtDateTime } from "../../hub";
import { EmptyState, Pill, Skeleton } from "./ui";
import { Pagination } from "../../components";

const PAGE_SIZE = 10;

export type ReportRow = {
  id: number;
  version: number;
  status: "generated" | "published" | "outdated" | "superseded";
  status_label: string;
  published: boolean;
  format: string;
  title: string;
  inspection: { id: number; reference: string; title: string } | null;
  buildings: BuildingRef[];
  apartments: ApartmentRef[];
  generated_at: string | null;
  published_at: string | null;
  anomalies: number | null;
  latest: boolean;
  can_publish: boolean;
};

const TONE: Record<ReportRow["status"], string> = { generated: "blue", published: "forest", outdated: "amber", superseded: "neutral" };
type Filter = "all" | "generated" | "published" | "outdated";

/** Administrator list of inspection reports; reports are created by validating an inspection, never by hand. */
export function ReportsPage() {
  const { toast } = useApp();
  const [rows, setRows] = useState<ReportRow[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [page, setPage] = useState(1);
  const [view, setView] = useState<{ url: string; row: ReportRow } | null>(null);
  useEffect(() => () => { if (view) URL.revokeObjectURL(view.url); }, [view]);

  const load = useCallback(() => {
    api<ReportRow[]>("/hub/reports")
      .then((r) => { setRows(r); setError(""); })
      .catch((e: Error) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  const shown = useMemo(() => (rows || []).filter((r) => filter === "all" || r.status === filter
    || (filter === "published" && r.published && r.status !== "outdated")), [rows, filter]);
  const current = Math.min(page, Math.max(1, Math.ceil(shown.length / PAGE_SIZE)));
  const count = (f: Filter) => (rows || []).filter((r) => f === "all" || r.status === f || (f === "published" && r.published && r.status !== "outdated")).length;

  async function blob(row: ReportRow) {
    return api<Blob>(`/hub/reports/${row.id}/pdf?download=false`, { headers: { Accept: "application/octet-stream" } });
  }
  async function consult(row: ReportRow) {
    setBusy(row.id);
    try {
      setView({ url: URL.createObjectURL(await blob(row)), row });
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(null);
    }
  }
  async function download(row: ReportRow) {
    setBusy(row.id);
    try {
      const href = URL.createObjectURL(await blob(row));
      const a = document.createElement("a");
      a.href = href;
      a.download = `${row.inspection?.reference || "rapport"}_V${row.version}.pdf`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(href), 5000);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(null);
    }
  }
  async function publish(row: ReportRow) {
    setBusy(row.id);
    try {
      const r = await post<{ version: number; recipients: number }>(`/hub/reports/${row.id}/publish`);
      toast(`Rapport V${r.version} publié · ${r.recipients} client(s) notifié(s).`);
      load();
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(null);
    }
  }
  async function regenerate(row: ReportRow) {
    if (!row.inspection) return;
    setBusy(row.id);
    try {
      const r = await post<{ created: boolean; report: { version: number } }>(`/hub/inspections/${row.inspection.id}/validate`);
      toast(r.created ? `Rapport V${r.report.version} généré.` : `Le rapport V${r.report.version} est déjà à jour.`);
      load();
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="hx-page">
      <header className="hx-page-head">
        <div>
          <span className="hx-kicker">Inspections & résultats</span>
          <h1>Rapports</h1>
          <p>Chaque rapport est généré automatiquement à la validation d’une inspection, puis publié pour les clients concernés.</p>
        </div>
      </header>
      <div className="hx-tabs" role="tablist" aria-label="Statut des rapports">
        {([["all", "Tous"], ["generated", "À publier"], ["published", "Publiés"], ["outdated", "À actualiser"]] as [Filter, string][]).map(([key, text]) => (
          <button key={key} role="tab" aria-selected={filter === key} className={filter === key ? "is-active" : ""} onClick={() => { setFilter(key); setPage(1); }}>
            {text} <span className="hx-count">{count(key)}</span>
          </button>
        ))}
      </div>
      {error && <div className="hx-alert hx-alert-error" role="alert">{error}</div>}
      {!rows ? <Skeleton rows={3} height={120} /> : !shown.length ? (
        <EmptyState icon={<FileText size={26} />} title="Aucun rapport"
          text={filter === "all" ? "Validez une inspection : son rapport PDF apparaîtra ici automatiquement." : "Aucun rapport pour ce filtre."} />
      ) : (
        <ul className="hx-report-cards">
          {shown.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE).map((r) => (
            <li key={r.id} className="hx-report-card" data-report-id={r.id}>
              <div className="hx-report-main">
                <span className="hx-kicker">{r.inspection?.reference || "—"} · Version {r.version}{r.format !== "v3" ? " · ancien format" : ""}</span>
                <h2>{r.title}</h2>
                <dl className="hx-report-facts">
                  <div><dt>Bâtiments</dt><dd>{r.buildings.length ? r.buildings.map((b) => b.code || b.name).join(", ") : "—"}</dd></div>
                  <div><dt>Appartements</dt><dd>{r.apartments.length ? apartmentList(r.apartments) : "Aucun identifié avec certitude"}</dd></div>
                  <div><dt>Généré le</dt><dd>{fmtDateTime(r.generated_at)}</dd></div>
                  <div><dt>Anomalies confirmées</dt><dd>{r.anomalies ?? "—"}</dd></div>
                  {r.published_at && <div><dt>Publié le</dt><dd>{fmtDateTime(r.published_at)}</dd></div>}
                </dl>
              </div>
              <div className="hx-report-side">
                <Pill tone={TONE[r.status]}>{r.status_label}</Pill>
                <div className="hx-report-actions">
                  <button className="btn btn-secondary btn-sm" onClick={() => void consult(r)} disabled={busy === r.id}><Eye size={15} /> Consulter</button>
                  <button className="btn btn-ghost btn-sm" onClick={() => void download(r)} disabled={busy === r.id}><Download size={15} /> Télécharger le PDF</button>
                  {r.inspection && <Link className="btn btn-ghost btn-sm" to={`/app/inspections/${r.inspection.id}`}>Voir l’inspection</Link>}
                  {r.can_publish && <button className="btn btn-primary btn-sm" onClick={() => void publish(r)} disabled={busy === r.id}><Send size={15} /> Publier</button>}
                  {r.status === "outdated" && (
                    <button className="btn btn-primary btn-sm" onClick={() => void regenerate(r)} disabled={busy === r.id}
                      title="Valide de nouveau l’inspection et génère une nouvelle version, si toutes les photographies sont validées.">
                      <RefreshCw size={15} /> Régénérer
                    </button>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
      {shown.length > PAGE_SIZE && (
        <Pagination page={current} total={shown.length} pageSize={PAGE_SIZE}
          onChange={(n) => { setPage(n); window.scrollTo({ top: 0, behavior: "smooth" }); }} />
      )}
      {view && (
        <div className="hx-viewer hx-pdf" role="dialog" aria-modal="true" aria-label="Rapport PDF">
          <div className="hx-pdf-head">
            <strong>{view.row.title} · V{view.row.version}</strong>
            <span className="hx-inline">
              <a className="btn btn-secondary btn-sm" href={view.url} download={`${view.row.inspection?.reference || "rapport"}_V${view.row.version}.pdf`}><Download size={15} /> Télécharger</a>
              <button className="icon-btn" aria-label="Fermer le rapport" onClick={() => setView(null)}><X size={20} /></button>
            </span>
          </div>
          <iframe title="Rapport PDF" src={view.url} />
        </div>
      )}
    </div>
  );
}
