import { type ReactNode, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { placeLabel, partLabel } from "../naming";

// ISS-39: read-only gallery of a campaign whose runs were erased, served from
// DataSum. Pages of 60 are loaded on demand; thumbnails are fetched only once
// visible; full images are fetched only when a photo is opened. Nothing that
// cannot be proven from the archived metadata is shown as known.
const PAGE = 60;

type ArchivedPhoto = {
  name: string; building_ref: string | null; building_label: string | null; facade_ref: string | null;
  floor_ref: string | null; point_sample: string | null; apartment_association: string;
  apartment_candidates: string[]; source_run: string | null; request_id: string | null; image_sha256: string | null;
  pose_error_m: number | null; validation: string | null; checkpoint_history: string | null;
  anomalies_same_run: any[]; anomalies_other_runs: any[];
};
type Archive = { available: boolean; total: number; mission_total: number; items: ArchivedPhoto[]; notice: string;
  buildings: { reference: string; label: string | null }[] };

const position = (sample: string | null) => sample != null && !Number.isNaN(Number(sample)) ? `${Math.round(Number(sample) * 100)} % de la façade` : "position inconnue";
const anomalyStatus: Record<string, string> = { to_review: "à revoir", confirmed: "confirmée", rejected: "écartée" };

function ArchivedThumbnail({ missionId, name }: { missionId: string; name: string }) {
  const [src, setSrc] = useState(""), [failed, setFailed] = useState(false), [visible, setVisible] = useState(false);
  const holder = useRef<HTMLSpanElement | null>(null);
  useEffect(() => {
    const node = holder.current; if (!node || visible) return;
    if (typeof IntersectionObserver === "undefined") { setVisible(true); return; }
    const observer = new IntersectionObserver(entries => { if (entries.some(e => e.isIntersecting)) { setVisible(true); observer.disconnect(); } }, { rootMargin: "200px" });
    observer.observe(node); return () => observer.disconnect();
  }, [visible]);
  useEffect(() => {
    if (!visible) return; let active = true; let url = "";
    api<Blob>(`/saada/missions/${missionId}/archive/frames/${encodeURIComponent(name)}?thumbnail=true`, { headers: { Accept: "application/octet-stream" } })
      .then(blob => { url = URL.createObjectURL(blob); if (active) setSrc(url); }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; if (url) URL.revokeObjectURL(url); };
  }, [missionId, name, visible]);
  return src ? <img src={src} alt={`Photo archivée ${name}`} loading="lazy" />
    : failed ? <span className="saada-thumb-placeholder" role="img" aria-label="Photo archivée indisponible">Photo indisponible</span>
      : <span ref={holder} className="saada-thumb-placeholder" aria-label="Chargement de la photo archivée">Photo</span>;
}

export function ArchivedGallery({ missionId, fallback }: { missionId: string; fallback?: ReactNode }) {
  const [archive, setArchive] = useState<Archive | null>(null), [error, setError] = useState(""), [loading, setLoading] = useState(false);
  const [building, setBuilding] = useState(""), [selected, setSelected] = useState<ArchivedPhoto | null>(null), [fullUrl, setFullUrl] = useState(""), [fullError, setFullError] = useState("");
  const load = (offset: number, filter: string) => {
    setLoading(true); setError("");
    api<Archive>(`/saada/missions/${missionId}/archive?offset=${offset}&limit=${PAGE}${filter ? `&building=${encodeURIComponent(filter)}` : ""}`)
      .then(page => setArchive(previous => offset && previous ? { ...page, items: [...previous.items, ...page.items] } : page))
      .catch(e => setError(e.message)).finally(() => setLoading(false));
  };
  useEffect(() => { setArchive(null); load(0, building); }, [missionId, building]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!selected) return; let active = true; let url = ""; setFullError("");
    api<Blob>(`/saada/missions/${missionId}/archive/frames/${encodeURIComponent(selected.name)}`, { headers: { Accept: "application/octet-stream" } })
      .then(blob => { url = URL.createObjectURL(blob); if (active) setFullUrl(url); }).catch(e => { if (active) setFullError(e.message); });
    return () => { active = false; if (url) URL.revokeObjectURL(url); setFullUrl(""); };
  }, [missionId, selected]);
  useEffect(() => { if (!selected) return; const close = (e: KeyboardEvent) => { if (e.key === "Escape") setSelected(null); }; window.addEventListener("keydown", close); return () => window.removeEventListener("keydown", close); }, [selected]);
  if (error) return <>{fallback}<p className="saada-inline-error" role="alert">Galerie archivée indisponible : {error}</p></>;
  if (!archive) return <p className="muted" role="status">Recherche des photos archivées de cette campagne…</p>;
  if (!archive.available) return <>{fallback}</>;
  const items = archive.items;
  return <section className="saada-archive" aria-labelledby="archive-title" data-testid="archived-gallery">
    <h3 id="archive-title">Photos archivées de la campagne <span className="saada-archive-badge">Lecture seule · DataSum</span></h3>
    <p className="muted">{archive.notice}</p>
    <div className="saada-gallery-filters"><label>Bâtiment<select value={building} onChange={e => setBuilding(e.target.value)}><option value="">Tous</option>{archive.buildings.map(b => <option key={b.reference} value={b.reference}>{b.label || placeLabel(b.reference)}</option>)}</select></label></div>
    <div className="saada-gallery">{items.map(photo => <button className="saada-photo-card" key={photo.name} data-capture-name={photo.name} data-archived="true" onClick={() => setSelected(photo)}>
      <ArchivedThumbnail missionId={missionId} name={photo.name} />
      <span><strong>{photo.building_label || placeLabel(photo.building_ref, "Bâtiment inconnu")}</strong>
        <small>{partLabel(photo.floor_ref, "étage inconnu")} · façade {photo.facade_ref?.split("-").pop() || "inconnue"} · {position(photo.point_sample)}</small>
        <small>Logement : à confirmer · {photo.anomalies_same_run.length ? `${photo.anomalies_same_run.length} anomalie(s) de ce run` : "aucune anomalie rattachée"}</small></span>
    </button>)}</div>
    {archive.total > items.length && <p className="saada-gallery-more"><span className="muted">{items.length} / {archive.total} captures affichées</span> <button type="button" className="btn btn-secondary" disabled={loading} onClick={() => load(items.length, building)}>{loading ? "Chargement…" : `Afficher ${Math.min(PAGE, archive.total - items.length)} de plus`}</button></p>}
    {!items.length && <p className="muted">Aucune photo archivée pour ce bâtiment.</p>}
    {selected && <div className="saada-lightbox" role="dialog" aria-modal="true" aria-label="Détail de la capture" onClick={() => setSelected(null)}>
      <button className="saada-lightbox-close" onClick={() => setSelected(null)} aria-label="Fermer">×</button>
      {fullUrl ? <img src={fullUrl} alt={`Photo archivée ${selected.name}`} onClick={e => e.stopPropagation()} /> : fullError ? <p className="saada-inline-error" role="alert">{fullError}</p> : <p role="status">Chargement de la photo…</p>}
      <aside onClick={e => e.stopPropagation()}><h2>{selected.building_label || placeLabel(selected.building_ref, "Bâtiment inconnu")}</h2>
        <p className="saada-archive-badge">Photo archivée — lecture seule</p>
        <dl className="saada-archive-meta">
          <dt>Étage</dt><dd>{partLabel(selected.floor_ref, "inconnu")}</dd>
          <dt>Façade</dt><dd>{selected.facade_ref || "inconnue"}</dd>
          <dt>Point d’inspection</dt><dd>{position(selected.point_sample)} (échantillon {selected.point_sample ?? "?"})</dd>
          <dt>Logement</dt><dd>À confirmer. Dans le champ prévu : {selected.apartment_candidates.map(r => placeLabel(r)).join(", ") || "aucun candidat enregistré"}</dd>
          <dt>Run d’origine</dt><dd><code>{selected.source_run || "inconnu"}</code> (dossier effacé le 29 nov.)</dd>
          <dt>Écart de pose</dt><dd>{selected.pose_error_m != null ? `${selected.pose_error_m.toFixed(3)} m` : "inconnu"}</dd>
          <dt>Empreinte</dt><dd><code>{selected.image_sha256?.slice(0, 16) || "absente"}…</code> vérifiée avant affichage</dd>
          {selected.checkpoint_history && <><dt>Historique</dt><dd>{selected.checkpoint_history}</dd></>}
        </dl>
        <h3>Anomalies</h3>
        {selected.anomalies_same_run.length ? selected.anomalies_same_run.map(a => <p key={a.anomaly_id}><a href={`/app/inspections/${a.inspection_id}`}>{a.class_name || "Classe inconnue"}</a> · {anomalyStatus[a.status] || a.status}</p>) : <p>Aucune anomalie rattachée à cette photo (même run et même point).</p>}
        {selected.anomalies_other_runs.length > 0 && <p className="muted">{selected.anomalies_other_runs.length} détection(s) sur ce point lors d’un autre run ; la photo correspondante n’a pas été conservée.</p>}
      </aside>
    </div>}
  </section>;
}
