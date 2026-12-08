import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { Check, Eye, EyeOff, Minus, Plus, RotateCcw, Square, X } from "lucide-react";
import { api, post } from "../api";
import {
  boxFromDrag, boxStyle, CLASS_COLOR, CLASS_LABEL, DEFECT_CLASSES, MODE_LABEL, photoTitle, reviewLabel,
  stateLabel, stateTone, uncertaintyLabel, type AiPhoto, type AnalysisMode, type AnalysisResult, type BBox,
  type DefectClass, type Finding, MATCH_LABEL, type ReferenceMatch,
} from "../ai";
import { useAuthImage } from "../useAuthImage";

/** Boxes drawn over the original photo (never burnt into the image). */
export function Annotations({ findings, visible, activeId }: { findings: Finding[]; visible: boolean; activeId?: number | null }) {
  if (!visible) return null;
  return <>{findings.filter((f) => f.bbox && f.review_status !== "rejected").map((f) => (
    <span key={f.id} className={`ai-box ${activeId === f.id ? "ai-box-active" : ""}`} data-testid="ai-box"
      style={{ ...boxStyle(f.bbox as BBox), borderColor: CLASS_COLOR[f.class_name], color: CLASS_COLOR[f.class_name] }}>
      <em style={{ background: CLASS_COLOR[f.class_name] }}>{CLASS_LABEL[f.class_name]}</em>
    </span>))}</>;
}

type Draw = { findingId: number | "new"; start?: { x: number; y: number }; box?: BBox };

function ReferencePanel({ match }: { match: ReferenceMatch }) {
  const ok = match.match_status === "matched";
  const image = useAuthImage(match.point_id && match.reference_image ? `/ai/reference/image?point_id=${encodeURIComponent(match.point_id)}` : null);
  return <section className="ai-reference" aria-label="Correspondance avec la référence">
    <h3>Correspondance de référence (simulation)</h3>
    <p className={`ai-pill ai-pill-${ok ? "success" : "warning"}`}>{MATCH_LABEL[match.match_status] ?? match.match_status}</p>
    <dl className="ai-meta">
      <dt>Point permanent</dt><dd>{match.point_id ?? "non identifié"}</dd>
      {match.position_error_m != null && <><dt>Écart de position</dt><dd>{match.position_error_m.toFixed(2)} m</dd></>}
      {match.orientation_error_deg != null && <><dt>Écart d’orientation</dt><dd>{match.orientation_error_deg.toFixed(1)}°</dd></>}
      {match.view_similarity != null && <><dt>Similarité de vue</dt><dd>{match.view_similarity.toFixed(2)} (contrôle du cadrage uniquement)</dd></>}
      {match.reference_mission_id && <><dt>Mission de référence</dt><dd>{match.reference_mission_id.slice(0, 8)} · {match.reference_run_id}</dd></>}
      <dt>Source</dt><dd>{match.reference_analysis_source === "human_review"
        ? "Référence préannotée de simulation (classe retenue après vérification humaine du propriétaire ; nature physique non confirmée) — ni YOLO, ni IA en temps réel"
        : "Référence préannotée de simulation (examen visuel Claude) — ni YOLO, ni IA en temps réel"}</dd>
    </dl>
    {match.reason_fr && <p className="muted ai-small">{match.reason_fr}</p>}
    {match.point_id && match.reference_image && (image.url
      ? <figure className="ai-reference-figure"><img src={image.url} alt={`Photo de référence du point ${match.point_id}`} /><figcaption>Photo de référence</figcaption></figure>
      : image.error ? <p className="muted ai-small">Photo de référence indisponible.</p> : null)}
  </section>;
}

