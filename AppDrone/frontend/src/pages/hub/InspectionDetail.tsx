import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft, CheckCircle2, ChevronLeft, ChevronRight, CircleHelp, Download, FileText, Film, History,
  ImageIcon, Send, ShieldCheck, TriangleAlert, Wrench, X,
} from "lucide-react";
import { api, post } from "../../api";
import { useApp } from "../../context";
import type { ApartmentRef, BuildingRef, Counts, InspectionSummary, InterventionSummary, Photo } from "../../hub";
import {
  DEFECT_TYPES, PHOTO_STATUS, SOURCE_LABEL, apartmentList, fmtDate, fmtDateTime, fmtSlot, typeLabel, useHubImage,
} from "../../hub";
import { EmptyState, Pill, ProgressBar, Section, Skeleton, Stat, Thumb } from "./ui";
import { InterventionWizard } from "./InterventionWizard";

type Detail = InspectionSummary & {
  counts: Counts;
  photos: Photo[];
  sorties: { index: number; run_id: string | null; video_state: string; video_reason: string; duration_s?: number }[];
  reports: { id: number; version: number; published_at: string | null; format: string }[];
  interventions: InterventionSummary[];
  residence?: string;
  apartment_choices?: ApartmentRef[];
  redirected_from: number | null;
};
type Gallery = "defect" | "no_defect" | "to_review";
const GALLERIES: { key: Gallery; title: string; empty: string; tone: string }[] = [
  { key: "defect", title: "Photographies avec anomalie présumée", empty: "Aucune photographie avec anomalie présumée.", tone: "red" },
  { key: "to_review", title: "À examiner", empty: "Aucune photographie en attente d’examen.", tone: "amber" },
  { key: "no_defect", title: "Photographies sans anomalie présumée", empty: "Aucune photographie sans anomalie présumée.", tone: "green" },
];
const PAGE = 48;

