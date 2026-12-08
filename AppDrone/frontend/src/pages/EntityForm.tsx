import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  CheckCircle2,
  Copy,
  ExternalLink,
  Info,
  LoaderCircle,
} from "lucide-react";
import { api, patch, post } from "../api";
import { TicketWizard } from "./TicketWizard";
import { ErrorState, Loading, Modal } from "../components";
import { useApp } from "../context";
import { label, statusOptions } from "../labels";
import type { Catalog, Entity } from "../types";

type Option = { value: string | number; text: string };
interface Field {
  key: string;
  title: string;
  type?:
    | "text"
    | "textarea"
    | "select"
    | "multiselect"
    | "number"
    | "date"
    | "email"
    | "checkbox";
  required?: boolean;
  options?: Option[];
  hint?: string;
  min?: number;
  max?: number;
  step?: string;
  disabled?: boolean;
  wide?: boolean;
}
const categories = [
  "crack",
  "humidity",
  "corrosion",
  "detachment",
  "erosion",
  "other",
].map((value) => ({ value, text: label(value) }));
const severities = ["low", "medium", "high", "critical"].map((value) => ({
  value,
  text: label(value),
}));
const today = () => new Date().toLocaleDateString("en-CA");
const names: Record<string, string> = {
  clients: "client",
  technicians: "technicien",
  residences: "résidence",
  buildings: "bâtiment",
  apartments: "appartement",
  purchases: "achat",
  inspections: "inspection",
  anomalies: "anomalie",
  tickets: "signalement",
  interventions: "intervention",
  zones: "zone",
};

