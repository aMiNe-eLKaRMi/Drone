export const labels: Record<string, string> = {
  admin: "Administrateur",
  client: "Client",
  technician: "Technicien",
  planned: "Planifiée",
  in_progress: "En cours",
  completed: "Terminée",
  cancelled: "Annulée",
  to_schedule: "À planifier",
  on_hold: "En attente",
  closed: "Clôturée",
  low: "Faible",
  medium: "Moyenne",
  high: "Élevée",
  critical: "Critique",
  to_review: "À examiner",
  confirmed: "Confirmée",
  resolved: "Résolue",
  new: "Nouveau",
  reviewed: "Examiné",
  rejected: "Rejeté",
  crack: "Fissure",
  humidity: "Humidité",
  corrosion: "Corrosion",
  detachment: "Décollement",
  erosion: "Érosion",
  other: "Autre",
  apartment: "Appartement",
  building: "Bâtiment",
  facade: "Façade",
  common: "Parties communes",
  general: "Document",
  before: "Avant",
  after: "Après",
  manual: "Saisie manuelle",
  draft: "À renseigner",
  submitted: "À valider",
  approved: "Validée",
  changes_requested: "Corrections demandées",
  roof: "Toiture",
  stairs: "Cage d’escalier",
  parking: "Parking",
  elevator: "Ascenseur",
  technical: "Local technique",
  not_proposed: "Aucun créneau proposé",
  proposed: "Créneau proposé, non confirmé",
  change_requested: "Changement demandé",
  open: "Problème ouvert",
  awaiting_confirmation: "Résolution à confirmer",
  control_required: "Visite de contrôle attendue",
  disputed: "Le problème persiste",
  legacy_unverified: "Résolution V1 à confirmer",
  missing_material: "Pièce ou matériel manquant",
  access: "Attente d’accès",
  client_response: "Attente de réponse du client",
  internal_decision: "Attente de décision interne",
  pending: "À examiner",
  accepted: "Acceptée",
  failed: "Échec d’envoi",
  sent: "Envoyé",
  expired: "Lien expiré",
  request_confirmation: "Confirmation demandée",
  confirm: "Confirmation du client",
  persists: "Persistance signalée",
  resolve: "Résolution validée",
};
export const label = (value: string) => labels[value] || value;
export const dateFr = (
  value?: string | null,
  options?: Intl.DateTimeFormatOptions,
) =>
  value
    ? new Date(
        value.includes("T")
          ? `${value}${/[Z+-]\d\d:?\d\d$|Z$/.test(value) ? "" : "Z"}`
          : `${value}T12:00:00`,
      ).toLocaleDateString(
        "fr-FR",
        options || { day: "2-digit", month: "short", year: "numeric" },
      )
    : "À définir";
export const initials = (name: string = "") =>
  name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((s) => s[0])
    .join("")
    .toUpperCase();
export const numberFr = (value = 0) =>
  new Intl.NumberFormat("fr-FR").format(value);
export const statusOptions: Record<string, string[]> = {
  inspections: ["planned", "in_progress", "completed", "cancelled"],
  anomalies: ["to_review", "confirmed", "in_progress", "resolved"],
  tickets: ["new", "reviewed", "in_progress", "resolved", "rejected"],
  interventions: [
    "to_schedule",
    "planned",
    "in_progress",
    "on_hold",
    "completed",
    "closed",
    "cancelled",
  ],
};

statusOptions.reopens = ["pending", "accepted", "rejected", "completed"];
statusOptions["email-deliveries"] = ["pending", "failed", "sent", "expired"];