export function InspectionDetail() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { user, toast } = useApp();
  const admin = user?.role === "admin";
  const [data, setData] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [wizard, setWizard] = useState(false);
  const [busy, setBusy] = useState("");
  const [pdf, setPdf] = useState("");
  useEffect(() => () => { if (pdf) URL.revokeObjectURL(pdf); }, [pdf]);

  const load = useCallback(() => {
    api<Detail>(`/hub/inspections/${id}`)
      .then((d) => {
        if (d.redirected_from && String(d.id) !== id) void navigate(`/app/inspections/${d.id}`, { replace: true });
        setData(d);
        setError("");
      })
      .catch((e: Error) => setError(e.message));
  }, [id, navigate]);
  useEffect(load, [load]);

  const byGallery = useMemo(() => {
    const out: Record<Gallery, Photo[]> = { defect: [], no_defect: [], to_review: [] };
    data?.photos.forEach((p) => out[p.effective_status].push(p));
    return out;
  }, [data]);

  if (error) return <div className="hx-page"><div className="hx-alert hx-alert-error" role="alert">{error} <Link to="/app/inspections">Retour aux inspections</Link></div></div>;
  if (!data) return <div className="hx-page"><Skeleton rows={1} height={120} /><Skeleton rows={3} height={180} /></div>;

  function applyPhotos(photos: Photo[], counts?: Counts) {
    setData((d) => {
      if (!d) return d;
      const map = new Map(photos.map((p) => [p.id, p]));
      return { ...d, photos: d.photos.map((p) => map.get(p.id) || p), counts: counts || d.counts,
        validated_count: counts ? counts.validated : d.validated_count };
    });
  }
  async function bulk(decision: "no_defect" | "defect" | "to_review", types: string[] = []) {
    if (!selected.size) return;
    setBusy("bulk");
    try {
      const r = await post<{ photos: Photo[]; counts: Counts; updated: number }>(`/hub/inspections/${data!.id}/photos/bulk`, {
        photo_ids: [...selected], decision, types,
      });
      applyPhotos(r.photos, r.counts);
      setSelected(new Set());
      toast(`${r.updated} photographie(s) mises à jour.`);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy("");
    }
  }
  async function preview() {
    setBusy("pdf");
    try {
      const blob = await api<Blob>(`/hub/inspections/${data!.id}/report/preview`, { headers: { Accept: "application/octet-stream" } });
      setPdf(URL.createObjectURL(blob));
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy("");
    }
  }
  async function publish() {
    setBusy("publish");
    try {
      const r = await post<{ version: number; recipients: number }>(`/hub/inspections/${data!.id}/report/publish`);
      toast(`Rapport V${r.version} publié · ${r.recipients} client(s) notifié(s).`);
      load();
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy("");
    }
  }
  async function downloadReport(reportId: number, version: number) {
    try {
      const blob = await api<Blob>(`/hub/reports/${reportId}/pdf`, { headers: { Accept: "application/octet-stream" } });
      const href = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = href;
      a.download = `${data!.reference}_V${version}.pdf`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(href), 5000);
    } catch (e) {
      toast((e as Error).message, true);
    }
  }

  const c = data.counts;
  const allValidated = c.total > 0 && c.validated === c.total;
  const openIndex = open === null ? -1 : data.photos.findIndex((p) => p.id === open);
  const incomplete = data.coverage.complete === false;
  return (
    <div className="hx-page">
      <Link to="/app/inspections-terrain" className="hx-back" onClick={(e) => { if (!admin) { e.preventDefault(); void navigate("/app/inspections"); } }}>
        <ArrowLeft size={16} /> Inspections
      </Link>
      <header className="hx-hero">
        <div className="hx-hero-text">
          <span className="hx-kicker">{data.reference} · {fmtDate(data.date)}</span>
          <h1>{data.title}</h1>
          <div className="hx-hero-pills">
            <Pill tone={({ no_photos: "neutral", to_validate: "amber", in_progress: "blue", validated: "green", published: "forest" } as Record<string, string>)[data.validation_state]}>{data.validation_label}</Pill>
            {data.report.version && <Pill tone="neutral">Rapport V{data.report.version}{data.report.state === "outdated" ? " · à régénérer" : ""}</Pill>}
            {incomplete && admin && <Pill tone="amber">Mission incomplète</Pill>}
          </div>
        </div>
        {admin && (
          <div className="hx-hero-actions">
            <button className="btn btn-secondary" onClick={preview} disabled={!!busy || !c.total}>
              <FileText size={16} /> {busy === "pdf" ? "Génération…" : "Générer le rapport PDF"}
            </button>
            <button className="btn btn-primary" onClick={publish} disabled={!!busy || !allValidated}
              title={allValidated ? "" : "Toutes les photographies doivent être validées avant publication."}>
              <Send size={16} /> {busy === "publish" ? "Publication…" : data.report.version ? "Publier une nouvelle version" : "Publier le rapport"}
            </button>
            <button className="btn btn-secondary" onClick={() => setWizard(true)} disabled={!c.confirmed_defects}
              title={c.confirmed_defects ? "" : "Confirmez au moins une anomalie pour créer une intervention."}>
              <Wrench size={16} /> Créer une intervention
            </button>
          </div>
        )}
      </header>

      <nav className="hx-anchor-nav" aria-label="Sections de l’inspection">
        {[["infos", "Informations"], ["perimetre", "Périmètre"], ["resultats", "Résultats"], ["galeries", "Photographies"],
          ...(admin ? [["videos", "Vidéos"]] : []), ["rapport", "Rapport PDF"], ...(admin ? [["interventions", "Interventions"]] : [])].map(([key, text]) => (
          <a key={key} href={`#${key}`} onClick={(e) => { e.preventDefault(); document.getElementById(key)?.scrollIntoView({ behavior: "smooth", block: "start" }); }}>{text}</a>
        ))}
      </nav>

      <div className="hx-two-col">
        <Section id="infos" title="Informations générales">
          <dl className="hx-facts">
            {data.residence !== undefined && <div><dt>Résidence</dt><dd>{data.residence || "—"}</dd></div>}
            <div><dt>Référence</dt><dd>{data.reference}</dd></div>
            <div><dt>Date</dt><dd>{fmtDate(data.date)}</dd></div>
            <div><dt>Origine</dt><dd>{data.drone ? `Inspection par drone · ${data.sortie_count} sortie${data.sortie_count > 1 ? "s" : ""}` : "Inspection sur place"}</dd></div>
            <div><dt>Validation</dt><dd>{c.validated} / {c.total} photographies validées</dd></div>
            <div><dt>Rapport</dt><dd>{data.report.version ? `V${data.report.version} publié le ${fmtDateTime(data.report.published_at)}` : "Non publié"}</dd></div>
          </dl>
        </Section>
        <Section id="perimetre" title="Bâtiments et appartements concernés">
          <div className="hx-chip-row" aria-label="Bâtiments">
            {data.buildings.map((b: BuildingRef) => <span key={b.id} className="hx-chip hx-chip-strong">Bâtiment {b.code || b.name}</span>)}
          </div>
          <p className="hx-muted-line">Appartements : {data.apartments.length ? apartmentList(data.apartments) : "aucun appartement identifié avec certitude (photographies de façade)."}</p>
          {admin && data.drone && (
            <div className={`hx-coverage ${incomplete ? "is-warning" : ""}`}>
              <strong>{incomplete ? "Couverture réellement obtenue (mission incomplète)" : "Couverture obtenue"}</strong>
              <span>{data.coverage.photographed_points ?? 0} point(s) photographié(s){data.coverage.planned_points ? ` sur ${data.coverage.planned_points} prévus` : ""}
                {" · "}{data.coverage.photographed_buildings} bâtiment(s) photographié(s){data.coverage.planned_buildings ? ` sur ${data.coverage.planned_buildings}` : ""}</span>
            </div>
          )}
        </Section>
      </div>

      <Section id="resultats" title="Résultats de l’inspection"
        subtitle={admin ? "La classification proposée par le référentiel n’est pas une validation : chaque photographie doit être examinée." : "Résultats validés par l’administrateur pour vos biens."}>
        <div className="hx-stats">
          <Stat label="Photographies" value={c.total} />
          <Stat label="Anomalies présumées" value={c.defect} tone="red" />
          <Stat label="Sans anomalie" value={c.no_defect} tone="green" />
          <Stat label="À examiner" value={c.to_review} tone="amber" />
          <Stat label="Anomalies validées" value={c.confirmed_defects} tone="forest" />
        </div>
        {admin && <ProgressBar value={c.validated} total={c.total} label="Validation des photographies" />}
        <div className="hx-type-bars" aria-label="Répartition par type">
          {DEFECT_TYPES.map((t) => {
            const value = admin ? c.by_type[t.value] : c.confirmed_by_type[t.value];
            const max = Math.max(1, ...DEFECT_TYPES.map((x) => (admin ? c.by_type[x.value] : c.confirmed_by_type[x.value])));
            return (
              <div key={t.value} className="hx-type-bar">
                <span>{t.label}</span>
                <span className="hx-type-track"><span style={{ width: `${(value / max) * 100}%` }} /></span>
                <strong>{value}</strong>
              </div>
            );
          })}
        </div>
      </Section>

      <div id="galeries" className="hx-galleries">
        {admin && selected.size > 0 && (
          <BulkBar count={selected.size} busy={busy === "bulk"} onClear={() => setSelected(new Set())} onApply={bulk} />
        )}
        {GALLERIES.filter((g) => admin || g.key !== "to_review").map((g) => (
          <PhotoGallery key={g.key} title={g.title} tone={g.tone} photos={byGallery[g.key]} empty={g.empty} admin={admin}
            selected={selected} onToggle={(pid) => setSelected((s) => { const n = new Set(s); if (n.has(pid)) n.delete(pid); else n.add(pid); return n; })}
            onSelectMany={(ids, on) => setSelected((s) => { const n = new Set(s); ids.forEach((i) => (on ? n.add(i) : n.delete(i))); return n; })}
            onOpen={setOpen} />
        ))}
      </div>

      {admin && (
        <Section id="videos" title="Vidéos de l’inspection" subtitle="Une vidéo par sortie du drone de cette mission.">
          {data.sorties.length ? (
            <div className="hx-video-grid">
              {data.sorties.map((s) => <SortieVideo key={s.index} inspectionId={data.id} reference={data.reference} sortie={s} />)}
            </div>
          ) : <EmptyState icon={<Film size={24} />} title="Aucune vidéo" text="Cette inspection n’a pas été réalisée par le drone." />}
        </Section>
      )}

      <Section id="rapport" title="Rapport PDF"
        subtitle={admin ? "Généré automatiquement à partir des validations de cette page ; aucune saisie manuelle n’est nécessaire." : "Rapports publiés concernant vos biens."}>
        {admin && !allValidated && c.total > 0 && (
          <div className="hx-alert hx-alert-warning"><TriangleAlert size={16} /> {c.total - c.validated} photographie(s) restent à valider : le rapport généré est provisoire et ne peut pas être publié.</div>
        )}
        {data.report.state === "outdated" && admin && (
          <div className="hx-alert hx-alert-info">Des validations ont changé depuis la version V{data.report.version} : publiez une nouvelle version pour la mettre à jour.</div>
        )}
        {data.reports.length ? (
          <ul className="hx-report-list">
            {data.reports.map((r) => (
              <li key={r.id}>
                <span><FileText size={16} /> <strong>Version {r.version}</strong> · publiée le {fmtDateTime(r.published_at)}{r.format !== "v3" ? " · ancien format" : ""}</span>
                <button className="btn btn-secondary btn-sm" onClick={() => downloadReport(r.id, r.version)}><Download size={15} /> Télécharger</button>
              </li>
            ))}
          </ul>
        ) : <p className="hx-muted-line">Aucun rapport publié pour le moment.</p>}
      </Section>

      {admin && (
        <Section id="interventions" title="Interventions associées"
          action={<button className="btn btn-secondary btn-sm" onClick={() => setWizard(true)} disabled={!c.confirmed_defects}><Wrench size={15} /> Créer une intervention</button>}>
          {data.interventions.length ? (
            <ul className="hx-row-list">
              {data.interventions.map((iv) => (
                <li key={iv.id}>
                  <Link to={`/app/interventions/${iv.id}`}>
                    <span><strong>{iv.reference}</strong> · {iv.title}</span>
                    <span className="hx-row-meta">{fmtSlot(iv.start, iv.end, iv.date)} <Pill tone={iv.late ? "red" : "neutral"}>{iv.late ? "En retard" : iv.status_label}</Pill></span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : <p className="hx-muted-line">Aucune intervention. Confirmez des anomalies puis utilisez « Créer une intervention ».</p>}
        </Section>
      )}

      {openIndex >= 0 && (
        <PhotoViewer
          photo={data.photos[openIndex]}
          admin={admin}
          choices={(data.apartment_choices || []).filter((a) => a.building_id === data.photos[openIndex].building_id)}
          onClose={() => setOpen(null)}
          onPrev={openIndex > 0 ? () => setOpen(data.photos[openIndex - 1].id) : undefined}
          onNext={openIndex < data.photos.length - 1 ? () => setOpen(data.photos[openIndex + 1].id) : undefined}
          onChange={(p, counts) => { applyPhotos([p], counts); if (!counts) load(); }}
        />
      )}
      {pdf && (
        <div className="hx-viewer hx-pdf" role="dialog" aria-modal="true" aria-label="Aperçu du rapport PDF">
          <div className="hx-pdf-head">
            <strong>{allValidated ? "Aperçu du rapport" : "Rapport provisoire — inspection non entièrement validée"}</strong>
            <span className="hx-inline">
              <a className="btn btn-secondary btn-sm" href={pdf} download={`${data.reference}_${allValidated ? "apercu" : "provisoire"}.pdf`}><Download size={15} /> Télécharger</a>
              {allValidated && <button className="btn btn-primary btn-sm" onClick={() => { setPdf(""); void publish(); }} disabled={!!busy}><Send size={15} /> Publier</button>}
              <button className="icon-btn" aria-label="Fermer l’aperçu" onClick={() => setPdf("")}><X size={20} /></button>
            </span>
          </div>
          <iframe title="Aperçu du rapport PDF" src={pdf} />
        </div>
      )}
      {wizard && <InterventionWizard inspectionId={data.id} onClose={() => setWizard(false)} onCreated={(ivId) => navigate(`/app/interventions/${ivId}`)} />}
    </div>
  );
}

function BulkBar({ count, busy, onClear, onApply }: {
  count: number; busy: boolean; onClear: () => void; onApply: (d: "no_defect" | "defect" | "to_review", t?: string[]) => void;
}) {
  const [type, setType] = useState("");
  return (
    <div className="hx-bulkbar" role="region" aria-label="Validation groupée">
      <strong>{count} sélectionnée{count > 1 ? "s" : ""}</strong>
      <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => onApply("no_defect")}><CheckCircle2 size={15} /> Valider : aucune anomalie</button>
      <span className="hx-bulk-defect">
        <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Type d’anomalie pour la sélection">
          <option value="">Type d’anomalie…</option>
          {DEFECT_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
        </select>
        <button className="btn btn-secondary btn-sm" disabled={busy || !type} onClick={() => onApply("defect", [type])}><TriangleAlert size={15} /> Confirmer l’anomalie</button>
      </span>
      <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => onApply("to_review")}><CircleHelp size={15} /> Laisser à examiner</button>
      <button className="icon-btn" aria-label="Annuler la sélection" onClick={onClear}><X size={17} /></button>
    </div>
  );
}

function PhotoGallery({ title, tone, photos, empty, admin, selected, onToggle, onSelectMany, onOpen }: {
  title: string; tone: string; photos: Photo[]; empty: string; admin: boolean; selected: Set<number>;
  onToggle: (id: number) => void; onSelectMany: (ids: number[], on: boolean) => void; onOpen: (id: number) => void;
}) {
  const [limit, setLimit] = useState(PAGE);
  const [only, setOnly] = useState<"all" | "not_validated" | "validated">("all");
  const list = photos.filter((p) => only === "all" || p.validation_status === only);
  const shown = list.slice(0, limit);
  const validated = photos.filter((p) => p.validation_status === "validated").length;
  const allShownSelected = shown.length > 0 && shown.every((p) => selected.has(p.id));
  return (
    <section className={`hx-section hx-gallery hx-gallery-${tone}`} aria-label={title}>
      <header className="hx-section-head">
        <div>
          <h2>{title} <span className="hx-count">{photos.length}</span></h2>
          {admin && <p>{validated} validée{validated > 1 ? "s" : ""} · {photos.length - validated} non validée{photos.length - validated > 1 ? "s" : ""}</p>}
        </div>
        {admin && photos.length > 0 && (
          <div className="hx-section-action hx-gallery-tools">
            <select value={only} onChange={(e) => { setOnly(e.target.value as typeof only); setLimit(PAGE); }} aria-label={`Filtrer ${title}`}>
              <option value="all">Toutes</option>
              <option value="not_validated">Non validées</option>
              <option value="validated">Validées</option>
            </select>
            <button className="btn btn-ghost btn-sm" onClick={() => onSelectMany(shown.map((p) => p.id), !allShownSelected)}>
              {allShownSelected ? "Désélectionner" : "Sélectionner"} les {shown.length} affichées
            </button>
          </div>
        )}
      </header>
      {!list.length ? <p className="hx-muted-line">{photos.length ? "Aucune photographie pour ce filtre." : empty}</p> : (
        <div className="hx-photo-grid">
          {shown.map((p) => (
            <article key={p.id} className={`hx-photo ${selected.has(p.id) ? "is-selected" : ""}`}>
              {admin && (
                <label className="hx-photo-check" title="Sélectionner">
                  <input type="checkbox" checked={selected.has(p.id)} onChange={() => onToggle(p.id)} aria-label={`Sélectionner ${p.business_name}`} />
                </label>
              )}
              <button type="button" className="hx-photo-open" onClick={() => onOpen(p.id)} aria-label={`Agrandir ${p.business_name}`}>
                <Thumb photoId={p.id} alt={p.business_name} />
              </button>
              <div className="hx-photo-body">
                <strong title={p.business_name}>{p.business_name}</strong>
                <span className="hx-photo-loc">{p.location}</span>
                <div className="hx-photo-tags">
                  {p.effective_types.map((t) => <span key={t} className="hx-tag hx-tag-red">{typeLabel(t)}</span>)}
                  {!p.effective_types.length && <span className="hx-tag">{PHOTO_STATUS[p.effective_status]}</span>}
                </div>
                <div className="hx-photo-foot">
                  {admin && <small>{p.final_status ? "Décision administrateur" : SOURCE_LABEL[p.proposed_source || "none"]}</small>}
                  <Pill tone={p.validation_status === "validated" ? "green" : "neutral"}>{p.validation_status === "validated" ? "Validée" : "Non validée"}</Pill>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
      {list.length > limit && (
        <div className="hx-more"><button className="btn btn-secondary" onClick={() => setLimit((l) => l + PAGE * 2)}>Afficher plus ({list.length - limit} restantes)</button></div>
      )}
    </section>
  );
}

function PhotoViewer({ photo, admin, choices, onClose, onPrev, onNext, onChange }: {
  photo: Photo; admin: boolean; choices: ApartmentRef[]; onClose: () => void; onPrev?: () => void; onNext?: () => void;
  onChange: (p: Photo, counts?: Counts) => void;
}) {
  const { toast } = useApp();
  const { url, error } = useHubImage(`/hub/photos/${photo.id}/image`);
  const [types, setTypes] = useState<string[]>(photo.effective_types);
  const [note, setNote] = useState(photo.note || "");
  const [apartment, setApartment] = useState<string>(photo.apartment_id ? String(photo.apartment_id) : "");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<any[] | null>(null);
  useEffect(() => {
    setTypes(photo.effective_status === "defect" ? photo.effective_types : photo.proposed_types || []);
    setNote(photo.note || "");
    setApartment(photo.apartment_id ? String(photo.apartment_id) : "");
    setHistory(null);
  }, [photo]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "TEXTAREA" || (e.target as HTMLElement)?.tagName === "SELECT") return;
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowLeft" && onPrev) onPrev();
      if (e.key === "ArrowRight" && onNext) onNext();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose, onPrev, onNext]);

  async function decide(decision: "defect" | "no_defect" | "to_review") {
    setBusy(true);
    try {
      const r = await post<{ photo: Photo; counts: Counts }>(`/hub/photos/${photo.id}/decision`, { decision, types: decision === "defect" ? types : [], note });
      onChange(r.photo, r.counts);
      toast(decision === "defect" ? "Anomalie confirmée." : decision === "no_defect" ? "Absence d’anomalie confirmée." : "Photographie laissée à examiner.");
      if (onNext && decision !== "to_review") onNext();
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  async function associate() {
    setBusy(true);
    try {
      const r = await post<{ photo: Photo }>(`/hub/photos/${photo.id}/association`, { apartment_id: apartment ? Number(apartment) : null, note });
      onChange(r.photo);
      toast(`Association enregistrée : ${r.photo.business_name}`);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  async function download() {
    const blob = await api<Blob>(`/hub/photos/${photo.id}/image?download=true`, { headers: { Accept: "application/octet-stream" } });
    const href = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = href;
    a.download = photo.business_name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(href), 5000);
  }
  return (
    <div className="hx-viewer" role="dialog" aria-modal="true" aria-label={`Photographie ${photo.business_name}`}>
      <div className="hx-viewer-stage">
        <button className="hx-viewer-close" onClick={onClose} aria-label="Fermer"><X size={22} /></button>
        {onPrev && <button className="hx-viewer-nav is-prev" onClick={onPrev} aria-label="Photographie précédente"><ChevronLeft size={26} /></button>}
        {url ? <img src={url} alt={photo.business_name} /> : error ? <p className="hx-viewer-error">{error}</p> : <div className="hx-viewer-loading" />}
        {onNext && <button className="hx-viewer-nav is-next" onClick={onNext} aria-label="Photographie suivante"><ChevronRight size={26} /></button>}
      </div>
      <aside className="hx-viewer-panel">
        <div>
          <span className="hx-kicker">Sortie {photo.sortie_index}</span>
          <h2>{photo.business_name}</h2>
          <p className="hx-muted-line">{photo.location}</p>
        </div>
        <dl className="hx-facts hx-facts-compact">
          {admin && <div><dt>Proposition du référentiel</dt><dd>{PHOTO_STATUS[photo.proposed_status || "to_review"]}{photo.proposed_types?.length ? ` · ${photo.proposed_types.map(typeLabel).join(", ")}` : ""}<small>{photo.proposed_reason}</small></dd></div>}
          <div><dt>Classification finale</dt><dd>{photo.validation_status === "validated" ? `${PHOTO_STATUS[photo.effective_status]}${photo.effective_types.length ? ` · ${photo.effective_types.map(typeLabel).join(", ")}` : ""}` : "Non décidée"}</dd></div>
          <div><dt>Validation</dt><dd>{photo.validation_status === "validated" ? `Validée par ${photo.validated_by || "—"} le ${fmtDateTime(photo.validated_at)}` : "Non validée"}</dd></div>
          {admin && photo.original_filename && <div><dt>Fichier technique</dt><dd className="hx-mono">{photo.original_filename}</dd></div>}
        </dl>
        {admin && (
          <>
            <fieldset className="hx-fieldset">
              <legend>Type(s) d’anomalie</legend>
              <div className="hx-type-checks">
                {DEFECT_TYPES.map((t) => (
                  <label key={t.value} className={types.includes(t.value) ? "is-on" : ""}>
                    <input type="checkbox" checked={types.includes(t.value)}
                      onChange={() => setTypes((x) => (x.includes(t.value) ? x.filter((v) => v !== t.value) : [...x, t.value]))} />
                    {t.label}
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="hx-field">
              <span>Commentaire (facultatif)</span>
              <textarea rows={2} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
            </label>
            <div className="hx-decision">
              <button className="btn btn-danger" disabled={busy || !types.length} onClick={() => decide("defect")}>
                <TriangleAlert size={16} /> {photo.proposed_status === "defect" ? "Confirmer l’anomalie" : "Déclarer une anomalie"}
              </button>
              <button className="btn btn-primary" disabled={busy} onClick={() => decide("no_defect")}>
                <ShieldCheck size={16} /> {photo.effective_status === "defect" ? "Rejeter l’anomalie" : "Confirmer : aucune anomalie"}
              </button>
              <button className="btn btn-ghost" disabled={busy} onClick={() => decide("to_review")}><CircleHelp size={16} /> Laisser à examiner</button>
            </div>
            <fieldset className="hx-fieldset">
              <legend>Appartement associé</legend>
              <p className="hx-help">{photo.association_status === "certain" ? "Association certaine (attribution exclusive)." : photo.association_status === "corrected" ? "Association corrigée par un administrateur." : "Association incertaine : nom de façade utilisé."}
                {photo.apartment_candidates?.length ? ` Candidats : ${photo.apartment_candidates.map((r) => r.split("-").slice(-2).join("-")).join(", ")}.` : ""}</p>
              <div className="hx-inline">
                <select value={apartment} onChange={(e) => setApartment(e.target.value)} aria-label="Appartement associé">
                  <option value="">Aucun (façade)</option>
                  {choices.map((a) => <option key={a.id} value={a.id}>{a.building_code} · {a.code} · {a.floor === 0 ? "RDC" : `étage ${a.floor}`}</option>)}
                </select>
                <button className="btn btn-secondary btn-sm" disabled={busy || apartment === (photo.apartment_id ? String(photo.apartment_id) : "")} onClick={associate}>Enregistrer</button>
              </div>
            </fieldset>
            <div className="hx-viewer-foot">
              <button className="btn btn-ghost btn-sm" onClick={download}><Download size={15} /> Télécharger</button>
              <button className="btn btn-ghost btn-sm" onClick={() => api<any[]>(`/hub/photos/${photo.id}/history`).then(setHistory)}><History size={15} /> Historique</button>
            </div>
            {history && (
              <ol className="hx-history">
                {!history.length && <li>Aucune décision enregistrée.</li>}
                {history.map((h) => (
                  <li key={h.id}><strong>{HISTORY_LABEL[h.action] || h.action}</strong> · {h.actor} · {fmtDateTime(h.at)}
                    <small>Avant : {h.previous.final_status ? PHOTO_STATUS[h.previous.final_status] : "proposition"}{h.previous.final_types?.length ? ` (${h.previous.final_types.map(typeLabel).join(", ")})` : ""} · {h.previous.business_name}</small></li>
                ))}
              </ol>
            )}
          </>
        )}
        {!admin && <button className="btn btn-secondary" onClick={download}><Download size={15} /> Télécharger</button>}
      </aside>
    </div>
  );
}
const HISTORY_LABEL: Record<string, string> = {
  anomaly_confirmed: "Anomalie confirmée", anomaly_declared: "Anomalie déclarée", anomaly_rejected: "Anomalie rejetée",
  no_defect_confirmed: "Absence d’anomalie confirmée", left_to_review: "Laissée à examiner", association_corrected: "Association corrigée",
};

function SortieVideo({ inspectionId, reference, sortie }: {
  inspectionId: number; reference: string; sortie: Detail["sorties"][number];
}) {
  const [src, setSrc] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => () => { if (src) URL.revokeObjectURL(src); }, [src]);
  const url = `/hub/inspections/${inspectionId}/sorties/${sortie.index}/video`;
  async function fetchBlob(download: boolean) {
    setLoading(true);
    setError("");
    try {
      const blob = await api<Blob>(url + (download ? "?download=true" : ""), { headers: { Accept: "application/octet-stream" } });
      const href = URL.createObjectURL(blob);
      if (download) {
        const a = document.createElement("a");
        a.href = href;
        a.download = `${reference}_sortie_${sortie.index}.mp4`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(href), 5000);
      } else setSrc(href);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }
  const available = sortie.video_state === "available";
  return (
    <article className="hx-video" data-testid="sortie-video" data-state={sortie.video_state}>
      <header>
        <strong><Film size={16} /> Vidéo — Sortie {sortie.index}</strong>
        <small>{available ? `${sortie.duration_s ? `${Math.round(sortie.duration_s)} s · ` : ""}disponible` : sortie.video_reason || "indisponible"}</small>
      </header>
      {src ? (
        <video src={src} controls playsInline preload="metadata" aria-label={`Vidéo de la sortie ${sortie.index}`}
          onError={(e) => setError(e.currentTarget.error?.code === 4 ? "Le navigateur refuse ce fichier vidéo." : "Lecture de la vidéo impossible.")} />
      ) : (
        <div className="hx-video-placeholder"><ImageIcon size={22} /> {available ? "Vidéo prête à être chargée" : "Aucune vidéo pour cette sortie"}</div>
      )}
      {available && (
        <div className="hx-inline">
          {!src && <button className="btn btn-secondary btn-sm" onClick={() => fetchBlob(false)} disabled={loading}>{loading ? "Chargement…" : "Lire la vidéo"}</button>}
          <button className="btn btn-ghost btn-sm" onClick={() => fetchBlob(true)} disabled={loading}><Download size={15} /> Télécharger</button>
        </div>
      )}
      {error && <p className="hx-alert hx-alert-error" role="alert">{error}</p>}
    </article>
  );
}