export function AiPhotoViewer({ photo, onClose, onChanged }: { photo: AiPhoto; onClose: () => void; onChanged: () => void }) {
  const image = useAuthImage(`/ai/photos/image?key=${encodeURIComponent(photo.key)}`);
  const [data, setData] = useState<{ current: AnalysisResult | null; task: { status: string; error: string } | null } | null>(null);
  const [error, setError] = useState(""), [busy, setBusy] = useState(false), [notice, setNotice] = useState("");
  const [show, setShow] = useState(true), [zoom, setZoom] = useState(1), [active, setActive] = useState<number | null>(null);
  const [draw, setDraw] = useState<Draw | null>(null), [mode, setMode] = useState<AnalysisMode>("detailed");
  const [manual, setManual] = useState<{ class_name: DefectClass; description_fr: string } | null>(null);
  const stage = useRef<HTMLDivElement>(null);

  const load = () => api(`/ai/results?key=${encodeURIComponent(photo.key)}`).then(setData).catch((e) => setError(e.message));
  useEffect(() => { load(); }, [photo.key]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const close = (e: KeyboardEvent) => { if (e.key === "Escape") (draw ? setDraw(null) : onClose()); };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [draw, onClose]);

  const act = async (fn: () => Promise<unknown>, done: string) => {
    setBusy(true); setError(""); setNotice("");
    try { await fn(); setNotice(done); await load(); onChanged(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  const review = (f: Finding, body: Record<string, unknown>, done: string) => act(() => post(`/ai/findings/${f.id}/review`, body), done);

  const point = (e: ReactPointerEvent) => {
    const r = stage.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top, w: r.width, h: r.height };
  };
  const onDown = (e: ReactPointerEvent) => { if (!draw) return; const p = point(e); setDraw({ ...draw, start: p, box: undefined }); };
  const onMove = (e: ReactPointerEvent) => {
    if (!draw?.start) return; const p = point(e);
    setDraw({ ...draw, box: boxFromDrag(draw.start, p, p.w, p.h) ?? undefined });
  };
  const onUp = () => {
    if (!draw?.box) return;
    const box = draw.box;
    if (draw.findingId === "new") { setDraw({ findingId: "new", box }); return; }
    const f = data?.current?.findings.find((x) => x.id === draw.findingId);
    setDraw(null);
    if (f) review(f, { decision: f.review_status === "confirmed" ? "confirm" : "reset", bbox: box }, "Zone corrigée.");
  };

  const result = data?.current;
  const proposeRevisit = async (f: Finding) => {
    setBusy(true); setError("");
    try {
      const proposal = await api(`/ai/findings/${f.id}/revisit-proposal`);
      if (!window.confirm(`${proposal.explanation}\n\n${proposal.notice}\n\nPlanifier cette revisite ?`)) return;
      const planned = await post("/saada/missions/plan", { scope: proposal.scope, target_references: proposal.target_references });
      setNotice(`Revisite planifiée (mission ${String(planned.mission_id).slice(0, 8)}) : à lancer depuis la page Résidence après vérification.`);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };

  return <div className="ai-viewer" role="dialog" aria-modal="true" aria-label={`Analyse de la photo ${photo.name}`}>
    <header className="ai-viewer-bar">
      <div><strong>{photoTitle(photo)}</strong><small>{photo.name} · logement : à confirmer</small></div>
      <div className="ai-viewer-tools">
        <button className="icon-btn" onClick={() => setShow(!show)} aria-pressed={show} title={show ? "Masquer les annotations" : "Afficher les annotations"}>{show ? <Eye size={18} /> : <EyeOff size={18} />}</button>
        <button className="icon-btn" onClick={() => setZoom(Math.max(1, zoom - .5))} disabled={zoom <= 1} aria-label="Dézoomer"><Minus size={18} /></button>
        <span className="ai-zoom" aria-live="polite">{Math.round(zoom * 100)} %</span>
        <button className="icon-btn" onClick={() => setZoom(Math.min(4, zoom + .5))} disabled={zoom >= 4} aria-label="Zoomer"><Plus size={18} /></button>
        <button className="icon-btn" onClick={onClose} aria-label="Fermer"><X size={20} /></button>
      </div>
    </header>
    <div className="ai-viewer-body">
      <div className="ai-viewer-scroll">
        <div ref={stage} className={`ai-stage ${draw ? "ai-stage-draw" : ""}`} style={{ width: `${zoom * 100}%` }}
          onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp}>
          {image.url ? <img src={image.url} alt={`Photo ${photo.name}`} draggable={false} /> :
            image.error ? <p className="saada-inline-error" role="alert">{image.error}</p> : <div className="ai-skeleton" role="status">Chargement de la photo…</div>}
          {result && <Annotations findings={result.findings} visible={show} activeId={active} />}
          {draw?.box && <span className="ai-box ai-box-draft" style={boxStyle(draw.box)} />}
        </div>
        {draw && <p className="ai-draw-hint" role="status">Tracez la zone sur la photo (Échap pour annuler).</p>}
      </div>
      <aside className="ai-panel">
        {error && <p className="saada-inline-error" role="alert">{error}</p>}
        {notice && <p className="ai-notice" role="status">{notice}</p>}
        {!data ? <div className="ai-skeleton ai-skeleton-text" role="status">Chargement de l’analyse…</div> : !result ? <>
          <p className={`ai-pill ai-pill-${stateTone(photo.analysis_state)}`}>{stateLabel(photo.analysis_state)}</p>
          {data.task?.error && <p className="saada-inline-error">{data.task.error}</p>}
          <p className="muted">Cette photo n’a pas encore de résultat d’analyse.</p>
        </> : <>
          <div className="ai-result-head">
            <span className={`ai-pill ai-pill-${stateTone(result.status)}`}>{stateLabel(result.status)}</span>
            <small>{result.provider === "reference" ? `référence · ${result.model}` : `${result.model} · ${result.mode} · prompt ${result.prompt_version}`}</small>
          </div>
          {result.summary_fr && <p>{result.summary_fr}</p>}
          <dl className="ai-meta">
            <dt>Qualité</dt><dd>{result.image_quality.level ?? "?"}{result.image_quality.issues?.length ? ` (${result.image_quality.issues.join(", ")})` : ""}</dd>
            <dt>Incertitude</dt><dd>{uncertaintyLabel(result.overall_uncertainty)} ({result.provider === "reference" ? "certitude de l’annotation de référence" : "déclarée par le modèle"})</dd>
            <dt>Analyse</dt><dd>{new Date(result.analyzed_at).toLocaleString("fr-FR")} · {result.requests_count} requête(s) · {(result.processing_ms / 1000).toFixed(1)} s</dd>
          </dl>
          {result.reference_match && <ReferencePanel match={result.reference_match} />}
          <p className="ai-disclaimer">{result.disclaimer}</p>
          <h3>Constats ({result.findings.length})</h3>
          {!result.findings.length && <p className="muted">Aucun défaut visible signalé.</p>}
          <ul className="ai-findings">{result.findings.map((f) => <li key={f.id} className={`ai-finding ai-finding-${f.review_status}`}
            onMouseEnter={() => setActive(f.id)} onMouseLeave={() => setActive(null)}>
            <div className="ai-finding-head">
              <i style={{ background: CLASS_COLOR[f.class_name] }} aria-hidden="true" />
              <select aria-label="Classe du constat" value={f.class_name} disabled={busy || !!f.anomaly_id}
                onChange={(e) => review(f, { decision: f.review_status === "confirmed" ? "confirm" : "reset", class_name: e.target.value }, "Classe modifiée.")}>
                {DEFECT_CLASSES.map((c) => <option key={c} value={c}>{CLASS_LABEL[c]}</option>)}
              </select>
              <span className={`ai-pill ai-pill-${f.review_status === "confirmed" ? "success" : f.review_status === "rejected" ? "neutral" : "warning"}`}>{reviewLabel(f.review_status)}</span>
            </div>
            <p>{f.description_fr}</p>
            <small>{f.visual_location_fr}{f.bbox ? "" : " · zone non délimitée"} · incertitude {uncertaintyLabel(f.uncertainty)}{f.origin === "manual" ? " · ajouté manuellement" : ""}{f.original_class_name ? ` · classe du modèle : ${CLASS_LABEL[f.original_class_name as DefectClass] ?? f.original_class_name}` : ""}</small>
            {f.visual_cues.length > 0 && <small>Indices : {f.visual_cues.join(" ; ")}</small>}
            <div className="ai-finding-actions">
              {f.review_status !== "confirmed" && <button className="btn btn-primary btn-sm" disabled={busy} onClick={() => review(f, { decision: "confirm" }, "Anomalie confirmée et enregistrée.")}><Check size={15} /> Confirmer</button>}
              {f.review_status !== "rejected" && !f.anomaly_id && <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => review(f, { decision: "reject" }, "Constat écarté.")}><X size={15} /> Écarter</button>}
              {!f.anomaly_id && <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => setDraw({ findingId: f.id })}><Square size={15} /> Corriger la zone</button>}
              {f.review_status === "rejected" && <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => review(f, { decision: "reset" }, "Constat remis à examiner.")}><RotateCcw size={15} /> Rétablir</button>}
              {f.anomaly_id && <a className="btn btn-secondary btn-sm" href="/app/anomalies">Voir l’anomalie</a>}
              {f.review_status === "confirmed" && <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => proposeRevisit(f)}>Proposer une revisite</button>}
            </div>
          </li>)}</ul>
          {manual ? <form className="ai-manual" onSubmit={(e) => { e.preventDefault(); const box = draw?.findingId === "new" ? draw.box : undefined;
            act(() => post(`/ai/results/${result.id}/findings`, { ...manual, bbox: box ?? null }), "Anomalie ajoutée (à confirmer).").then(() => { setManual(null); setDraw(null); }); }}>
            <label>Classe<select value={manual.class_name} onChange={(e) => setManual({ ...manual, class_name: e.target.value as DefectClass })}>{DEFECT_CLASSES.map((c) => <option key={c} value={c}>{CLASS_LABEL[c]}</option>)}</select></label>
            <label>Description<textarea required minLength={3} maxLength={600} value={manual.description_fr} onChange={(e) => setManual({ ...manual, description_fr: e.target.value })} /></label>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setDraw({ findingId: "new" })}><Square size={15} /> {draw?.findingId === "new" && draw.box ? "Zone tracée ✓" : "Tracer la zone (facultatif)"}</button>
            <div className="ai-finding-actions"><button type="submit" className="btn btn-primary btn-sm" disabled={busy}>Ajouter</button><button type="button" className="btn btn-secondary btn-sm" onClick={() => { setManual(null); setDraw(null); }}>Annuler</button></div>
          </form> : <button className="btn btn-secondary btn-sm" onClick={() => setManual({ class_name: "crack", description_fr: "" })}><Plus size={15} /> Ajouter une anomalie manuellement</button>}
        </>}
        <div className="ai-reanalyze">
          <label>Mode<select value={mode} onChange={(e) => setMode(e.target.value as AnalysisMode)}>{(Object.keys(MODE_LABEL) as AnalysisMode[]).map((m) => <option key={m} value={m}>{MODE_LABEL[m]}</option>)}</select></label>
          <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => act(() => post("/ai/jobs", { photo_keys: [photo.key], mode, force: !!result }), "Analyse ajoutée à la file d’attente.")}>{result ? "Réanalyser" : "Analyser"}</button>
        </div>
      </aside>
    </div>
  </div>;
}
