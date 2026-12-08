import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, BrainCircuit, CheckSquare, PauseCircle, RefreshCw } from "lucide-react";
import { api, ApiError, post } from "../api";
import { Empty, ErrorState, Loading, Modal, PageHeader, Panel } from "../components";
import {
  CLASS_COLOR, confirmationDetail, estimateDuration, estimateRequests, MODE_LABEL, photoTitle, stateLabel, stateTone,
  type AiJob, type AiPhoto, type AiStatus, type AnalysisMode,
} from "../ai";
import { useAuthImage } from "../useAuthImage";
import { AiPhotoViewer } from "./AiPhotoViewer";

const PAGE = 48;
type Listing = { total: number; items: AiPhoto[]; missions: { mission_id: string; photos: number; source: string }[]; buildings: string[]; facades: string[] };
type Pending = { body: Record<string, unknown>; photos: number; estimated: [number, number] };
const STATES = ["", "not_analyzed", "defects_found", "needs_review", "no_defect", "insufficient_quality", "failed", "queued", "rate_limited"];

function Thumb({ photo }: { photo: AiPhoto }) {
  const [visible, setVisible] = useState(false);
  const [node, setNode] = useState<HTMLSpanElement | null>(null);
  useEffect(() => {
    if (!node || visible) return;
    if (typeof IntersectionObserver === "undefined") { setVisible(true); return; }
    const o = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting)) { setVisible(true); o.disconnect(); } }, { rootMargin: "200px" });
    o.observe(node);
    return () => o.disconnect();
  }, [node, visible]);
  const image = useAuthImage(visible ? `/ai/photos/image?key=${encodeURIComponent(photo.key)}&thumbnail=true` : null);
  return image.url ? <img src={image.url} alt="" loading="lazy" /> : <span ref={setNode} className="saada-thumb-placeholder ai-shimmer">{image.error ? "Indisponible" : ""}</span>;
}

function Kpi({ label, value, tone = "" }: { label: string; value: number | string; tone?: string }) {
  return <div className={`ai-kpi ${tone}`}><strong>{value}</strong><span>{label}</span></div>;
}