function baseFieldsFor(
  kind: string,
  c: Catalog,
  v: Entity,
  edit: boolean,
): Field[] {
  const options = (
    key: string,
    formatter: (r: Entity) => string,
    filter: (r: Entity) => boolean = () => true,
  ) =>
    (c[key] || [])
      .filter(filter)
      .map((r) => ({ value: r.id, text: formatter(r) }));
  const buildings = options(
    "buildings",
    (r) => `${r.residence_name} — ${r.label || r.name}`,
  );
  const apartments = options(
    "apartments",
    (r) => `${r.code || r.reference} · ${r.building_name} · ${r.residence_name}`,
    (r) => !v.building_id || r.building_id === Number(v.building_id),
  );
  const inspection = c.inspections?.find(
    (r) => r.id === Number(v.inspection_id),
  );
  switch (kind) {
    case "clients":
    case "technicians":
      return [
        { key: "name", title: "Nom complet", required: true, min: 2, max: 120 },
        {
          key: "email",
          title: "Adresse email",
          type: "email",
          required: true,
          disabled: edit,
          max: 254,
        },
        { key: "phone", title: "Téléphone", max: 30 },
        ...(kind === "technicians"
          ? [{ key: "specialty", title: "Spécialité", max: 120 } as Field]
          : []),
        ...(edit
          ? [
              {
                key: "active",
                title: "Compte actif",
                type: "checkbox",
                hint: "Un compte désactivé perd immédiatement son accès.",
              } as Field,
            ]
          : []),
      ];
    case "residences":
      return [
        {
          key: "name",
          title: "Nom de la résidence",
          required: true,
          min: 2,
          max: 120,
        },
        {
          key: "address",
          title: "Adresse complète",
          required: true,
          min: 5,
          max: 300,
        },
        {
          key: "description",
          title: "Description",
          type: "textarea",
          wide: true,
          max: 10000,
        },
      ];
    case "buildings":
      return [
        {
          key: "residence_id",
          title: "Résidence",
          type: "select",
          options: options("residences", (r) => r.name),
          required: true,
          disabled: edit,
        },
        { key: "name", title: "Nom ou référence", required: true, max: 120 },
        {
          key: "description",
          title: "Description",
          type: "textarea",
          wide: true,
          max: 10000,
        },
      ];
    case "apartments":
      return [
        {
          key: "building_id",
          title: "Bâtiment",
          type: "select",
          options: buildings,
          required: true,
          disabled: edit,
          wide: true,
        },
        {
          key: "reference",
          title: "Référence du bien",
          required: true,
          min: 2,
          max: 80,
        },
        {
          key: "floor",
          title: "Étage",
          type: "number",
          required: true,
          min: -5,
          max: 200,
        },
        {
          key: "surface",
          title: "Surface (m²)",
          type: "number",
          required: true,
          min: 0.1,
          max: 100000,
          step: "0.01",
        },
        {
          key: "rooms",
          title: "Nombre de pièces",
          type: "number",
          required: true,
          min: 1,
          max: 100,
        },
        {
          key: "description",
          title: "Description",
          type: "textarea",
          wide: true,
          max: 10000,
        },
      ];
    case "purchases":
      return [
        {
          key: "apartment_id",
          title: "Appartement",
          type: "select",
          options: apartments,
          required: true,
          wide: true,
        },
        {
          key: "client_id",
          title: "Client existant",
          type: "select",
          options: options(
            "users",
            (r) => `${r.name} · ${r.email}`,
            (r) => r.role === "client" && r.active,
          ),
          wide: true,
          hint: "Ou renseignez un email ci-dessous : le compte existant sera réutilisé.",
        },
        {
          key: "client_email",
          title: "Email du client",
          type: "email",
          max: 254,
        },
        {
          key: "client_name",
          title: "Nom du nouveau client",
          min: 2,
          max: 120,
          hint: "Obligatoire uniquement pour un nouveau compte.",
        },
        {
          key: "reference",
          title: "Référence de l’acte",
          required: true,
          min: 2,
          max: 80,
        },
        {
          key: "purchase_date",
          title: "Date d’achat",
          type: "date",
          required: true,
        },
        {
          key: "transfer",
          title:
            "Confirmer un transfert de propriété si le bien est déjà vendu",
          type: "checkbox",
          wide: true,
          hint: "L’ancien propriétaire perdra immédiatement l’accès au bien, aux rapports et aux fichiers associés.",
        },
      ];
    case "inspections":
      return [
        {
          key: "title",
          title: "Intitulé de l’inspection",
          required: true,
          wide: true,
          min: 3,
          max: 200,
        },
        {
          key: "building_id",
          title: "Bâtiment",
          type: "select",
          options: buildings,
          required: true,
          disabled: edit,
        },
        {
          key: "target_type",
          title: "Type de zone",
          type: "select",
          options: ["building", "facade", "common", "apartment"].map(
            (value) => ({ value, text: label(value) }),
          ),
          required: true,
        },
        { key: "location", title: "Localisation précise", max: 200 },
        {
          key: "responsible_id",
          title: "Responsable",
          type: "select",
          options: options(
            "users",
            (r) => r.name,
            (r) => ["admin", "technician"].includes(r.role) && r.active,
          ),
          required: true,
        },
        {
          key: "apartment_ids",
          title: "Appartements explicitement concernés",
          type: "multiselect",
          options: apartments,
          wide: true,
          hint: "Seuls les propriétaires de ces appartements pourront consulter la publication.",
        },
        {
          key: "scheduled_date",
          title: "Date prévue",
          type: "date",
          required: true,
        },
        {
          key: "status",
          title: "État de l’inspection",
          type: "select",
          options: statusOptions.inspections.map((value) => ({
            value,
            text: label(value),
          })),
          required: true,
        },
        {
          key: "completed_date",
          title: "Date de réalisation",
          type: "date",
          required: v.status === "completed",
        },
        {
          key: "observations",
          title: "Observations de la visite",
          type: "textarea",
          wide: true,
          max: 20000,
        },
        {
          key: "conclusion",
          title: "Conclusion",
          type: "textarea",
          wide: true,
          max: 20000,
        },
      ];
    case "anomalies":
      return [
        {
          key: "inspection_id",
          title: "Inspection d’origine",
          type: "select",
          options: options(
            "inspections",
            (r) => `${r.reference} · ${r.title}`,
            (r) => !r.published || r.id === Number(v.inspection_id),
          ),
          required: true,
          disabled: edit,
          wide: true,
        },
        {
          key: "title",
          title: "Intitulé de l’anomalie",
          required: true,
          min: 3,
          max: 200,
          wide: true,
        },
        {
          key: "category",
          title: "Type de défaut",
          type: "select",
          options: categories,
          required: true,
        },
        {
          key: "severity",
          title: "Gravité",
          type: "select",
          options: severities,
          required: true,
        },
        {
          key: "location",
          title: "Localisation",
          required: true,
          min: 2,
          max: 200,
        },
        {
          key: "status",
          title: "État",
          type: "select",
          options: statusOptions.anomalies.map((value) => ({
            value,
            text: label(value),
          })),
          required: true,
        },
        {
          key: "apartment_ids",
          title: "Appartements touchés par cette anomalie",
          type: "multiselect",
          options: options(
            "apartments",
            (r) => `${r.code || r.reference} · ${r.building_name} · ${r.residence_name}`,
            (r) => inspection?.apartment_ids?.includes(r.id),
          ),
          required: true,
          wide: true,
          hint: "Sélection explicite obligatoire. Aucune affectation automatique à tout le bâtiment.",
        },
        {
          key: "description",
          title: "Description de l’observation",
          type: "textarea",
          required: true,
          wide: true,
          min: 5,
          max: 20000,
        },
      ];
    case "tickets":
      return [
        {
          key: "apartment_id",
          title: "Appartement concerné",
          type: "select",
          options: apartments,
          required: true,
          wide: true,
        },
        {
          key: "title",
          title: "Quel problème rencontrez-vous ?",
          required: true,
          min: 3,
          max: 200,
          wide: true,
        },
        {
          key: "category",
          title: "Catégorie",
          type: "select",
          options: categories,
          required: true,
        },
        {
          key: "availability",
          title: "Vos disponibilités",
          max: 400,
          hint: "Par exemple : en semaine après 16 h.",
        },
        {
          key: "description",
          title: "Décrivez le problème",
          type: "textarea",
          required: true,
          wide: true,
          min: 10,
          max: 20000,
          hint: "Vous pourrez ajouter des photos après avoir enregistré le signalement.",
        },
      ];
    case "interventions":
      return [
        {
          key: "title",
          title: "Intitulé de l’intervention",
          required: true,
          min: 3,
          max: 200,
          wide: true,
        },
        {
          key: "building_id",
          title: "Bâtiment",
          type: "select",
          options: buildings,
          required: true,
          disabled: edit,
        },
        {
          key: "apartment_id",
          title: "Appartement (si applicable)",
          type: "select",
          options: apartments,
          disabled: edit,
        },
        {
          key: "location",
          title: "Zone / localisation",
          max: 200,
          hint: "Obligatoire pour une partie commune.",
        },
        {
          key: "priority",
          title: "Priorité",
          type: "select",
          options: severities,
          required: true,
        },
        {
          key: "ticket_id",
          title: "Signalement d’origine (facultatif)",
          type: "select",
          options: options(
            "tickets",
            (r) => r.title,
            (r) =>
              !["resolved", "rejected"].includes(r.status) ||
              r.id === Number(v.ticket_id),
          ),
          disabled: edit,
        },
        {
          key: "anomaly_id",
          title: "Anomalie d’origine (facultative)",
          type: "select",
          options: options("anomalies", (r) => r.title),
          disabled: edit,
        },
        {
          key: "technician_id",
          title: "Technicien affecté",
          type: "select",
          options: options(
            "users",
            (r) => `${r.name}${r.specialty ? " · " + r.specialty : ""}`,
            (r) => r.role === "technician" && r.active && r.activated,
          ),
        },
        { key: "scheduled_date", title: "Date prévue", type: "date" },
        {
          key: "description",
          title: "Travaux à réaliser",
          type: "textarea",
          required: true,
          wide: true,
          min: 5,
          max: 20000,
        },
      ];
    default:
      return [];
  }
}

