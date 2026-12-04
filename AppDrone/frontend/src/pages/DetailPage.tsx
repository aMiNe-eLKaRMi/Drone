import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowDownToLine,
  ArrowLeft,
  ArrowUpRight,
  Building2,
  Calendar,
  CheckCircle2,
  ClipboardList,
  Download,
  ExternalLink,
  FileCheck2,
  Home,
  LoaderCircle,
  Mail,
  MapPin,
  MessageSquare,
  Pencil,
  Plus,
  Send,
  ShieldCheck,
  Trash2,
  Upload,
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
  Panel,
  PrivateFile,
} from "../components";
import { useApp } from "../context";
import { dateFr, initials, label, statusOptions } from "../labels";
import type { Entity } from "../types";
import { CaseWorkflow, InspectionWorkflow } from "./BusinessPanels";
import { EntityForm } from "./EntityForm";
import { pageTitles } from "./Layout";

const transitions: Record<string, string[]> = {
  to_schedule: ["planned"],
  planned: ["in_progress", "on_hold", "to_schedule"],
  in_progress: ["on_hold", "completed"],
  on_hold: ["in_progress", "planned"],
  completed: ["closed", "in_progress"],
  closed: [],
};
const fieldNames: Record<string, string> = {
  reference: "Référence",
  code: "Code",
  label: "Nom affiché",
  apartment_code: "Appartement",
  name: "Nom",
  email: "Adresse email",
  phone: "Téléphone",
  specialty: "Spécialité",
  address: "Adresse",
  residence_name: "Résidence",
  building_name: "Bâtiment",
  apartment_reference: "Référence appartement",
  floor: "Étage",
  surface: "Surface (m²)",
  rooms: "Nombre de pièces",
  owner_name: "Propriétaire actuel",
  client_name: "Client",
  purchase_date: "Date d’achat",
  ended_at: "Fin de propriété",
  target_type: "Zone inspectée",
  location: "Localisation",
  responsible_name: "Responsable",
  scheduled_date: "Date prévue",
  completed_date: "Date de réalisation",
  category: "Catégorie",
  severity: "Gravité",
  technician_name: "Technicien affecté",
  priority: "Priorité",
  started_at: "Début d’intervention",
  finished_at: "Fin d’intervention",
  published_at: "Date de publication",
  actor_name: "Auteur",
  created_at: "Date de création",
  attempts: "Tentatives",
  last_error_code: "Dernier code d’erreur",
  next_attempt_at: "Prochain essai",
  status: "État",
  postal_code: "Code postal",
  region: "Région",
  zone_name: "Zone",
  kind: "Type de zone",
  due_at: "Échéance de traitement",
  updated_at: "Dernière mise à jour",
  latitude: "Latitude WGS84",
  longitude: "Longitude WGS84",
  city: "Ville",
  country: "Pays",
};
const infoFields: Record<string, string[]> = {
  clients: ["name", "email", "phone", "created_at"],
  technicians: ["name", "email", "phone", "specialty"],
  residences: [
    "name",
    "address",
    "city",
    "postal_code",
    "region",
    "country",
    "latitude",
    "longitude",
    "created_at",
  ],
  buildings: [
    "label",
    "code",
    "reference",
    "name",
    "residence_name",
    "latitude",
    "longitude",
    "created_at",
  ],
  apartments: [
    "code",
    "reference",
    "residence_name",
    "building_name",
    "owner_name",
    "floor",
    "surface",
    "rooms",
  ],
  purchases: [
    "reference",
    "client_name",
    "apartment_code",
    "apartment_reference",
    "residence_name",
    "purchase_date",
    "ended_at",
  ],
  inspections: [
    "reference",
    "residence_name",
    "building_name",
    "target_type",
    "zone_name",
    "location",
    "responsible_name",
    "scheduled_date",
    "completed_date",
  ],
  anomalies: [
    "residence_name",
    "building_name",
    "category",
    "severity",
    "zone_name",
    "location",
  ],
  tickets: [
    "client_name",
    "residence_name",
    "apartment_code",
    "apartment_reference",
    "category",
    "created_at",
  ],
  interventions: [
    "reference",
    "residence_name",
    "apartment_reference",
    "location",
    "zone_name",
    "due_at",
    "technician_name",
    "priority",
    "scheduled_date",
    "started_at",
    "finished_at",
  ],
  reports: ["reference", "residence_name", "scheduled_date", "published_at"],
  audit: ["actor_name", "created_at"],
  zones: [
    "reference",
    "name",
    "kind",
    "building_name",
    "residence_name",
    "floor",
    "description",
  ],
  reopens: ["reference", "client_name", "created_at", "status"],
  "email-deliveries": [
    "email",
    "status",
    "attempts",
    "last_error_code",
    "next_attempt_at",
  ],
};

