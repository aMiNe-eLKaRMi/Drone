import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft, CheckCircle2, ChevronLeft, ChevronRight, CircleHelp, Download, FileText, Film, History,
  ImageIcon, RotateCcw, Send, ShieldCheck, TriangleAlert, Wrench, X,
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
  reports: { id: number; version: number; status: "generated" | "published"; generated_at: string | null; published_at: string | null; format: string }[];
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
type BulkRequest = { ids: number[]; gallery: Gallery; decision: "defect" | "no_defect"; types: string[]; keepTypes: boolean; label: string };
const STATE_TONE: Record<string, string> = { no_photos: "neutral", to_validate: "amber", in_progress: "blue", ready: "blue", validated: "green", published: "forest" };

/** Photos whose stored decision would actually change (the server skips the others). */
export function changesFor(photos: Photo[], req: Pick<BulkRequest, "decision" | "types" | "keepTypes">): Photo[] {
  return photos.filter((p) => {
    if (p.validation_status !== "validated" || p.final_status !== req.decision) return true;
    if (req.decision !== "defect") return false;
    const wanted = [...(req.keepTypes ? p.effective_types : req.types)].sort((a, b) => a.localeCompare(b)).join(",");
    return [...(p.final_types || [])].sort((a, b) => a.localeCompare(b)).join(",") !== wanted;
  });
}