function fieldsFor(
  kind: string,
  c: Catalog,
  v: Entity,
  edit: boolean,
): Field[] {
  const fields = baseFieldsFor(kind, c, v, edit);
  const inspect = c.inspections?.find((i) => i.id === Number(v.inspection_id));
  const buildingId = Number(v.building_id || inspect?.building_id);
  const zoneOptions = (c.zones || [])
    .filter((z) => !buildingId || z.building_id === buildingId)
    .map((z) => ({ value: z.id, text: `${z.name} · ${z.building_name}` }));
  const zoneField: Field = {
    key: "zone_id",
    title: "Zone physique réutilisable",
    type: "select",
    options: zoneOptions,
    required:
      (kind === "interventions" && !v.apartment_id) ||
      (kind === "inspections" && ["facade", "common"].includes(v.target_type)),
    wide: true,
  };
  const recipients: Field = {
    key: "recipient_apartment_ids",
    title: "Appartements destinataires de la communication",
    type: "multiselect",
    wide: true,
    options: (c.apartments || [])
      .filter((a) =>
        kind === "anomalies"
          ? inspect?.apartment_ids?.includes(a.id)
          : a.building_id === buildingId,
      )
      .map((a) => ({
        value: a.id,
        text: `${a.code || a.reference} · ${a.building_name} · ${a.residence_name}`,
      })),
    hint: "Choix explicite des destinataires, distinct des appartements directement touchés.",
  };
  if (kind === "zones")
    return [
      {
        key: "building_id",
        title: "Bâtiment",
        type: "select",
        required: true,
        disabled: edit,
        options: (c.buildings || []).map((b) => ({
          value: b.id,
          text: `${b.residence_name} — ${b.name}`,
        })),
        wide: true,
      },
      {
        key: "name",
        title: "Nom de la zone",
        required: true,
        min: 2,
        max: 160,
      },
      {
        key: "kind",
        title: "Type de zone",
        type: "select",
        required: true,
        options: [
          "facade",
          "roof",
          "stairs",
          "parking",
          "elevator",
          "technical",
          "other",
        ].map((value) => ({ value, text: label(value) })),
      },
      {
        key: "floor",
        title: "Étage si pertinent",
        type: "number",
        min: -5,
        max: 200,
      },
      {
        key: "description",
        title: "Description",
        type: "textarea",
        wide: true,
      },
    ];
  if (["residences", "buildings"].includes(kind)) {
    fields.push(
      {
        key: "latitude",
        title: "Latitude facultative (WGS84)",
        type: "number",
        min: -90,
        max: 90,
        step: "any",
        hint: "Laisser vide si inconnue.",
      },
      {
        key: "longitude",
        title: "Longitude facultative (WGS84)",
        type: "number",
        min: -180,
        max: 180,
        step: "any",
        hint: "Aucune recherche de coordonnées automatique.",
      },
    );
    if (kind === "residences")
      fields.splice(
        2,
        0,
        ...["address_line", "city", "postal_code", "region", "country"].map(
          (key) => ({
            key,
            title: (
              {
                address_line: "Voie et numéro",
                city: "Ville",
                postal_code: "Code postal",
                region: "Région",
                country: "Pays",
              } as Record<string, string>
            )[key],
          }),
        ),
      );
    else
      fields.splice(2, 0, {
        key: "reference",
        title: "Référence stable (générée si vide)",
        disabled: edit,
        min: 2,
        max: 80,
      });
  }
  if (kind === "inspections") {
    fields.splice(3, 0, zoneField);
    const recipient = fields.find((f) => f.key === "apartment_ids");
    if (recipient)
      recipient.title = "Appartements destinataires de l’inspection";
  }
  if (kind === "anomalies") {
    fields.splice(1, 0, { ...zoneField, required: false });
    const affected = fields.find((f) => f.key === "apartment_ids");
    if (affected) {
      affected.required = false;
      affected.hint =
        "Aucun appartement peut être directement affecté si une zone commune est choisie.";
    }
    fields.splice(fields.length - 1, 0, { ...recipients, required: true });
    const status = fields.find((f) => f.key === "status");
    if (status)
      status.options = status.options?.filter(
        (o) => o.value !== "resolved" || v.status === "resolved",
      );
  }
  if (kind === "interventions") {
    fields.splice(3, 0, zoneField, recipients);
    fields.push(
      {
        key: "priority_reason",
        title: "Justification de la priorité",
        type: "textarea",
        required: edit && v.priority !== v.original_priority,
        min: edit && v.priority !== v.original_priority ? 10 : undefined,
        wide: true,
        hint: "Tout changement est conservé dans l’historique interne.",
      },
      {
        key: "due_at",
        title: "Échéance de traitement (distincte du rendez-vous)",
        type: "date",
      },
    );
    const priority = fields.find((f) => f.key === "priority");
    if (priority) {
      priority.hint =
        "Ordre de prise en charge décidé par la société. La gravité technique reste celle de l’anomalie.";
      priority.options = ["low", "medium", "high", "critical"].map((value) => ({
        value,
        text: (
          {
            low: "Différée",
            medium: "Normale",
            high: "Urgente",
            critical: "Immédiate",
          } as Record<string, string>
        )[value],
      }));
    }
    const indicative = fields.find((f) => f.key === "scheduled_date");
    if (indicative) {
      indicative.title = "Date indicative (sans rendez-vous confirmé)";
      indicative.hint =
        "Le créneau et sa confirmation se gèrent dans le dossier après enregistrement.";
    }
  }
  return fields;
}