export function AiAnalysisPage() {
  const [status, setStatus] = useState<AiStatus | null>(null), [jobs, setJobs] = useState<AiJob[]>([]);
  const [listing, setListing] = useState<Listing | null>(null), [error, setError] = useState(""), [message, setMessage] = useState("");
  const [mission, setMission] = useState(""), [building, setBuilding] = useState(""), [facade, setFacade] = useState("");
  const [state, setState] = useState(""), [offset, setOffset] = useState(0), [mode, setMode] = useState<AnalysisMode>("standard");
  const [selected, setSelected] = useState<Set<string>>(new Set()), [viewer, setViewer] = useState<AiPhoto | null>(null);
  const [pending, setPending] = useState<Pending | null>(null), [busy, setBusy] = useState(false), [jobDetail, setJobDetail] = useState<AiJob | null>(null);

  const query = useMemo(() => {
    const q = new URLSearchParams({ offset: String(offset), limit: String(PAGE) });
    if (mission) q.set("mission_id", mission); if (building) q.set("building", building);
    if (facade) q.set("facade", facade); if (state) q.set("status", state);
    return q.toString();
  }, [mission, building, facade, state, offset]);

  const refresh = useCallback(() => Promise.all([
    api<AiStatus>("/ai/status").then(setStatus), api<AiJob[]>("/ai/jobs").then(setJobs),
    api<Listing>(`/ai/photos?${query}`).then(setListing),
  ]).catch((e) => setError(e.message)), [query]);
  useEffect(() => { refresh(); }, [refresh]);
  const active = jobs.some((j) => j.status === "queued" || j.status === "processing");
  useEffect(() => { const t = setInterval(refresh, active ? 4000 : 20000); return () => clearInterval(t); }, [refresh, active]);
  useEffect(() => { if (!mission && listing?.missions.length) setMission(listing.missions[listing.missions.length - 1].mission_id); }, [listing, mission]);

  const launch = async (body: Record<string, unknown>) => {
    setBusy(true); setMessage(""); setError("");
    try {
      const job = await post<AiJob & { skipped_already_queued?: number }>("/ai/jobs", { mode, ...body });
      setMessage(`${job.total} photo(s) ajoutée(s) à la file (${MODE_LABEL[job.mode].split(" — ")[0]})${job.skipped_already_queued ? ` ; ${job.skipped_already_queued} déjà en file` : ""}.`);
      setSelected(new Set()); setPending(null); await refresh();
    } catch (e) {
      const confirm = e instanceof ApiError ? confirmationDetail(e.detail) : null;
      if (confirm) setPending({ body, photos: confirm.photos, estimated: confirm.estimated_requests });
      else setError((e as Error).message);
    } finally { setBusy(false); }
  };
  const jobAction = (job: AiJob, action: "cancel" | "retry") => post(`/ai/jobs/${job.id}/${action}`).then(refresh).catch((e) => setError(e.message));
  const toggle = (key: string) => setSelected((s) => { const n = new Set(s); n.has(key) ? n.delete(key) : n.add(key); return n; });

  if (!status && error) return <ErrorState message={error} retry={refresh} />;
  if (!status || !listing) return <Loading text="Chargement de l’analyse intelligente…" />;
  const c = status.counts, maxClass = Math.max(1, ...status.classes.map((k) => k.count));
  const headers = status.quota.provider_headers;
  const scopeBody = { mission_id: mission || undefined, building_ref: building || undefined, facade_ref: facade || undefined };

  return <div className="ai-page">
    <PageHeader eyebrow="INSPECTIONS & RÉSULTATS" title="Analyse intelligente"
      description="Analyse post-vol des photographies du drone par un modèle de vision. Les résultats sont des candidats : chaque anomalie est confirmée par un administrateur avant tout rapport.">
      <button className="btn btn-secondary" onClick={refresh}><RefreshCw size={16} /> Actualiser</button>
    </PageHeader>

    {status.provider === "reference" ? <>
      <p className="ai-notice" role="note">Fournisseur actif : <strong>base de référence visuelle préannotée de la simulation</strong>. Chaque photo de la campagne de référence a été examinée visuellement par Claude ; une nouvelle photo reprend les annotations de son point permanent seulement si l’environnement, la pose et le cadrage correspondent. Ce n’est ni YOLO ni une IA en temps réel : chaque constat reste à valider par un administrateur. Groq est facultatif et désactivé ; YOLO est conservé mais désactivé.</p>
      {!status.configured && <p className="saada-inline-warning" role="alert"><AlertTriangle size={16} /> Base de référence indisponible{status.reference?.error ? ` : ${status.reference.error}` : ""}.</p>}
    </> : <>
      {!status.enabled && <p className="saada-inline-warning" role="alert"><AlertTriangle size={16} /> Analyse désactivée sur ce serveur (AI_ANALYSIS_ENABLED). Les résultats existants restent consultables.</p>}
      {status.enabled && !status.configured && <p className="saada-inline-warning" role="alert">Aucune clé de fournisseur n’est configurée côté serveur.</p>}
    </>}
    {status.paused_reason && <p className="saada-inline-error" role="alert"><PauseCircle size={16} /> Analyses suspendues : {status.paused_reason} <button className="btn btn-secondary btn-sm" onClick={() => post("/ai/provider/resume").then(refresh)}>Reprendre</button></p>}
    {error && <p className="saada-inline-error" role="alert">{error}</p>}
    {message && <p className="ai-notice" role="status">{message}</p>}

    <section className="ai-kpis" aria-label="Indicateurs">
      <Kpi label="Photos disponibles" value={c.photos} /><Kpi label="Analysées" value={c.analyzed} />
      <Kpi label="En attente" value={c.pending} tone={c.pending ? "info" : ""} /><Kpi label="Avec défaut(s)" value={c.with_defects} tone="danger" />
      <Kpi label="Sans défaut visible" value={c.no_defect} tone="success" /><Kpi label="Incertaines" value={c.needs_review} tone="warning" />
      <Kpi label="Inexploitables" value={c.insufficient_quality} /><Kpi label="Échecs" value={c.failed} tone={c.failed ? "danger" : ""} />
    </section>

    <div className="ai-grid-2">
      {status.provider === "reference" ? <Panel title="Base de référence" subtitle={status.model}>
        <dl className="ai-meta">
          <dt>Points annotés</dt><dd>{status.reference?.points ?? 0}</dd>
          <dt>Environnement</dt><dd>{status.reference?.environment_version ? status.reference.environment_version.slice(0, 12) : "?"}</dd>
          <dt>Appels externes</dt><dd>aucun (consultation locale du fichier)</dd>
          <dt>Fournisseurs</dt><dd>{(status.providers ?? []).map((p) => `${p.label}${p.active ? " — actif" : ""}`).join(" · ")}</dd>
        </dl>
      </Panel> :
      <Panel title="Modèle et quotas" subtitle={`${status.provider} · ${status.model} · prompt ${status.prompt_version}`}>
        <dl className="ai-meta">
          <dt>Aujourd’hui</dt><dd>{status.quota.requests_today} / {status.limits.daily_requests} requêtes · {status.quota.tokens_today.toLocaleString("fr-FR")}{status.limits.daily_tokens ? ` / ${status.limits.daily_tokens.toLocaleString("fr-FR")}` : ""} jetons (plafonds locaux)</dd>
          <dt>Fournisseur</dt><dd>{headers.remaining_requests_day != null ? `${headers.remaining_requests_day} / ${headers.limit_requests_day ?? "?"} requêtes restantes (jour)` : "pas encore d’en-tête reçu"}{headers.remaining_tokens_minute != null ? ` · ${headers.remaining_tokens_minute} jetons/min restants` : ""}</dd>
          <dt>Cadence</dt><dd>≤ {status.limits.requests_per_minute} req/min et ≤ {status.limits.tokens_per_minute.toLocaleString("fr-FR")} jetons/min · {status.quota.requests_last_minute} dans la dernière minute</dd>
          <dt>État</dt><dd>{status.quota.blocked_for_s > 0 ? `En attente du quota (${Math.ceil(status.quota.blocked_for_s)} s) : ${status.quota.block_reason}` : status.worker_running ? "Prêt" : "Traitement arrêté sur ce serveur"}{status.quota.rate_limited_today ? ` · ${status.quota.rate_limited_today} refus 429 aujourd’hui` : ""}</dd>
        </dl>
        <p className="muted ai-small">Offre gratuite uniquement : aucune option payante n’est activée. Seuls les pixels de la photo sont envoyés (ni nom, ni adresse, ni identifiant).</p>
      </Panel>}
      <Panel title="Répartition par classe" subtitle={`${c.findings_to_review} constat(s) à examiner`}>
        <ul className="ai-bars">{status.classes.map((k) => <li key={k.class_name}><span>{k.label}</span>
          <span className="ai-bar"><i style={{ width: `${(k.count / maxClass) * 100}%`, background: CLASS_COLOR[k.class_name] }} /></span><strong>{k.count}</strong></li>)}</ul>
      </Panel>
    </div>

    <Panel title="Lancer une analyse" subtitle={`Au-delà de ${status.mass_threshold} photos, une confirmation est demandée.`}>
      <div className="ai-filters">
        <label>Mission<select value={mission} onChange={(e) => { setMission(e.target.value); setBuilding(""); setFacade(""); setOffset(0); }}>
          {listing.missions.map((m) => <option key={m.mission_id} value={m.mission_id}>{m.mission_id.slice(0, 8)} · {m.photos} photos · vol</option>)}</select></label>
        <label>Bâtiment<select value={building} onChange={(e) => { setBuilding(e.target.value); setFacade(""); setOffset(0); }}><option value="">Tous</option>{listing.buildings.map((b) => <option key={b} value={b}>{b.split("-").pop()}</option>)}</select></label>
        <label>Façade<select value={facade} onChange={(e) => { setFacade(e.target.value); setOffset(0); }} disabled={!building}><option value="">Toutes</option>{listing.facades.map((f) => <option key={f} value={f}>{f.split("-").pop()}</option>)}</select></label>
        <label>Mode<select value={mode} onChange={(e) => setMode(e.target.value as AnalysisMode)}>{(Object.keys(MODE_LABEL) as AnalysisMode[]).map((m) => <option key={m} value={m}>{MODE_LABEL[m]}</option>)}</select></label>
      </div>
      <div className="ai-actions">
        <button className="btn btn-primary" disabled={busy || !selected.size} onClick={() => launch({ scope: "photos", photo_keys: [...selected] })}><CheckSquare size={16} /> Analyser la sélection ({selected.size})</button>
        <button className="btn btn-secondary" disabled={busy || !building || !!facade} onClick={() => launch({ scope: "building", ...scopeBody })}>Le bâtiment</button>
        <button className="btn btn-secondary" disabled={busy || !facade} onClick={() => launch({ scope: "facade", ...scopeBody })}>La façade</button>
        <button className="btn btn-secondary" disabled={busy || !mission} onClick={() => launch({ scope: "mission", mission_id: mission })}>Toute la mission</button>
        <button className="btn btn-secondary" disabled={busy} onClick={() => launch({ scope: "unanalyzed", ...scopeBody })}>Non analysées</button>
        <button className="btn btn-secondary" disabled={busy || !c.failed} onClick={() => launch({ scope: "failed", ...scopeBody, force: true })}>Reprendre les échecs</button>
      </div>
    </Panel>

    {jobs.length > 0 && <Panel title="Tâches d’analyse" subtitle="Suivi en temps réel ; les tâches survivent à un redémarrage du serveur.">
      <ul className="ai-jobs">{jobs.slice(0, 8).map((j) => <li key={j.id}>
        <div><strong>{j.total} photo(s) · {j.mode}</strong><small>{new Date(j.created_at).toLocaleString("fr-FR")} · {Object.entries(j.counts).map(([k, v]) => `${stateLabel(k).toLowerCase()} ${v}`).join(" · ")} · {j.requests_sent} requête(s)</small></div>
        <span className="saada-progress ai-progress" role="progressbar" aria-valuenow={Math.round(j.progress * 100)} aria-valuemin={0} aria-valuemax={100}><span style={{ width: `${j.progress * 100}%` }} /></span>
        <span className={`ai-pill ai-pill-${stateTone(j.status)}`}>{stateLabel(j.status)}</span>
        <span className="ai-job-actions">
          {(j.status === "queued" || j.status === "processing") && <button className="btn btn-secondary btn-sm" onClick={() => jobAction(j, "cancel")}>Annuler</button>}
          {j.counts.failed > 0 && <button className="btn btn-secondary btn-sm" onClick={() => jobAction(j, "retry")}>Reprendre</button>}
          {(j.counts.failed > 0 || j.counts.rate_limited > 0) && <button className="btn btn-secondary btn-sm" onClick={() => api<AiJob>(`/ai/jobs/${j.id}`).then(setJobDetail)}>Erreurs</button>}
        </span>
      </li>)}</ul>
    </Panel>}

    <Panel title="Photographies" subtitle={`${listing.total} photo(s) pour ce filtre`} action={<label className="ai-inline">État<select value={state} onChange={(e) => { setState(e.target.value); setOffset(0); }}>{STATES.map((s) => <option key={s} value={s}>{s ? stateLabel(s) : "Tous"}</option>)}</select></label>}>
      <div className="ai-select-bar">
        <button className="btn btn-secondary btn-sm" onClick={() => setSelected(new Set([...selected, ...listing.items.map((p) => p.key)]))}>Sélectionner la page</button>
        {selected.size > 0 && <button className="btn btn-secondary btn-sm" onClick={() => setSelected(new Set())}>Vider la sélection ({selected.size})</button>}
      </div>
      {!listing.items.length ? <Empty title="Aucune photo" description="Aucune photographie ne correspond à ces filtres." /> :
        <div className="saada-gallery ai-gallery">{listing.items.map((p) => <article key={p.key} className={`saada-photo-card ai-card ${selected.has(p.key) ? "ai-card-selected" : ""}`} data-ai-state={p.analysis_state}>
          <label className="ai-check"><input type="checkbox" checked={selected.has(p.key)} onChange={() => toggle(p.key)} aria-label={`Sélectionner ${p.name}`} /></label>
          <button className="ai-card-open" onClick={() => setViewer(p)} aria-label={`Ouvrir ${p.name}`}><Thumb photo={p} /></button>
          <span><strong>{photoTitle(p)}</strong>
            <span className={`ai-pill ai-pill-${stateTone(p.analysis_state)}`}>{stateLabel(p.analysis_state)}{p.findings ? ` · ${p.findings}` : ""}</span>
            {p.task_error && <small className="ai-error-text">{p.task_error}</small>}</span>
        </article>)}</div>}
      {listing.total > PAGE && <div className="ai-pager">
        <button className="btn btn-secondary btn-sm" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Précédent</button>
        <span className="muted">{offset + 1}–{Math.min(listing.total, offset + PAGE)} / {listing.total}</span>
        <button className="btn btn-secondary btn-sm" disabled={offset + PAGE >= listing.total} onClick={() => setOffset(offset + PAGE)}>Suivant</button>
      </div>}
    </Panel>

    {pending && <Modal title="Confirmer l’analyse massive" subtitle="Les photographies seront envoyées au fournisseur externe dans la limite des quotas gratuits." onClose={() => setPending(null)}>
      <div className="ai-confirm">
        <p><strong>{pending.photos}</strong> photos · <strong>{estimateRequests(mode, pending.photos)}</strong> requêtes · <strong>{estimateDuration(mode, pending.photos, status)}</strong> au rythme autorisé.</p>
        <p className="muted">Quota du jour : {status.quota.requests_today} / {status.limits.daily_requests} requêtes. Au-delà, les tâches attendent le quota suivant sans dépense.</p>
        <div className="ai-actions"><button className="btn btn-primary" disabled={busy} onClick={() => launch({ ...pending.body, confirm_mass: true })}>Confirmer et lancer</button><button className="btn btn-secondary" onClick={() => setPending(null)}>Annuler</button></div>
      </div>
    </Modal>}
    {jobDetail && <Modal title="Erreurs de la tâche" subtitle={`${jobDetail.errors?.length ?? 0} photo(s)`} onClose={() => setJobDetail(null)}>
      <ul className="ai-errors">{jobDetail.errors?.map((e) => <li key={e.task_id}><code>{e.photo_key.split("/").pop()}</code> <span className={`ai-pill ai-pill-${stateTone(e.status)}`}>{stateLabel(e.status)}</span><small>{e.error_code} — {e.error} ({e.attempts} tentative(s))</small></li>)}</ul>
    </Modal>}
    {viewer && <AiPhotoViewer photo={viewer} onClose={() => setViewer(null)} onChanged={refresh} />}
    <p className="muted ai-small"><BrainCircuit size={14} /> Résultats non calibrés d’un modèle généraliste : voir le rapport d’évaluation avant toute utilisation sans revue humaine.</p>
  </div>;
}