export function DetailPage() {
  const { kind = "", id = "" } = useParams();
  const { user, version, refresh, toast } = useApp();
  const [data, setData] = useState<Entity | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [form, setForm] = useState<{
    kind: string;
    initial?: Partial<Entity>;
  } | null>(null);
  const [comment, setComment] = useState("");
  const [messageVisibility, setMessageVisibility] = useState("public");
  const [fileVisibility, setFileVisibility] = useState("public");
  const [nextStatus, setNextStatus] = useState("");
  const [report, setReport] = useState("");
  const [phase, setPhase] = useState("general");
  const [include, setInclude] = useState(false);
  const [uploading, setUploading] = useState(false);
  const navigate = useNavigate();
  const endpoint =
    kind === "clients" || kind === "technicians" ? "users" : kind;
  const admin = user!.role === "admin";
  const tech = user!.role === "technician";
  useEffect(() => {
    setLoading(true);
    setError("");
    setData(null);
    setComment("");
    setForm(null);
    const abort = new AbortController();
    api<Entity>(`/${endpoint}/${id}`, { signal: abort.signal })
      .then((row) => {
        setData(row);
        setNextStatus(row.status);
        setReport(row.completion_report || "");
      })
      .catch((e) => {
        if (e.name !== "AbortError") setError(e.message);
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [endpoint, id, attempt]);
  async function reloadDetail(resetProgress = false) {
    const row = await api<Entity>(`/${endpoint}/${id}`);
    setData(row);
    if (resetProgress) {
      setNextStatus(row.status);
      setReport(row.completion_report || "");
    }
  }
  async function run(
    action: () => Promise<unknown>,
    message: string,
    resetProgress = false,
  ) {
    setBusy(true);
    try {
      await action();
      await reloadDetail(resetProgress);
      toast(message);
      refresh();
      return true;
    } catch (e) {
      toast((e as Error).message, true);
      return false;
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    if (
      !window.confirm(
        "Supprimer définitivement cet élément ? Les ressources déjà utilisées sont conservées par le serveur.",
      )
    )
      return;
    setBusy(true);
    try {
      await api(`/${endpoint}/${id}`, { method: "DELETE" });
      toast("L’élément a été supprimé.");
      refresh();
      navigate(`/app/${kind}`);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setUploading(true);
    let count = 0;
    try {
      for (const file of Array.from(files)) {
        if (file.size > 10 * 1024 * 1024)
          throw new Error(`${file.name} dépasse la limite de 10 Mo.`);
        const body = new FormData();
        body.append("resource_type", endpoint);
        body.append("resource_id", id);
        body.append("phase", phase);
        body.append("visibility", fileVisibility);
        body.append("include_in_report", String(include));
        body.append("file", file);
        await api("/attachments", { method: "POST", body });
        count++;
      }
      toast(`${count} fichier(s) ajouté(s).`);
    } catch (e) {
      toast(
        `${count ? `${count} fichier(s) ajouté(s). ` : ""}${(e as Error).message}`,
        true,
      );
    } finally {
      await reloadDetail().catch((e) => toast(e.message, true));
      setUploading(false);
      refresh();
    }
  }
  async function addComment(event: FormEvent) {
    event.preventDefault();
    const saved = await run(
      () =>
        post(`/${endpoint}/${id}/comments`, {
          body: comment,
          visibility: messageVisibility,
        }),
      "Votre commentaire a été envoyé.",
    );
    if (saved) setComment("");
  }
  async function invitation() {
    setBusy(true);
    try {
      const result = await post(`/users/${id}/invite`);
      if (result.link) {
        await navigator.clipboard.writeText(result.link).catch(() => {});
        window.prompt(
          "Lien de développement préparé (copiez-le pour le transmettre) :",
          result.link,
        );
      }
      toast(
        result.email_delivered
          ? "Invitation envoyée par email."
          : result.link
            ? "Lien de développement préparé."
            : "L’envoi SMTP a échoué. Vérifiez sa configuration et renouvelez l’invitation.",
      );
      refresh();
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  if (error)
    return (
      <>
        <Link className="back-link" to={`/app/${kind}`}>
          <ArrowLeft size={16} />
          Retour à la liste
        </Link>
        <ErrorState message={error} retry={() => setAttempt((a) => a + 1)} />
      </>
    );
  if (loading || !data) return <Loading text="Chargement du détail…" />;
  const title =
    data.title || data.name || data.reference || data.action || "Détail";
  const editable =
    admin &&
    [
      "clients",
      "technicians",
      "residences",
      "buildings",
      "apartments",
      "inspections",
      "anomalies",
      "interventions",
      "zones",
    ].includes(kind);
  const hasFiles = [
    "apartments",
    "inspections",
    "anomalies",
    "tickets",
    "interventions",
    "reopens",
  ].includes(kind);
  const closed =
    kind === "tickets"
      ? ["resolved", "rejected"].includes(data.status)
      : kind === "interventions"
        ? ["completed", "closed", "cancelled"].includes(data.status)
        : false;
  const publishedLock =
    kind === "inspections"
      ? data.published || ["submitted", "approved"].includes(data.review_status)
      : kind === "anomalies"
        ? data.inspection_published ||
          ["submitted", "approved"].includes(data.inspection_review_status)
        : false;
  const canUpload =
    hasFiles &&
    !publishedLock &&
    (admin ||
      (kind === "tickets" && user!.role === "client" && !closed) ||
      (kind === "interventions" && tech && !closed) ||
      (kind === "inspections" && tech && data.responsible_id === user!.id) ||
      (kind === "anomalies" &&
        tech &&
        data.inspection_responsible_id === user!.id) ||
      (kind === "reopens" &&
        user!.role === "client" &&
        data.status === "pending"));
  const canComment =
    ["tickets", "interventions"].includes(kind) &&
    !(kind === "tickets"
      ? ["resolved", "rejected"].includes(data.status)
      : data.status === "closed");
  const canProgress =
    kind === "interventions" &&
    (admin || tech) &&
    !["closed", "cancelled"].includes(data.status) &&
    (admin || data.status !== "completed");
  const related = [
    "purchases",
    "inspections",
    "anomalies",
    "tickets",
    "interventions",
    "reports",
    "reopens",
  ].filter((k) => Array.isArray(data[k]));
  function startIntervention() {
    const row = data!;
    setForm({
      kind: "interventions",
      initial: {
        title: row.title,
        description: row.description,
        building_id: row.building_id,
        apartment_id:
          kind === "tickets"
            ? row.apartment_id
            : row.apartment_ids?.length === 1
              ? row.apartment_ids[0]
              : null,
        location: row.location || "",
        priority: "medium",
        zone_id: row.zone_id,
        recipient_apartment_ids: row.recipient_apartment_ids || [],
        [kind === "tickets" ? "ticket_id" : "anomaly_id"]: row.id,
      },
    });
  }
  function valueFor(field: string) {
    const value = data![field];
    if (value === null || value === undefined || value === "")
      return "Non renseigné";
    if (field.endsWith("_at") || field.endsWith("_date")) return dateFr(value);
    return ["target_type", "category", "severity", "priority"].includes(field)
      ? label(value)
      : String(value);
  }
  return (
    <>
      <Link className="back-link" to={`/app/${kind}`}>
        <ArrowLeft size={16} />
        Retour · {pageTitles[kind]}
      </Link>
      <PageHeader
        eyebrow={data.reference || pageTitles[kind]}
        title={title}
        description={
          data.residence_name
            ? `${data.residence_name}${data.building_name ? " · " + data.building_name : ""}`
            : "Consultez les informations et l’historique de cet élément."
        }
      >
        {data.status && <Badge value={data.status} />}
        {kind === "inspections" && (
          <Badge value={data.published ? "resolved" : "neutral"}>
            {data.published ? "Publié aux clients" : "Non publié"}
          </Badge>
        )}
        {editable &&
          !publishedLock &&
          !(
            kind === "interventions" &&
            ["completed", "closed", "cancelled"].includes(data.status)
          ) && (
            <button
              className="btn btn-secondary"
              onClick={() => setForm({ kind, initial: data })}
            >
              <Pencil size={15} />
              Modifier
            </button>
          )}
        {admin &&
          [
            "residences",
            "buildings",
            "apartments",
            "inspections",
            "anomalies",
          ].includes(kind) && (
            <button
              className="icon-btn danger delete-btn"
              disabled={busy}
              aria-label="Supprimer cet élément"
              onClick={remove}
            >
              <Trash2 size={17} />
            </button>
          )}
        {kind === "reports" && (
          <button
            className="btn btn-primary"
            onClick={() =>
              download(`/reports/${id}/pdf`, `${data.reference}.pdf`).catch(
                (e) => toast(e.message, true),
              )
            }
          >
            <Download size={17} />
            Télécharger le PDF
          </button>
        )}
        {kind === "apartments" && user!.role === "client" && (
          <button
            className="btn btn-primary"
            onClick={() =>
              setForm({ kind: "tickets", initial: { apartment_id: data.id } })
            }
          >
            <Plus size={16} />
            Signaler un problème
          </button>
        )}
      </PageHeader>
      {admin && kind === "clients" && <ClientApartmentAssociations clientId={Number(id)} />}
      {kind === "inspections" && (
        <InspectionWorkflow
          data={data}
          onChanged={() => reloadDetail()}
          onAnomaly={() =>
            setForm({
              kind: "anomalies",
              initial: { inspection_id: data.id, zone_id: data.zone_id },
            })
          }
        />
      )}
      {admin && kind === "inspections" && (
        <div className="detail-action-banner">
          <span>
            <FileCheck2 size={20} />
            {data.published
              ? "Ce rapport est visible par les propriétaires des appartements sélectionnés."
              : "Renseignez l’inspection, ajoutez les anomalies puis publiez le rapport terminé."}
          </span>
          <div className="button-row">
            {!data.published &&
              ["draft", "changes_requested"].includes(data.review_status) && (
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={() =>
                    setForm({
                      kind: "anomalies",
                      initial: { inspection_id: data.id },
                    })
                  }
                >
                  <Plus size={15} />
                  Ajouter une anomalie
                </button>
              )}
            <button
              className={`btn ${data.published ? "btn-secondary" : "btn-primary"} btn-sm`}
              disabled={
                busy || (!data.published && data.review_status !== "approved")
              }
              onClick={() =>
                run(
                  () =>
                    post(
                      `/inspections/${id}/${data.published ? "unpublish" : "publish"}`,
                    ),
                  data.published
                    ? "La publication a été retirée."
                    : "Le rapport a été publié aux clients concernés.",
                )
              }
            >
              <FileCheck2 size={16} />
              {data.published ? "Retirer la publication" : "Publier le rapport"}
            </button>
          </div>
        </div>
      )}
      {admin && ["tickets", "anomalies"].includes(kind) && (
        <div className="detail-action-banner">
          <span>
            <Wrench size={20} />
            Transformez cette observation en action concrète.
          </span>
          <button
            className="btn btn-primary btn-sm"
            onClick={startIntervention}
          >
            <Plus size={16} />
            Créer une intervention
          </button>
        </div>
      )}
      <div className="detail-grid">
        <Panel title="Informations générales">
          <dl className="info-grid">
            {(infoFields[kind] || []).map((field) => (
              <div key={field}>
                <dt>{fieldNames[field] || field}</dt>
                <dd>{valueFor(field)}</dd>
              </div>
            ))}
            {Array.isArray(data.apartment_references) && (
              <div className="wide">
                <dt>
                  {kind === "anomalies"
                    ? "Appartements directement affectés"
                    : "Appartements destinataires de la communication"}
                </dt>
                <dd>
                  {(data.apartment_codes || data.apartment_references).join(" · ") ||
                    (kind === "anomalies"
                      ? "Aucun appartement directement affecté"
                      : "Aucun destinataire sélectionné")}
                </dd>
              </div>
            )}
            {Array.isArray(data.recipient_apartment_references) && (
              <div className="wide">
                <dt>Appartements destinataires de la communication</dt>
                <dd>
                  {(data.recipient_apartment_codes || data.recipient_apartment_references).join(" · ") ||
                    "Aucun destinataire sélectionné"}
                </dd>
              </div>
            )}
          </dl>
          {(kind === "clients" || kind === "technicians") && (
            <div className="user-activation">
              <Badge
                value={
                  !data.active
                    ? "cancelled"
                    : data.activated
                      ? "resolved"
                      : "on_hold"
                }
              >
                {!data.active
                  ? "Compte désactivé"
                  : data.activated
                    ? "Compte activé"
                    : "Activation en attente"}
              </Badge>
              <button
                className="btn btn-secondary btn-sm"
                disabled={busy || !data.active}
                onClick={invitation}
              >
                <Mail size={15} />
                {data.activated
                  ? "Préparer une réinitialisation"
                  : "Renouveler l’invitation"}
              </button>
            </div>
          )}
          {admin && kind === "tickets" && (
            <div className="ticket-status-controls">
              <label>
                État du signalement
                <select
                  value={data.status}
                  disabled={busy}
                  onChange={(e) =>
                    run(
                      () =>
                        api(`/tickets/${id}/status`, {
                          method: "PATCH",
                          body: JSON.stringify({ status: e.target.value }),
                        }),
                      "L’état du signalement a été mis à jour.",
                    )
                  }
                >
                  {statusOptions.tickets
                    .filter(
                      (s) =>
                        !["resolved", "rejected"].includes(s) ||
                        s === data.status,
                    )
                    .map((s) => (
                      <option value={s} key={s}>
                        {label(s)}
                      </option>
                    ))}
                </select>
              </label>
            </div>
          )}
        </Panel>
        <div className="detail-description-column">
          {kind === "inspections" && data.source === "simulator" && (
            <Panel title="Preuves du run Saada">
              <dl className="info-grid">
                <div><dt>Run</dt><dd>{data.source_metadata?.run_id || data.external_reference}</dd></div>
                <div><dt>Statut simulateur</dt><dd>{data.source_metadata?.mission_status || "Inconnu"}</dd></div>
                <div><dt>Détections brutes YOLO</dt><dd>{data.source_metadata?.raw_detections ?? 0}</dd></div>
                <div><dt>Anomalies candidates</dt><dd>{data.source_metadata?.candidate_anomalies ?? 0}</dd></div>
                <div><dt>Anomalies confirmées</dt><dd>{data.source_metadata?.confirmed_anomalies ?? 0}</dd></div>
                <div><dt>Atterrissage</dt><dd>{data.source_metadata?.landing_result?.status || "Inconnu"} · erreur horizontale {data.source_metadata?.landing_result?.horizontal_error_m ?? "—"} m</dd></div>
                <div className="wide"><dt>Motif d’arrêt</dt><dd>{data.source_metadata?.stop_reason || "Non renseigné"}</dd></div>
              </dl>
            </Panel>
          )}
          {kind === "anomalies" && data.source === "simulator_yolo" && (
            <Panel title={data.status === "to_review" ? "Détection YOLO — à examiner" : "Détection YOLO — revue humaine effectuée"}>
              {data.status === "to_review" ? <Badge value="on_hold">Candidate non confirmée</Badge> : <Badge value={data.status}>Revue humaine effectuée</Badge>}
              <dl className="info-grid">
                <div><dt>Classe</dt><dd>{data.source_metadata?.class_name || "Inconnue"}</dd></div>
                <div><dt>Score</dt><dd>{typeof data.source_metadata?.confidence === "number" ? `${(data.source_metadata.confidence*100).toFixed(1)} %` : "Non fourni"}</dd></div>
                <div><dt>Run</dt><dd>{data.source_metadata?.run_id || "—"}</dd></div>
                <div><dt>Localisation simulée</dt><dd>{data.source_metadata?.world_position?.join(", ") || "Non fournie"}</dd></div>
                <div className="wide"><dt>Attribution</dt><dd>{data.apartment_codes?.length
                  ? `Rattachée par un administrateur à : ${data.apartment_codes.join(", ")} (décision humaine).`
                  : data.source_metadata?.attribution === "presumed_sector" && data.source_metadata?.apartment_candidates?.length
                    ? `Secteur présumé de ${data.source_metadata.apartment_candidates.join(", ")} : appartement à confirmer, aucune attribution automatique.`
                    : data.source_metadata?.attribution === "common"
                      ? "Partie commune (localisation de la détection)."
                      : "Aucune attribution automatique à un appartement."}</dd></div>
                {data.source_metadata?.attribution_reason && <div className="wide"><dt>Motif</dt><dd>{data.source_metadata.attribution_reason}</dd></div>}
              </dl>
            </Panel>
          )}
          {[
            "description",
            "observations",
            "conclusion",
            "availability",
            "detail",
          ]
            .filter((key) => data[key])
            .map((key) => (
              <Panel
                key={key}
                title={
                  {
                    description: "Description",
                    observations: "Observations de la visite",
                    conclusion: "Conclusion",
                    availability: "Disponibilités du client",
                    detail: "Détail de l’action",
                  }[key]!
                }
              >
                <p className="prose-text">{data[key]}</p>
              </Panel>
            ))}
          {kind === "interventions" &&
            data.completion_report &&
            !canProgress && (
              <Panel title="Compte rendu d’intervention">
                <p className="prose-text">{data.completion_report}</p>
              </Panel>
            )}
          {kind === "reports" && (
            <Panel title="Votre rapport d’inspection">
              <div className="report-preview">
                <FileCheck2 size={48} strokeWidth={1.3} />
                <h3>Un suivi documenté, en toute transparence.</h3>
                <p>
                  Retrouvez les observations, anomalies, photos sélectionnées et
                  interventions dans le rapport PDF. Le document reflète les
                  données figées dans la version {data.version}, publiée le{" "}
                  {dateFr(data.published_at)}.
                </p>
                <Link
                  className="text-link"
                  to={`/app/inspections/${data.inspection_id}`}
                >
                  Consulter l’inspection
                  <ArrowUpRight size={16} />
                </Link>
              </div>
            </Panel>
          )}
        </div>
      </div>
      <CaseWorkflow kind={kind} data={data} onChanged={() => reloadDetail()} />
      {canProgress && (
        <Panel
          title={
            data.status === "completed"
              ? "Valider le travail réalisé"
              : "Avancement & compte rendu"
          }
          subtitle={
            data.status === "completed"
              ? "La clôture finale est réservée à l’administrateur."
              : "Renseignez le résultat de votre intervention avant de la soumettre."
          }
          className="section-spaced"
        >
          <form
            className="progress-form"
            onSubmit={(e) => {
              e.preventDefault();
              run(
                () =>
                  post(`/interventions/${id}/progress`, {
                    status: nextStatus,
                    completion_report: report,
                  }),
                nextStatus === "closed"
                  ? "Intervention clôturée et validée."
                  : "L’avancement a été enregistré.",
                true,
              );
            }}
          >
            <label>
              Compte rendu
              <textarea
                disabled={busy}
                rows={4}
                value={report}
                minLength={nextStatus === "completed" ? 10 : undefined}
                required={nextStatus === "completed"}
                maxLength={20000}
                onChange={(e) => setReport(e.target.value)}
                placeholder="Travaux réalisés, contrôles effectués, suites à prévoir…"
              />
            </label>
            <div className="progress-footer">
              <label>
                État de l’intervention
                <select
                  disabled={busy}
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value)}
                >
                  <option value={data.status}>{label(data.status)}</option>
                  {(transitions[data.status] || [])
                    .filter(
                      (s) =>
                        s !== "on_hold" &&
                        (admin ||
                          (s !== "closed" && data.status !== "completed")),
                    )
                    .map((s) => (
                      <option key={s} value={s}>
                        {s === "closed"
                          ? "Valider et clôturer"
                          : s === "in_progress" && data.status === "completed"
                            ? "Demander une reprise"
                            : label(s)}
                      </option>
                    ))}
                </select>
              </label>
              <button
                className="btn btn-primary"
                disabled={
                  busy ||
                  (data.status === "completed" && nextStatus === data.status)
                }
              >
                {busy ? (
                  <LoaderCircle className="spin" size={17} />
                ) : (
                  <CheckCircle2 size={17} />
                )}{" "}
                {nextStatus === "closed"
                  ? "Valider la clôture"
                  : nextStatus === "completed"
                    ? "Soumettre pour validation"
                    : "Enregistrer l’avancement"}
              </button>
            </div>
          </form>
        </Panel>
      )}
      {related.map((k) => (
        <Panel
          key={k}
          title={pageTitles[k]}
          subtitle="Éléments associés à ce dossier"
          className="section-spaced"
        >
          {data[k].length ? (
            <div className="related-list">
              {data[k].map((row: Entity) => (
                <Link to={`/app/${k}/${row.id}`} key={row.id}>
                  <span className="related-icon">
                    {k === "reports" ? (
                      <FileCheck2 size={19} />
                    ) : k === "interventions" ? (
                      <Wrench size={19} />
                    ) : (
                      <ClipboardList size={19} />
                    )}
                  </span>
                  <div>
                    <strong>{row.title || row.reference}</strong>
                    <small>
                      {row.reference || row.description?.slice(0, 90)}
                    </small>
                  </div>
                  {row.status && <Badge value={row.status} />}
                  <ArrowUpRight size={16} />
                </Link>
              ))}
            </div>
          ) : (
            <div className="inline-empty">
              Aucun élément associé pour le moment.
            </div>
          )}
        </Panel>
      ))}
      {hasFiles && (
        <Panel
          title="Photos & documents"
          subtitle="JPEG, PNG, WebP ou PDF simple · 10 Mo maximum par fichier"
          className="section-spaced"
          action={
            canUpload ? (
              <label
                className={`btn btn-secondary upload-button ${uploading ? "disabled" : ""}`}
              >
                <Upload size={16} />
                {uploading ? "Envoi en cours…" : "Ajouter des fichiers"}
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp,application/pdf"
                  multiple
                  hidden
                  disabled={uploading}
                  onChange={(e) => {
                    upload(e.target.files);
                    e.target.value = "";
                  }}
                />
              </label>
            ) : undefined
          }
        >
          {canUpload && (
            <div className="upload-options">
              {user!.role !== "client" && (
                <label>
                  Visibilité des nouveaux fichiers
                  <select
                    value={fileVisibility}
                    onChange={(e) => {
                      setFileVisibility(e.target.value);
                      if (e.target.value === "internal") setInclude(false);
                    }}
                  >
                    <option value="public">
                      Visible par le client autorisé
                    </option>
                    <option value="internal">
                      Interne — équipe autorisée uniquement
                    </option>
                  </select>
                </label>
              )}
              {kind === "interventions" && (
                <label>
                  Nature des photos
                  <select
                    value={phase}
                    onChange={(e) => setPhase(e.target.value)}
                  >
                    <option value="general">Général</option>
                    <option value="before">Avant intervention</option>
                    <option value="after">Après intervention</option>
                  </select>
                </label>
              )}
              {admin &&
                ["inspections", "anomalies", "interventions"].includes(
                  kind,
                ) && (
                  <label className="checkbox-label">
                    <input
                      type="checkbox"
                      checked={include}
                      onChange={(e) => setInclude(e.target.checked)}
                    />
                    Inclure les nouvelles photos au rapport
                  </label>
                )}
            </div>
          )}
          {data.attachments?.length ? (
            <div className="files-grid">
              {data.attachments.map((file: Entity) => (
                <PrivateFile
                  key={file.id}
                  file={file}
                  onRefresh={() => {
                    setAttempt((a) => a + 1);
                    refresh();
                  }}
                  canSelect={
                    file.visibility !== "internal" &&
                    admin &&
                    !publishedLock &&
                    ["inspections", "anomalies", "interventions"].includes(kind)
                  }
                  canDelete={canUpload}
                />
              ))}
            </div>
          ) : (
            <div className="inline-empty">
              Aucune photo ou pièce jointe pour le moment.
            </div>
          )}
        </Panel>
      )}
      {["tickets", "interventions"].includes(kind) && (
        <div className="discussion-grid section-spaced">
          <Panel
            title="Échanges & commentaires"
            subtitle="Gardez le fil de votre demande"
          >
            <div className="comments-list">
              {data.comments?.length ? (
                data.comments.map((c: Entity) => (
                  <div className="comment" key={c.id}>
                    <span className="avatar comment-avatar">
                      {initials(c.author_name)}
                    </span>
                    <div>
                      <div className="comment-heading">
                        <strong>{c.author_name}</strong>
                        {c.visibility === "internal" && (
                          <span className="internal-tag">Interne</span>
                        )}
                        <span>{label(c.author_role)}</span>
                        <small>
                          {dateFr(c.created_at, {
                            day: "numeric",
                            month: "short",
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </small>
                      </div>
                      <p>{c.body}</p>
                    </div>
                  </div>
                ))
              ) : (
                <div className="inline-empty">
                  La conversation commence ici.
                </div>
              )}
            </div>
            {canComment && (
              <form className="comment-form" onSubmit={addComment}>
                {user!.role !== "client" && (
                  <label>
                    Visibilité du message
                    <select
                      value={messageVisibility}
                      onChange={(e) => setMessageVisibility(e.target.value)}
                    >
                      <option value="public">
                        Message visible par le client
                      </option>
                      <option value="internal">
                        Note interne — équipe autorisée uniquement
                      </option>
                    </select>
                  </label>
                )}
                <textarea
                  aria-label="Votre commentaire"
                  placeholder="Ajouter un commentaire…"
                  value={comment}
                  required
                  maxLength={5000}
                  rows={3}
                  onChange={(e) => setComment(e.target.value)}
                />
                <button
                  className="btn btn-primary btn-sm"
                  disabled={busy || !comment.trim()}
                >
                  <Send size={15} />
                  Envoyer
                </button>
              </form>
            )}
          </Panel>
          {kind === "interventions" && (
            <Panel title="Historique des états">
              <div className="status-history">
                {data.history?.map((s: Entity) => (
                  <div key={s.id}>
                    <span className="history-dot" />
                    <div>
                      <Badge value={s.new_status} />
                      <p>{s.actor_name}</p>
                      <small>
                        {dateFr(s.created_at, {
                          day: "numeric",
                          month: "short",
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </small>
                    </div>
                  </div>
                ))}
              </div>
            </Panel>
          )}
        </div>
      )}
      {form && (
        <EntityForm
          kind={form.kind}
          initial={form.initial}
          onClose={() => setForm(null)}
          onSaved={(row) => {
            if (form.kind === "interventions" && form.kind !== kind)
              navigate(`/app/interventions/${row.id}`);
            else setAttempt((a) => a + 1);
          }}
        />
      )}
    </>
  );
}

function ClientApartmentAssociations({ clientId }: { clientId: number }) {
  const [tree, setTree] = useState<any>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  async function load() {
    try { setTree(await api<any>("/saada/tree")); setError(""); }
    catch (e) { setError((e as Error).message); }
  }
  useEffect(() => { void load(); }, [clientId]);
  async function change(apartmentId: number, associated: boolean) {
    setSaving(true);
    try {
      await api(`/saada/clients/${clientId}/apartments/${apartmentId}`, { method: associated ? "POST" : "DELETE" });
      await load();
    } catch (e) { setError((e as Error).message); }
    finally { setSaving(false); }
  }
  return <Panel title="Appartements Saada associés">
    <p className="muted">Un client peut avoir plusieurs appartements. Cette association contrôle aussi l’accès à ses rapports et inspections.</p>
    {error && <p className="saada-inline-error" role="alert">{error}</p>}
    {!tree ? <p>Chargement des associations…</p> : !tree.imported ? <p>L’inventaire Saada doit être chargé avant d’associer des appartements.</p> : <div className="saada-client-apartment-list">
      {tree.buildings.map((building: any) => <details key={building.reference}><summary title={building.reference}>{building.label || building.reference} · {building.apartments.length} appartements</summary>
        {building.apartments.map((apartment: any) => <label className="checkbox-label" key={apartment.id}>
          <input type="checkbox" checked={(apartment.client_ids || []).includes(clientId)} disabled={saving} onChange={(event) => void change(apartment.id, event.target.checked)} />
          <span title={apartment.reference}>{apartment.code || apartment.reference}</span> · étage {apartment.floor}
        </label>)}
      </details>)}
    </div>}
  </Panel>;
}