function initialValues(kind: string, initial?: Partial<Entity>): Entity {
  return {
    id: 0,
    floor: kind === "zones" ? "" : 0,
    rooms: 3,
    surface: 85,
    status: kind === "anomalies" ? "to_review" : "planned",
    target_type: "building",
    severity: "medium",
    priority: "medium",
    category: "other",
    apartment_ids: [],
    active: true,
    scheduled_date: today(),
    purchase_date: today(),
    transfer: false,
    ...initial,
    original_priority: initial?.priority || "medium",
  };
}

function StandardEntityForm({
  kind,
  initial,
  onClose,
  onSaved,
}: {
  kind: string;
  initial?: Partial<Entity>;
  onClose: () => void;
  onSaved?: (row: Entity) => void;
}) {
  const { user, toast, refresh } = useApp();
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [values, setValues] = useState<Entity>(() =>
    initialValues(kind, initial),
  );
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [busy, setBusy] = useState(false);
  const [link, setLink] = useState("");
  const [attempt, setAttempt] = useState(0);
  const edit = !!initial?.id;
  useEffect(() => {
    const abort = new AbortController();
    api<Catalog>("/catalog", { signal: abort.signal })
      .then((c) => {
        setCatalog(c);
        setLoadError("");
        if (!edit && kind === "inspections")
          setValues((v) => ({
            ...v,
            responsible_id: v.responsible_id || user!.id,
          }));
      })
      .catch((e) => {
        if (e.name !== "AbortError") setLoadError(e.message);
      });
    return () => abort.abort();
  }, [attempt, edit, kind, user]);
  const fields = catalog ? fieldsFor(kind, catalog, values, edit) : [];
  function change(key: string, value: any) {
    setValues((old) => {
      const next = { ...old, [key]: value };
      if (key === "building_id") {
        next.apartment_ids = [];
        next.zone_id = "";
        next.recipient_apartment_ids = [];
        next.apartment_id = "";
      }
      if (key === "inspection_id") {
        next.apartment_ids = [];
        next.recipient_apartment_ids = [];
        next.zone_id =
          catalog?.inspections.find((i) => i.id === Number(value))?.zone_id ||
          "";
      }
      if (kind === "interventions" && key === "ticket_id" && value) {
        const ticket = catalog?.tickets.find((t) => t.id === Number(value));
        const apt = catalog?.apartments.find(
          (a) => a.id === ticket?.apartment_id,
        );
        if (ticket)
          Object.assign(next, {
            title: ticket.title,
            description: ticket.description,
            apartment_id: ticket.apartment_id,
            building_id: ticket.building_id || apt?.building_id,
            zone_id: ticket.zone_id || "",
            anomaly_id: "",
          });
      }
      if (kind === "interventions" && key === "anomaly_id" && value) {
        const anomaly = catalog?.anomalies.find((a) => a.id === Number(value));
        const inspection = catalog?.inspections.find(
          (i) => i.id === anomaly?.inspection_id,
        );
        if (anomaly)
          Object.assign(next, {
            title: anomaly.title,
            description: anomaly.description,
            building_id: inspection?.building_id,
            apartment_id:
              anomaly.apartment_ids.length === 1
                ? anomaly.apartment_ids[0]
                : "",
            location: anomaly.location,
            zone_id: anomaly.zone_id || "",
            recipient_apartment_ids: anomaly.recipient_apartment_ids || [],
            ticket_id: "",
          });
      }
      return next;
    });
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    const payload: Record<string, any> = {};
    for (const field of fields) {
      let value = values[field.key];
      if (field.type === "multiselect") {
        value = value || [];
        if (field.required && !value.length) {
          setError(`Sélectionnez au moins une option : ${field.title}.`);
          return;
        }
      } else if (field.type === "checkbox") value = !!value;
      else if (field.type === "number")
        value =
          (value === undefined || value === null || value === "") &&
          !field.required
            ? null
            : Number(value);
      else if (field.key.endsWith("_id")) value = value ? Number(value) : null;
      else if (field.type === "date") value = value || null;
      else value = value ?? "";
      if (field.key === "due_at" && value)
        value = new Date(
          String(value).slice(0, 10) + "T23:59:59",
        ).toISOString();
      if (field.key === "reference" && kind === "buildings" && !value)
        value = null;
      payload[field.key] = value;
    }
    if (kind === "interventions" && values.reopen_request_id)
      payload.reopen_request_id = values.reopen_request_id;
    let endpoint = kind;
    if (kind === "clients" || kind === "technicians") {
      endpoint = "users";
      if (edit) {
        delete payload.email;
        payload.specialty = values.specialty || "";
      } else {
        payload.role = kind === "clients" ? "client" : "technician";
        payload.specialty = values.specialty || "";
      }
    }
    if (kind === "purchases") {
      payload.client_email = payload.client_email || null;
      payload.client_name = payload.client_name || null;
    }
    setBusy(true);
    try {
      const row = edit
        ? await patch<Entity>(`/${endpoint}/${initial!.id}`, payload)
        : await post<Entity>(`/${endpoint}`, payload);
      toast(
        edit
          ? "Les modifications ont été enregistrées."
          : `${names[kind][0].toUpperCase() + names[kind].slice(1)} enregistré${["résidence", "inspection", "anomalie", "intervention"].includes(names[kind]) ? "e" : ""}.`,
      );
      refresh();
      onSaved?.(row);
      if (row.activation_link) setLink(row.activation_link);
      else onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={
        link
          ? "Votre invitation est prête"
          : `${edit ? "Modifier" : "Créer"} ${["inspection", "intervention", "anomalie"].includes(names[kind]) ? "une" : kind === "residences" ? "une" : "un"} ${names[kind]}`
      }
      subtitle={
        link
          ? "Développement uniquement · Lien personnel à usage unique."
          : edit
            ? "Mettez à jour les informations ci-dessous."
            : "Les champs marqués d’un astérisque sont obligatoires."
      }
      onClose={() => {
        if (!busy) onClose();
      }}
    >
      {link ? (
        <div className="invitation-result">
          <CheckCircle2 size={38} />
          <p>
            Le client choisira lui-même son mot de passe. Ce lien expire dans 48
            heures.
          </p>
          <textarea readOnly value={link} aria-label="Lien d’activation" />
          <div className="button-row">
            <button
              className="btn btn-secondary"
              onClick={() =>
                navigator.clipboard
                  .writeText(link)
                  .then(() => toast("Lien copié."))
                  .catch(() =>
                    toast("Sélectionnez et copiez le lien manuellement.", true),
                  )
              }
            >
              <Copy size={16} />
              Copier
            </button>
            <a
              className="btn btn-secondary"
              href={link}
              target="_blank"
              rel="noreferrer"
            >
              <ExternalLink size={16} />
              Ouvrir
            </a>
            <button className="btn btn-primary" onClick={onClose}>
              Terminer
            </button>
          </div>
        </div>
      ) : loadError ? (
        <ErrorState
          message={loadError}
          retry={() => setAttempt((a) => a + 1)}
        />
      ) : !catalog ? (
        <Loading text="Préparation du formulaire…" />
      ) : (
        <form onSubmit={submit}>
          <div className="form-grid">
            {["inspections", "anomalies"].includes(kind) && (
              <div className="info-box wide">
                <Info size={17} />
                <span>
                  Inspection et observations renseignées manuellement.
                </span>
              </div>
            )}
            {fields.map((field) => {
              const Wrapper = field.type === "multiselect" ? "div" : "label";
              return (
                <Wrapper
                  key={field.key}
                  className={`form-field ${field.wide ? "wide " : ""}${field.type === "checkbox" ? "checkbox-field" : ""}`}
                >
                  {field.type !== "checkbox" && (
                    <span id={`field-title-${field.key}`}>
                      {field.title}
                      {field.required && (
                        <b aria-hidden="true" className="required-mark">
                          {" "}
                          *
                        </b>
                      )}
                    </span>
                  )}
                  {field.type === "textarea" ? (
                    <textarea
                      aria-labelledby={`field-title-${field.key}`}
                      value={values[field.key] ?? ""}
                      onChange={(e) => change(field.key, e.target.value)}
                      required={field.required}
                      minLength={field.min}
                      maxLength={field.max}
                      rows={4}
                    />
                  ) : field.type === "select" ? (
                    <select
                      aria-labelledby={`field-title-${field.key}`}
                      value={values[field.key] ?? ""}
                      disabled={field.disabled}
                      required={field.required}
                      onChange={(e) => change(field.key, e.target.value)}
                    >
                      <option value="">
                        {field.required
                          ? "Sélectionner…"
                          : "Aucun / non défini"}
                      </option>
                      {field.options?.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.text}
                        </option>
                      ))}
                    </select>
                  ) : field.type === "multiselect" ? (
                    <div className="multi-options">
                      {field.options?.length ? (
                        field.options.map((option) => (
                          <label className="checkbox-label" key={option.value}>
                            <input
                              type="checkbox"
                              checked={(values[field.key] || []).includes(
                                Number(option.value),
                              )}
                              onChange={(e) =>
                                change(
                                  field.key,
                                  e.target.checked
                                    ? [
                                        ...(values[field.key] || []),
                                        Number(option.value),
                                      ]
                                    : (values[field.key] || []).filter(
                                        (id: number) =>
                                          id !== Number(option.value),
                                      ),
                                )
                              }
                            />
                            <span>{option.text}</span>
                          </label>
                        ))
                      ) : (
                        <span className="muted">
                          Sélectionnez d’abord un bâtiment ou une inspection.
                        </span>
                      )}
                    </div>
                  ) : field.type === "checkbox" ? (
                    <span className="checkbox-label">
                      <input
                        type="checkbox"
                        checked={!!values[field.key]}
                        onChange={(e) => change(field.key, e.target.checked)}
                      />
                      {field.title}
                    </span>
                  ) : (
                    <input
                      aria-labelledby={`field-title-${field.key}`}
                      type={field.type || "text"}
                      value={
                        field.type === "date"
                          ? String(values[field.key] || "").slice(0, 10)
                          : (values[field.key] ?? "")
                      }
                      disabled={field.disabled}
                      required={field.required}
                      min={field.type === "number" ? field.min : undefined}
                      max={
                        field.type === "date" && field.key === "purchase_date"
                          ? today()
                          : field.type === "number"
                            ? field.max
                            : undefined
                      }
                      minLength={
                        field.type !== "number" ? field.min : undefined
                      }
                      maxLength={
                        field.type !== "number" ? field.max : undefined
                      }
                      step={field.step || "1"}
                      onChange={(e) => change(field.key, e.target.value)}
                    />
                  )}
                  {field.hint && <small>{field.hint}</small>}
                </Wrapper>
              );
            })}
          </div>
          {error && (
            <div className="form-error" role="alert">
              {error}
            </div>
          )}
          <div className="modal-footer">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={onClose}
              disabled={busy}
            >
              Annuler
            </button>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? (
                <LoaderCircle size={17} className="spin" />
              ) : (
                <CheckCircle2 size={17} />
              )}{" "}
              {edit ? "Enregistrer les modifications" : "Enregistrer"}
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}

export function EntityForm(props: {
  kind: string;
  initial?: Partial<Entity>;
  onClose: () => void;
  onSaved?: (row: Entity) => void;
}) {
  return props.kind === "tickets" ? (
    <TicketWizard
      initial={props.initial}
      onClose={props.onClose}
      onSaved={props.onSaved}
    />
  ) : (
    <StandardEntityForm {...props} />
  );
}