export function InspectionDetail() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { user, toast } = useApp();
  const admin = user?.role === "admin";
  const [data, setData] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const [selected, setSelected] = useState<Record<Gallery, Set<number>>>({ defect: new Set(), no_defect: new Set(), to_review: new Set() });
  const [pending, setPending] = useState<BulkRequest | null>(null);
  const [confirmValidate, setConfirmValidate] = useState(false);
  const [validateError, setValidateError] = useState("");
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
  async function runBulk(req: BulkRequest) {
    setBusy("bulk");
    try {
      const r = await post<{ photos: Photo[]; counts: Counts; updated: number; unchanged: number }>(`/hub/inspections/${data!.id}/photos/bulk`, {
        photo_ids: req.ids, decision: req.decision, types: req.keepTypes ? [] : req.types, keep_types: req.keepTypes, gallery: req.gallery,
      });
      setPending(null);
      setSelected((s) => ({ ...s, [req.gallery]: new Set() }));
      toast(`${r.updated} photographie(s) validée(s)${r.unchanged ? ` · ${r.unchanged} déjà à jour` : ""}.`);
      load();
    } catch (e) {
      toast((e as Error).message, true);
      setPending(null);
      load();
    } finally {
      setBusy("");
    }
  }
  async function validateInspection() {
    setBusy("validate");
    setValidateError("");
    try {
      const r = await post<{ created: boolean; report: { version: number } }>(`/hub/inspections/${data!.id}/validate`);
      setConfirmValidate(false);
      toast(r.created ? `Inspection validée · rapport V${r.report.version} généré et enregistré.` : `Inspection déjà validée · rapport V${r.report.version} inchangé.`);
      load();
    } catch (e) {
      setValidateError((e as Error).message);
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
      const r = data!.report.id && data!.report.state === "generated"
        ? await post<{ version: number; recipients: number }>(`/hub/reports/${data!.report.id}/publish`)
        : await post<{ version: number; recipients: number }>(`/hub/inspections/${data!.id}/report/publish`);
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
  const canValidate = allValidated && (data.validation_state === "ready" || data.report.state === "outdated");
  // An intervention is planned from a validated inspection with confirmed anomalies.
  const validated = ["validated", "published"].includes(data.validation_state);
  const canIntervene = validated && c.confirmed_defects > 0;
  const interveneHint = !validated ? "Validez d’abord l’inspection pour créer une intervention." : "Aucune anomalie confirmée dans cette inspection.";
  const canPublish = data.report.state === "generated";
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
            <Pill tone={STATE_TONE[data.validation_state]}>{data.validation_label}</Pill>
            {data.report.version && <Pill tone={data.report.state === "outdated" ? "amber" : "neutral"}>Rapport V{data.report.version} · {data.report.label}</Pill>}
            {incomplete && admin && <Pill tone="amber">Mission incomplète</Pill>}
          </div>
        </div>
        {admin && (
          <div className="hx-hero-actions">
            <button className="btn btn-secondary" onClick={preview} disabled={!!busy || !c.total}>
              <FileText size={16} /> {busy === "pdf" ? "Génération…" : "Aperçu du rapport"}
            </button>
            <button className="btn btn-secondary" onClick={publish} disabled={!!busy || !canPublish}
              title={canPublish ? "" : "Validez d’abord l’inspection : son rapport est généré automatiquement, puis publiable."}>
              <Send size={16} /> {busy === "publish" ? "Publication…" : `Publier le rapport${data.report.state === "generated" ? ` V${data.report.version}` : ""}`}
            </button>
            <button className="btn btn-secondary" onClick={() => setWizard(true)} disabled={!canIntervene}
              title={canIntervene ? "" : interveneHint}>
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

      {admin && c.total > 0 && (
        <ValidationSummary counts={c} state={data.validation_state} label={data.validation_label} validatedAt={data.validated_at}
          validatedBy={data.validated_by} report={data.report} canValidate={canValidate} busy={busy === "validate"}
          error={validateError} onValidate={() => { setValidateError(""); setConfirmValidate(true); }} />
      )}

      <div className="hx-two-col">
        <Section id="infos" title="Informations générales">
          <dl className="hx-facts">
            {data.residence !== undefined && <div><dt>Résidence</dt><dd>{data.residence || "—"}</dd></div>}
            <div><dt>Référence</dt><dd>{data.reference}</dd></div>
            <div><dt>Date</dt><dd>{fmtDate(data.date)}</dd></div>
            <div><dt>Origine</dt><dd>{data.drone ? `Inspection par drone · ${data.sortie_count} sortie${data.sortie_count > 1 ? "s" : ""}` : "Inspection sur place"}</dd></div>
            <div><dt>Validation</dt><dd>{c.validated} / {c.total} photographies validées</dd></div>
            <div><dt>Rapport</dt><dd>{reportLine(data.report)}</dd></div>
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
        {GALLERIES.filter((g) => admin || g.key !== "to_review").map((g) => (
          <PhotoGallery key={g.key} gallery={g.key} title={g.title} tone={g.tone} photos={byGallery[g.key]} empty={g.empty} admin={admin}
            selected={selected[g.key]} busy={busy === "bulk"}
            onToggle={(pid) => setSelected((s) => { const n = new Set(s[g.key]); if (n.has(pid)) n.delete(pid); else n.add(pid); return { ...s, [g.key]: n }; })}
            onSelectAll={(on) => setSelected((s) => ({ ...s, [g.key]: on ? new Set(byGallery[g.key].map((p) => p.id)) : new Set() }))}
            onRequest={setPending} onOpen={setOpen} />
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
          <div className="hx-alert hx-alert-warning"><TriangleAlert size={16} /> {c.total - c.validated} photographie(s) restent à valider : l’aperçu est provisoire ; le rapport définitif est généré à la validation de l’inspection.</div>
        )}
        {data.report.state === "outdated" && admin && (
          <div className="hx-alert hx-alert-info">L’inspection a été modifiée depuis la version V{data.report.version} : validez-la de nouveau pour générer une version à jour.</div>
        )}
        {data.reports.length ? (
          <ul className="hx-report-list">
            {data.reports.map((r) => (
              <li key={r.id}>
                <span><FileText size={16} /> <strong>Version {r.version}</strong> · {r.status === "published" ? `publiée le ${fmtDateTime(r.published_at)}` : `générée le ${fmtDateTime(r.generated_at)} · non publiée`}{r.format !== "v3" ? " · ancien format" : ""}</span>
                <button className="btn btn-secondary btn-sm" onClick={() => downloadReport(r.id, r.version)}><Download size={15} /> Télécharger</button>
              </li>
            ))}
          </ul>
        ) : <p className="hx-muted-line">{admin ? "Aucun rapport : il sera généré automatiquement à la validation de l’inspection." : "Aucun rapport publié pour le moment."}</p>}
      </Section>

      {admin && (
        <Section id="interventions" title="Interventions associées"
          action={<button className="btn btn-secondary btn-sm" onClick={() => setWizard(true)} disabled={!canIntervene} title={canIntervene ? "" : interveneHint}><Wrench size={15} /> Créer une intervention</button>}>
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
          onChange={(p, counts) => {
            applyPhotos([p], counts);
            // Inspection and report statuses depend on every photo: refresh them when they can change.
            const mayChange = !counts || counts.validated === counts.total || data.validation_state === "ready"
              || data.validation_state === "validated" || data.validation_state === "published" || data.report.state !== "none";
            if (mayChange) load();
          }}
        />
      )}
      {pdf && (
        <div className="hx-viewer hx-pdf" role="dialog" aria-modal="true" aria-label="Aperçu du rapport PDF">
          <div className="hx-pdf-head">
            <strong>{allValidated ? "Aperçu du rapport" : "Rapport provisoire — inspection non entièrement validée"}</strong>
            <span className="hx-inline">
              <a className="btn btn-secondary btn-sm" href={pdf} download={`${data.reference}_${allValidated ? "apercu" : "provisoire"}.pdf`}><Download size={15} /> Télécharger</a>

              <button className="icon-btn" aria-label="Fermer l’aperçu" onClick={() => setPdf("")}><X size={20} /></button>
            </span>
          </div>
          <iframe title="Aperçu du rapport PDF" src={pdf} />
        </div>
      )}
      {pending && (
        <ConfirmDialog title="Confirmer la validation groupée" busy={busy === "bulk"} confirmLabel={`Valider ${changesFor(byGallery[pending.gallery].filter((p) => pending.ids.includes(p.id)), pending).length} photographie(s)`}
          onCancel={() => setPending(null)} onConfirm={() => void runBulk(pending)}>
          <BulkSummary req={pending} photos={byGallery[pending.gallery].filter((p) => pending.ids.includes(p.id))} />
        </ConfirmDialog>
      )}
      {confirmValidate && (
        <ConfirmDialog title="Valider définitivement l’inspection" busy={busy === "validate"} confirmLabel="Valider l’inspection"
          onCancel={() => setConfirmValidate(false)} onConfirm={() => void validateInspection()}>
          <p>Les {c.total} photographies sont validées : {c.confirmed_defects} anomalie(s) confirmée(s) et {c.validated_no_defect} photographie(s) normale(s).</p>
          <p>La validation enregistre votre nom et la date, passe l’inspection au statut « Validée » et génère automatiquement le rapport PDF, enregistré et visible dans la page Rapports. Il ne sera visible des clients qu’après publication.</p>
          {validateError && <div className="hx-alert hx-alert-error" role="alert">{validateError} Vos validations sont conservées : vous pouvez réessayer.</div>}
        </ConfirmDialog>
      )}
      {wizard && <InterventionWizard inspectionId={data.id} onClose={() => setWizard(false)} onCreated={(ivId) => navigate(`/app/interventions/${ivId}`)} />}
    </div>
  );
}

function ValidationSummary({ counts: c, state, label, validatedAt, validatedBy, report, canValidate, busy, error, onValidate }: {
  counts: Counts; state: string; label: string; validatedAt?: string | null; validatedBy?: string | null;
  report: Detail["report"]; canValidate: boolean; busy: boolean; error: string; onValidate: () => void;
}) {
  const pct = c.total ? Math.round((c.validated / c.total) * 100) : 0;
  const remaining = c.total - c.validated;
  const done = state === "validated" || state === "published";
  return (
    <section className="hx-section hx-validation" aria-label="Validation de l’inspection" data-testid="validation-summary">
      <div className="hx-validation-head">
        <div>
          <h2>Validation de l’inspection <Pill tone={STATE_TONE[state]}>{label}</Pill></h2>
          <p className="hx-muted-line">{validationMessage({ done, validatedAt, validatedBy, report, remaining })}</p>
        </div>
        <button className="btn btn-primary" onClick={onValidate} disabled={busy || !canValidate}
          title={canValidate ? "" : remaining ? "Toutes les photographies doivent être validées." : "L’inspection est déjà validée et son rapport est à jour."}>
          <ShieldCheck size={16} /> {busy ? "Validation…" : "Valider l’inspection"}
        </button>
      </div>
      <dl className="hx-validation-stats">
        <div><dt>Photographies</dt><dd>{c.total}</dd></div>
        <div><dt>Validées</dt><dd>{c.validated}</dd></div>
        <div className={remaining ? "is-warn" : ""}><dt>Non validées</dt><dd>{remaining}</dd></div>
        <div className="is-red"><dt>Anomalies confirmées</dt><dd>{c.confirmed_defects}</dd></div>
        <div className="is-green"><dt>Normales confirmées</dt><dd>{c.validated_no_defect}</dd></div>
        <div className="is-amber"><dt>À examiner</dt><dd>{c.to_review}</dd></div>
        <div><dt>Progression</dt><dd>{pct} %</dd></div>
      </dl>
      <div className="hx-progress-track hx-progress-lg" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label="Pourcentage de validation">
        <span style={{ width: `${pct}%` }} />
      </div>
      {error && <div className="hx-alert hx-alert-error" role="alert">{error}</div>}
    </section>
  );
}

function reportLine(report: Detail["report"]): string {
  if (!report.version) return "Aucun rapport";
  const published = report.published_at ? ` · publié le ${fmtDateTime(report.published_at)}` : "";
  return `V${report.version} · ${report.label}${published}`;
}

function validationMessage({ done, validatedAt, validatedBy, report, remaining }: {
  done: boolean; validatedAt?: string | null; validatedBy?: string | null; report: Detail["report"]; remaining: number;
}): string {
  if (done && validatedAt) {
    const word = report.state === "published" ? "publié" : "généré";
    const version = report.version ? ` · rapport V${report.version} ${word}` : "";
    return `Validée par ${validatedBy || "—"} le ${fmtDateTime(validatedAt)}${version}.`;
  }
  if (remaining) {
    const next = report.state === "outdated" ? ` Le rapport V${report.version} sera suivi d’une nouvelle version.` : "";
    return `${remaining} photographie(s) restent à valider avant la validation de l’inspection.${next}`;
  }
  if (report.state === "outdated") return `Modifiée depuis le rapport V${report.version} : validez de nouveau pour générer une version à jour.`;
  return "Toutes les photographies sont validées : vous pouvez valider l’inspection.";
}

function decisionText(req: BulkRequest): ReactNode {
  if (req.decision === "no_defect") return <strong>aucune anomalie (photographie normale)</strong>;
  if (req.keepTypes) return <strong>anomalie, avec les types proposés pour chaque photographie</strong>;
  return <strong>anomalie · {req.types.map(typeLabel).join(", ")}</strong>;
}

const ALL_LABEL: Record<Gallery, string> = {
  defect: "Confirmer toutes les anomalies présumées", no_defect: "Confirmer toutes les photographies normales", to_review: "Appliquer à toutes",
};

function ConfirmDialog({ title, children, confirmLabel, busy, onCancel, onConfirm }: {
  title: string; children: ReactNode; confirmLabel: string; busy: boolean; onCancel: () => void; onConfirm: () => void;
}) {
  return (
    <div className="hx-modal-backdrop" role="presentation">
      <div className="hx-modal" role="dialog" aria-modal="true" aria-label={title}>
        <header className="hx-modal-head"><h2>{title}</h2><button className="icon-btn" aria-label="Fermer" onClick={onCancel}><X size={18} /></button></header>
        <div className="hx-modal-body">{children}</div>
        <footer className="hx-modal-foot">
          <button className="btn btn-ghost" onClick={onCancel} disabled={busy}>Annuler</button>
          <button className="btn btn-primary" onClick={onConfirm} disabled={busy}>{busy ? "Enregistrement…" : confirmLabel}</button>
        </footer>
      </div>
    </div>
  );
}

function BulkSummary({ req, photos }: { req: BulkRequest; photos: Photo[] }) {
  const changes = changesFor(photos, req);
  const kinds = req.keepTypes
    ? Object.entries(changes.reduce<Record<string, number>>((acc, p) => { p.effective_types.forEach((t) => { acc[t] = (acc[t] || 0) + 1; }); return acc; }, {}))
    : [];
  return (
    <div className="hx-bulk-summary">
      <p><strong>{changes.length}</strong> photographie(s) seront modifiées sur les {photos.length} de « {req.label} »{photos.length - changes.length ? ` (${photos.length - changes.length} déjà validée(s) ainsi, inchangée(s))` : ""}.</p>
      <p>Classification enregistrée : {decisionText(req)}.</p>
      {kinds.length > 0 && <p className="hx-muted-line">Types conservés : {kinds.map(([t, n]) => `${typeLabel(t)} (${n})`).join(", ")}.</p>}
      <p className="hx-muted-line">Chaque décision est enregistrée avec votre nom, la date et l’historique ; le référentiel permanent n’est pas modifié.</p>
    </div>
  );
}

function GalleryTools({ gallery, photos, selected, busy, onSelectAll, onRequest }: {
  gallery: Gallery; photos: Photo[]; selected: Set<number>; busy: boolean;
  onSelectAll: (on: boolean) => void; onRequest: (r: BulkRequest) => void;
}) {
  const [choice, setChoice] = useState<"" | "no_defect" | "defect">("");
  const [types, setTypes] = useState<string[]>([]);
  const ids = photos.map((p) => p.id);
  const all = selected.size === ids.length && ids.length > 0;
  const label = GALLERIES.find((g) => g.key === gallery)!.title;
  const request = (chosen: number[], scope: string): BulkRequest | null => {
    if (gallery === "defect") return { ids: chosen, gallery, decision: "defect", types: [], keepTypes: true, label: scope };
    if (gallery === "no_defect") return { ids: chosen, gallery, decision: "no_defect", types: [], keepTypes: false, label: scope };
    if (!choice || (choice === "defect" && !types.length)) return null;
    return { ids: chosen, gallery, decision: choice, types: choice === "defect" ? types : [], keepTypes: false, label: scope };
  };
  const selection = request([...selected], `${label} — sélection`);
  const everything = request(ids, label);
  const allLabel = ALL_LABEL[gallery];
  return (
    <div className="hx-gallery-bulk" role="group" aria-label={`Validation groupée — ${label}`}>
      <label className="hx-check-all">
        <input type="checkbox" checked={all} ref={(el) => { if (el) el.indeterminate = selected.size > 0 && !all; }}
          onChange={() => onSelectAll(!all)} aria-label={`Tout sélectionner — ${label}`} />
        Tout sélectionner ({ids.length})
      </label>
      <span className="hx-sel-count" aria-live="polite">{selected.size} sélectionnée{selected.size > 1 ? "s" : ""}</span>
      <button className="btn btn-ghost btn-sm" onClick={() => onSelectAll(false)} disabled={!selected.size}>Désélectionner tout</button>
      {gallery === "to_review" && (
        <span className="hx-review-choice">
          <select value={choice} onChange={(e) => setChoice(e.target.value as typeof choice)} aria-label="Classification à appliquer">
            <option value="">Classification…</option>
            <option value="no_defect">Aucune anomalie</option>
            <option value="defect">Anomalie</option>
          </select>
          {choice === "defect" && DEFECT_TYPES.map((t) => (
            <label key={t.value} className={`hx-type-mini ${types.includes(t.value) ? "is-on" : ""}`}>
              <input type="checkbox" checked={types.includes(t.value)}
                onChange={() => setTypes((x) => (x.includes(t.value) ? x.filter((v) => v !== t.value) : [...x, t.value]))} />
              {t.label}
            </label>
          ))}
        </span>
      )}
      <button className="btn btn-secondary btn-sm" disabled={busy || !selected.size || !selection} onClick={() => selection && onRequest(selection)}>
        <CheckCircle2 size={15} /> Confirmer la sélection{selected.size ? ` (${selected.size})` : ""}
      </button>
      <button className="btn btn-primary btn-sm" disabled={busy || !ids.length || !everything} onClick={() => everything && onRequest(everything)}>
        {allLabel} ({ids.length})
      </button>
    </div>
  );
}

function PhotoGallery({ gallery, title, tone, photos, empty, admin, selected, busy, onToggle, onSelectAll, onRequest, onOpen }: {
  gallery: Gallery; title: string; tone: string; photos: Photo[]; empty: string; admin: boolean; selected: Set<number>; busy: boolean;
  onToggle: (id: number) => void; onSelectAll: (on: boolean) => void; onRequest: (r: BulkRequest) => void; onOpen: (id: number) => void;
}) {
  const [limit, setLimit] = useState(PAGE);
  const [only, setOnly] = useState<"all" | "not_validated" | "validated">("all");
  const list = photos.filter((p) => only === "all" || p.validation_status === only);
  const shown = list.slice(0, limit);
  const validated = photos.filter((p) => p.validation_status === "validated").length;
  return (
    <section className={`hx-section hx-gallery hx-gallery-${tone}`} aria-label={title} data-gallery={gallery}>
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
          </div>
        )}
      </header>
      {admin && photos.length > 0 && (
        <GalleryTools gallery={gallery} photos={photos} selected={selected} busy={busy} onSelectAll={onSelectAll} onRequest={onRequest} />
      )}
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
  // Closed while a decision was being saved: do not reopen it on the next photo.
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);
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

  async function decide(decision: "defect" | "no_defect" | "to_review" | "reset") {
    setBusy(true);
    try {
      const r = await post<{ photo: Photo; counts: Counts }>(`/hub/photos/${photo.id}/decision`, { decision, types: decision === "defect" ? types : [], note });
      onChange(r.photo, r.counts);
      toast({ defect: "Anomalie confirmée.", no_defect: "Absence d’anomalie confirmée.", to_review: "Photographie laissée à examiner.",
        reset: "Photographie remise en « Non validée »." }[decision]);
      if (alive.current && onNext && (decision === "defect" || decision === "no_defect")) onNext();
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
              {(photo.validation_status === "validated" || photo.final_status) && (
                <button className="btn btn-ghost" disabled={busy} onClick={() => decide("reset")}><RotateCcw size={16} /> Remettre en « Non validée »</button>
              )}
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
  reset_to_unvalidated: "Remise en « Non validée »",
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
