// Shared types and helpers of the business inspection / intervention pages.
import { useEffect, useState } from "react";
import { api } from "./api";

export type Option = { value: number | string; label: string; count: number };
export type Facets = Record<"building" | "apartment" | "facade" | "floor" | "defect" | "inspection" | "status", Option[]>;
export type BuildingRef = { id: number; code: string | null; name: string; reference?: string | null };
export type ApartmentRef = { id: number; code: string; building_id: number; building_code: string | null; floor: number; reference: string };

export type InspectionSummary = {
  id: number;
  reference: string;
  title: string;
  date: string | null;
  created_at: string | null;
  drone: boolean;
  status: string;
  buildings: BuildingRef[];
  apartments: ApartmentRef[];
  photo_count: number;
  video_count: number;
  sortie_count: number;
  findings_count: number;
  validated_anomalies: number;
  validated_count: number;
  validation_state: "no_photos" | "to_validate" | "in_progress" | "ready" | "validated" | "published";
  validation_label: string;
  report: {
    state: "none" | "generated" | "published" | "outdated"; version: number | null; id?: number; label?: string;
    generated_at?: string | null; published_at?: string | null; published?: boolean; last_published_version?: number | null;
  };
  validated_at?: string | null;
  validated_by?: string | null;
  coverage: {
    complete: boolean | null;
    planned_points: number | null;
    photographed_points: number | null;
    planned_buildings: number;
    photographed_buildings: number;
    mission_status: string | null;
    scope: string | null;
  };
  published: boolean;
  matching_photos?: number;
};

export type Photo = {
  id: number;
  inspection_id: number;
  business_name: string;
  building_id: number;
  building_code: string | null;
  apartment_id: number | null;
  apartment_code: string | null;
  floor: number | null;
  facade_code: string | null;
  floor_code: string | null;
  location: string;
  sortie_index: number;
  effective_status: "defect" | "no_defect" | "to_review";
  effective_types: string[];
  validation_status: "validated" | "not_validated";
  validated_at: string | null;
  validated_by: string | null;
  association_status?: string;
  apartment_candidates?: string[];
  proposed_status?: string;
  proposed_types?: string[];
  proposed_source?: string;
  proposed_reason?: string;
  final_status?: string | null;
  final_types?: string[];
  note?: string;
  original_filename?: string;
  image_sha256?: string;
  types?: string[];
};

export type Counts = {
  total: number;
  validated: number;
  defect: number;
  no_defect: number;
  to_review: number;
  confirmed_defects: number;
  validated_no_defect: number;
  by_type: Record<string, number>;
  confirmed_by_type: Record<string, number>;
};

export type InterventionSummary = {
  id: number;
  date?: string | null;
  reference: string;
  title: string;
  status: string;
  status_label: string;
  late: boolean;
  start: string | null;
  end: string | null;
  building: { id: number; code: string | null };
  apartments: ApartmentRef[];
  inspection: { id: number; title: string; reference: string } | null;
  technicians: { id: number; name: string }[];
  lock_version: number;
  legacy: boolean;
  responses: { total: number; accepted: number; pending: number; postpone: number } | null;
  my_response?: ResponseRow | null;
};

export type ResponseRow = {
  id: number;
  client_id: number;
  client: string | null;
  response: "pending" | "accepted" | "postpone_requested";
  reason: string;
  proposed_start: string | null;
  proposed_end: string | null;
  responded_at: string | null;
  apartment_ids: number[];
};

export const DEFECT_TYPES: { value: string; label: string; en: string }[] = [
  { value: "crack", label: "Fissure", en: "crack" },
  { value: "leakage", label: "Fuite", en: "leakage" },
  { value: "abscission", label: "Décollement", en: "abscission" },
  { value: "corrosion", label: "Corrosion", en: "corrosion" },
  { value: "bulge", label: "Gonflement", en: "bulge" },
];
export const typeLabel = (t: string) => DEFECT_TYPES.find((d) => d.value === t)?.label || t;

export const PHOTO_STATUS: Record<string, string> = {
  defect: "Anomalie présumée",
  no_defect: "Sans anomalie",
  to_review: "À examiner",
};
export const SOURCE_LABEL: Record<string, string> = {
  reference: "Référentiel de simulation",
  none: "Aucune proposition",
};
export const INTERVENTION_STATUS: Record<string, string> = {
  pending_confirmation: "En attente de confirmation",
  postpone_requested: "Report demandé",
  planned: "Planifiée",
  in_progress: "En cours",
  completed: "Terminée",
  cancelled: "Annulée",
};

const dateFmt = new Intl.DateTimeFormat("fr-FR", { day: "2-digit", month: "short", year: "numeric" });
const dateTimeFmt = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
const timeFmt = new Intl.DateTimeFormat("fr-FR", { hour: "2-digit", minute: "2-digit" });

export function fmtDate(value?: string | null) {
  if (!value) return "—";
  const d = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  return Number.isNaN(d.getTime()) ? value : dateFmt.format(d);
}
export function fmtDateTime(value?: string | null) {
  if (!value) return "—";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : dateTimeFmt.format(d);
}
export function fmtTime(value?: string | null) {
  if (!value) return "";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "" : timeFmt.format(d);
}
export function fmtSlot(start?: string | null, end?: string | null, day?: string | null) {
  if (!start) return day ? `${fmtDate(day)} (horaire non précisé)` : "Créneau non défini";
  return `${fmtDateTime(start)}${end ? ` – ${fmtTime(end)}` : ""}`;
}
/** Value for <input type="datetime-local"> in the browser's time zone. */
export function toLocalInput(value?: string | null) {
  const d = value ? new Date(value) : new Date(Date.now() + 2 * 86400000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
/** datetime-local value → ISO with the browser offset (the API stores UTC). */
export function fromLocalInput(value: string) {
  return new Date(value).toISOString();
}

export const buildingList = (items: BuildingRef[]) =>
  items.length ? items.map((b) => b.code || b.name).join(", ") : "—";
export const apartmentList = (items: ApartmentRef[]) =>
  items.length ? items.map((a) => `${a.building_code ?? ""}·${a.code}`).join(", ") : "—";

/** Authenticated image object URL; ``null`` path = nothing loaded. */
const blobCache = new Map<string, string>();
export function useHubImage(path: string | null) {
  const [url, setUrl] = useState(() => (path && blobCache.get(path)) || "");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!path) return;
    const cached = blobCache.get(path);
    if (cached) {
      setUrl(cached);
      return;
    }
    let active = true;
    setError("");
    api<Blob>(path, { headers: { Accept: "application/octet-stream" } })
      .then((blob) => {
        const objectUrl = URL.createObjectURL(blob);
        if (blobCache.size > 400) {
          const [first] = blobCache.keys();
          URL.revokeObjectURL(blobCache.get(first)!);
          blobCache.delete(first);
        }
        blobCache.set(path, objectUrl);
        if (active) setUrl(objectUrl);
      })
      .catch((e: Error) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [path]);
  return { url, error };
}

export function percent(part: number, total: number) {
  return total ? Math.round((part / total) * 100) : 0;
}
