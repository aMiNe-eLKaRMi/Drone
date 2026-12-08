import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, ImageOff } from "lucide-react";
import { api } from "../api";
import { placeLabel, partLabel, useSaadaNames } from "../naming";
import { Badge, PageHeader } from "../components";
import { useApp } from "../context";

type Attachment = { id: number; filename: string; content_type: string; file_available?: boolean };
type Anomaly = Record<string, any> & { id: number; source_metadata?: Record<string, any>; evidence_attachments?: Attachment[] };

export function AnomaliesPage() {
  useSaadaNames();
  const { user, version } = useApp();
  const [rows, setRows] = useState<Anomaly[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api<{ items: Anomaly[] }>("/anomalies?page=1&page_size=100")
      .then((data) => { if (active) setRows(data.items || []); })
      .catch((e) => { if (active) setError(e.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [version]);
  const detections = rows.filter((item) => item.source === "simulator_yolo");

  return <div className="saada-page saada-anomalies-page">
    <PageHeader title="Détections et anomalies" description="Les résultats YOLO restent des candidats jusqu’à leur validation humaine." />
    {error && <div className="panel saada-inline-error" role="alert">Impossible de charger les anomalies : {error}</div>}
    {loading ? <div className="panel saada-empty" role="status">Chargement des détections…</div> : detections.length ? <div className="saada-anomaly-list">
      {detections.map((item) => {
        const meta = item.source_metadata || {};
        const attribution = meta.attribution === "common" ? "Partie commune" : meta.apartment_reference ? `Appartement ${placeLabel(meta.apartment_reference)}` : meta.attribution === "presumed_sector" && meta.apartment_candidates?.length ? `Secteur présumé de ${placeLabel(meta.apartment_candidates[0])} · appartement à confirmer` : "Appartement à confirmer";
        const confirmed = item.status === "confirmed" || item.status === "in_progress" || item.status === "resolved";
        const clientGroups = item.apartment_clients || [];
        return <article className="panel saada-anomaly-card" key={item.id}>
          <EvidenceImage attachments={item.evidence_attachments || []} alt={meta.class_name || item.title}/>
          <div className="saada-anomaly-copy">
            <div className="saada-anomaly-head"><div><span className="eyebrow">{confirmed ? "ANOMALIE CONFIRMÉE" : "CANDIDATE À VÉRIFIER"}</span><h2>{meta.class_name || item.title || "Détection YOLO"}</h2></div><Badge value={item.status}>{confirmed ? "Confirmée" : item.status === "to_review" ? "À examiner" : "Candidate"}</Badge></div>
            <p>Score YOLO : <strong>{typeof meta.confidence === "number" ? `${(meta.confidence * 100).toFixed(1)} %` : "non renseigné"}</strong>{meta.bbox && <> · zone {Array.isArray(meta.bbox) ? meta.bbox.join(", ") : JSON.stringify(meta.bbox)}</>}</p>
            <p>{item.building_name || placeLabel(meta.building_ref, "Bâtiment à confirmer")} · {partLabel(meta.facade_ref, "Façade à confirmer")} · {partLabel(meta.floor_ref, "Étage à confirmer")}</p>
            <p><strong>{attribution}</strong>{meta.attribution_reason ? ` · ${meta.attribution_reason}` : ""}</p>
            {user?.role === "admin" && meta.apartment_reference && <p>Clients associés : {clientGroups.length ? clientGroups.flatMap((group: any) => group.clients || []).map((client: any) => client.name).join(", ") || "Aucun client associé" : "Aucun client associé"}</p>}
            <p className="muted">Mission {meta.mission_id || "non renseignée"} · run {meta.run_id || "non renseigné"} · waypoint {meta.waypoint || "non localisé"}</p>
            <Link className="btn btn-secondary" to={`/app/inspections/${item.inspection_id}`}>Voir l’inspection d’origine <ArrowUpRight size={15}/></Link>
          </div>
        </article>;
      })}
    </div> : <div className="panel saada-empty"><strong>Aucune détection YOLO importée</strong><p>Les nouvelles détections apparaîtront après l’import des résultats d’une sortie.</p></div>}
  </div>;
}

function EvidenceImage({ attachments, alt }: { attachments: Attachment[]; alt: string }) {
  const [src, setSrc] = useState("");
  const image = attachments.find((item) => item.content_type?.startsWith("image/") && item.file_available !== false);
  const lost = !image && attachments.some((item) => item.content_type?.startsWith("image/") && item.file_available === false);
  useEffect(() => {
    let active = true; let objectUrl = "";
    if (image) api<Blob>(`/attachments/${image.id}`, { headers: { Accept: "application/octet-stream" } })
      .then((blob) => { objectUrl = URL.createObjectURL(blob); if (active) setSrc(objectUrl); })
      .catch(() => { if (active) setSrc(""); });
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [image?.id]);
  return src ? <img className="saada-anomaly-photo" src={src} alt={`Photo de la détection ${alt}`} loading="lazy"/> : <div className="saada-anomaly-photo saada-no-photo"><ImageOff/><span>{image ? "Chargement de la photo…" : lost ? "Fichier photo indisponible (perdu, non recréé)" : "Photo de détection indisponible"}</span></div>;
}
