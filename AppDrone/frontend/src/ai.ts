// « Analyse intelligente » — types and pure helpers (unit tested in __tests__/ai.test.ts).

export type DefectClass = "crack" | "leakage" | "abscission" | "corrosion" | "bulge";
export type AnalysisMode = "standard" | "detailed" | "adaptive";
export type BBox = { x: number; y: number; w: number; h: number };

export type Finding = {
  id: number; class_name: DefectClass; class_label: string; description_fr: string; visual_location_fr: string;
  bbox: BBox | null; visual_cues: string[]; uncertainty: "low" | "medium" | "high" | null; origin: "model" | "manual";
  review_status: "pending" | "confirmed" | "rejected"; original_class_name: string | null; reviewer_note: string;
  anomaly_id: number | null; reviewed_at: string | null;
};
export type AnalysisResult = {
  id: number; photo_key: string; status: string; provider: string; model: string; prompt_version: string;
  mode: AnalysisMode; image_quality: { level?: string; issues?: string[] }; overall_uncertainty: string;
  needs_human_review: boolean; summary_fr: string; analyzed_at: string; processing_ms: number;
  requests_count: number; prompt_tokens: number; completion_tokens: number; findings: Finding[]; disclaimer: string;
  reference_match?: ReferenceMatch | null;
};
export type ReferenceMatch = {
  match_status: "matched" | "reference_not_found" | "environment_changed" | "view_mismatch" | "metadata_missing" | "reference_unavailable";
  point_id: string | null; reason_fr?: string; position_error_m?: number | null; orientation_error_deg?: number | null;
  view_similarity?: number | null; reference_status?: string | null; reference_mission_id?: string | null;
  reference_run_id?: string | null; reference_image?: string; reference_human_review_status?: string; reference_analysis_source?: string;
};
export const MATCH_LABEL: Record<ReferenceMatch["match_status"], string> = {
  matched: "Point reconnu, vue compatible", reference_not_found: "Point absent de la base de référence",
  environment_changed: "Environnement de simulation modifié", view_mismatch: "Cadrage incompatible avec la référence",
  metadata_missing: "Métadonnées de pose manquantes", reference_unavailable: "Base de référence indisponible",
};
export type AiPhoto = {
  key: string; source: "run"; mission_id: string; run_id: string | null; name: string;
  building_ref: string | null; facade_ref: string | null; floor_ref: string | null; point_sample: string | null;
  apartment_association: string; apartment_candidates: string[]; analysis_state: string; result_id: number | null;
  findings: number; task_error: string;
};
export type AiJob = {
  id: string; mode: AnalysisMode; scope: string; status: string; total: number; done: number; progress: number;
  counts: Record<string, number>; requests_sent: number; created_at: string; finished_at: string | null;
  errors?: { task_id: number; photo_key: string; status: string; error_code: string; error: string; attempts: number }[];
};
export type AiStatus = {
  enabled: boolean; configured: boolean; provider: string; model: string; prompt_version: string; paused_reason: string;
  provider_setting?: string; reference?: { available: boolean; points?: number; environment_version?: string; error?: string; file_sha256?: string };
  providers?: { name: string; label: string; active: boolean }[];
  worker_running: boolean; mass_threshold: number;
  limits: { requests_per_minute: number; tokens_per_minute: number; daily_requests: number; daily_tokens?: number;
    estimated_tokens_per_request: number };
  quota: { requests_today: number; tokens_today: number; rate_limited_today: number; errors_today: number;
    blocked_for_s: number; block_reason: string; requests_last_minute: number;
    provider_headers: { remaining_requests_day?: number; remaining_tokens_minute?: number; limit_requests_day?: number } };
  counts: { photos: number; analyzed: number; pending: number; with_defects: number; no_defect: number;
    needs_review: number; insufficient_quality: number; failed: number; findings_to_review: number };
  classes: { class_name: DefectClass; label: string; count: number }[];
};

export const DEFECT_CLASSES: DefectClass[] = ["crack", "leakage", "abscission", "corrosion", "bulge"];
export const CLASS_LABEL: Record<DefectClass, string> = {
  crack: "Fissure", leakage: "Infiltration / humidité", abscission: "Décollement", corrosion: "Corrosion", bulge: "Gonflement",
};
// Distinct hues, readable on photos and for common colour-vision deficiencies.
export const CLASS_COLOR: Record<DefectClass, string> = {
  crack: "#e5484d", leakage: "#3b82f6", abscission: "#f59e0b", corrosion: "#a855f7", bulge: "#14b8a6",
};
export const MODE_LABEL: Record<AnalysisMode, string> = {
  standard: "Standard — photo entière (1 requête)",
  detailed: "Détaillé — 4 zones avec recouvrement (4 requêtes)",
  adaptive: "Adaptatif — photo entière puis zones signalées (1 à 3 requêtes)",
};
export const REQUESTS_PER_PHOTO: Record<AnalysisMode, [number, number]> = { standard: [1, 1], detailed: [4, 4], adaptive: [1, 3] };

const STATE: Record<string, [string, string]> = {
  not_analyzed: ["Non analysée", "neutral"], queued: ["En file", "info"], pending: ["En attente", "info"],
  processing: ["En cours", "info"], rate_limited: ["En attente de quota", "warning"], failed: ["Échec", "danger"],
  cancelled: ["Annulée", "neutral"], completed: ["Terminée", "success"], defects_found: ["Défaut(s) candidat(s)", "danger"],
  no_defect: ["Aucun défaut visible", "success"], needs_review: ["Résultat incertain", "warning"],
  insufficient_quality: ["Photo inexploitable", "neutral"],
};
export const stateLabel = (s: string) => STATE[s]?.[0] ?? s;
export const stateTone = (s: string) => STATE[s]?.[1] ?? "neutral";
export const uncertaintyLabel = (u: string | null) =>
  u === "low" ? "faible" : u === "medium" ? "moyenne" : u === "high" ? "élevée" : "non indiquée";
export const reviewLabel = (r: Finding["review_status"]) =>
  r === "confirmed" ? "Confirmé" : r === "rejected" ? "Écarté" : "À examiner";

/** Percent CSS box of a normalised bbox, clamped to the image. */
export function boxStyle(b: BBox) {
  const c = (v: number) => Math.min(100, Math.max(0, v * 100));
  return { left: `${c(b.x)}%`, top: `${c(b.y)}%`, width: `${c(Math.min(b.w, 1 - b.x))}%`, height: `${c(Math.min(b.h, 1 - b.y))}%` };
}

/** Normalised box from two points of a drag on an element of size (w, h); null when too small. */
export function boxFromDrag(a: { x: number; y: number }, b: { x: number; y: number }, w: number, h: number): BBox | null {
  if (w <= 0 || h <= 0) return null;
  const clamp = (v: number) => Math.min(1, Math.max(0, v));
  const x0 = clamp(Math.min(a.x, b.x) / w), y0 = clamp(Math.min(a.y, b.y) / h);
  const x1 = clamp(Math.max(a.x, b.x) / w), y1 = clamp(Math.max(a.y, b.y) / h);
  if (x1 - x0 < 0.01 || y1 - y0 < 0.01) return null;
  const r = (v: number) => Math.round(v * 10000) / 10000;
  return { x: r(x0), y: r(y0), w: r(x1 - x0), h: r(y1 - y0) };
}

export function estimateRequests(mode: AnalysisMode, photos: number): string {
  const [low, high] = REQUESTS_PER_PHOTO[mode];
  return low === high ? `${low * photos}` : `${low * photos} à ${high * photos}`;
}

/** Rough duration at the configured per-minute ceilings, for the confirmation dialog. */
export function estimateMinutes(mode: AnalysisMode, photos: number, status: Pick<AiStatus, "limits">): number {
  const perMinute = Math.max(1, Math.min(status.limits.requests_per_minute,
    Math.floor(status.limits.tokens_per_minute / Math.max(1, status.limits.estimated_tokens_per_request))));
  return Math.ceil((REQUESTS_PER_PHOTO[mode][1] * photos) / perMinute);
}

/** Days needed when the daily caps (requests and tokens) are the bottleneck; 0 when it fits in one day. */
export function estimateDays(mode: AnalysisMode, photos: number, status: Pick<AiStatus, "limits">): number {
  const { daily_requests, daily_tokens, estimated_tokens_per_request } = status.limits;
  const perDay = Math.max(1, Math.min(daily_requests,
    daily_tokens ? Math.floor(daily_tokens / Math.max(1, estimated_tokens_per_request)) : daily_requests));
  const requests = REQUESTS_PER_PHOTO[mode][1] * photos;
  return requests <= perDay ? 0 : Math.ceil(requests / perDay);
}

export function estimateDuration(mode: AnalysisMode, photos: number, status: Pick<AiStatus, "limits">): string {
  const days = estimateDays(mode, photos, status);
  return days ? `environ ${days} jours (plafond journalier du fournisseur)` : `environ ${estimateMinutes(mode, photos, status)} min`;
}

export const photoTitle = (p: Pick<AiPhoto, "building_ref" | "facade_ref" | "floor_ref" | "point_sample" | "name">) => {
  const last = (v: string | null) => (v ? v.split("-").pop() : "?");
  return `${last(p.building_ref)} · ${last(p.facade_ref)} · ${last(p.floor_ref)}${p.point_sample ? ` · ${Math.round(Number(p.point_sample) * 100)} %` : ""}`;
};

export const confirmationDetail = (detail: unknown): { photos: number; estimated_requests: [number, number]; message: string } | null =>
  detail && typeof detail === "object" && (detail as { code?: string }).code === "confirmation_required"
    ? (detail as { photos: number; estimated_requests: [number, number]; message: string }) : null;
