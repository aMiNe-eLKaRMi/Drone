// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { AiAnalysisPage } from "../pages/AiAnalysisPage";
import { AiPhotoViewer } from "../pages/AiPhotoViewer";
import type { AiJob, AiPhoto, AiStatus, AnalysisResult, Finding } from "../ai";

const MISSION = "3348e5b1-0034-4311-8737-cb3cae4f30c9";
const photo = (i: number, extra: Partial<AiPhoto> = {}): AiPhoto => ({
  key: `run/${MISSION}/full_inspection_20261201_000000_1/B01_FAC1_E0${i}_p0.0625.jpg`, source: "run", mission_id: MISSION, run_id: "full_inspection_20261201_000000_1",
  name: `B01_FAC1_E0${i}_p0.0625.jpg`, building_ref: "SAADA-PREVIEW-42-B01", facade_ref: "SAADA-PREVIEW-42-B01-FAC1",
  floor_ref: `SAADA-PREVIEW-42-B01-E0${i}`, point_sample: "0.0625", apartment_association: "to_confirm",
  apartment_candidates: [], analysis_state: "not_analyzed", result_id: null, findings: 0, task_error: "", ...extra,
});
const finding = (id: number, extra: Partial<Finding> = {}): Finding => ({
  id, class_name: "crack", class_label: "Fissure", description_fr: `Fissure ${id}`, visual_location_fr: "en haut",
  bbox: { x: .1, y: .1, w: .2, h: .2 }, visual_cues: ["ligne sombre"], uncertainty: "medium", origin: "model",
  review_status: "pending", original_class_name: null, reviewer_note: "", anomaly_id: null, reviewed_at: null, ...extra,
});
const result = (findings: Finding[]): AnalysisResult => ({
  id: 7, photo_key: photo(0).key, status: "defects_found", provider: "groq", model: "qwen/qwen3.8-27b",
  prompt_version: "facade-v1.4", mode: "standard", image_quality: { level: "good", issues: ["partial_view"] },
  overall_uncertainty: "medium", needs_human_review: true, summary_fr: "Une fissure.", analyzed_at: "2026-12-04T10:00:00Z",
  processing_ms: 2100, requests_count: 1, prompt_tokens: 1400, completion_tokens: 90, findings, disclaimer: "Candidat à confirmer.",
});
const status = (extra: Partial<AiStatus> = {}): AiStatus => ({
  enabled: true, configured: true, provider: "groq", model: "qwen/qwen3.8-27b", prompt_version: "facade-v1.4",
  paused_reason: "", worker_running: true, mass_threshold: 20,
  limits: { requests_per_minute: 20, tokens_per_minute: 7000, daily_requests: 800, estimated_tokens_per_request: 2200 },
  quota: { requests_today: 3, tokens_today: 4245, rate_limited_today: 1, errors_today: 0, blocked_for_s: 0, block_reason: "",
    requests_last_minute: 1, provider_headers: { remaining_requests_day: 997, limit_requests_day: 1000, remaining_tokens_minute: 5000 } },
  counts: { photos: 3, analyzed: 1, pending: 0, with_defects: 1, no_defect: 0, needs_review: 0, insufficient_quality: 0,
    failed: 1, findings_to_review: 1 },
  classes: [{ class_name: "crack", label: "Fissure", count: 1 }, { class_name: "bulge", label: "Gonflement", count: 0 }],
  ...extra,
});
const job = (extra: Partial<AiJob> = {}): AiJob => ({
  id: "job-1", mode: "standard", scope: "photos", status: "processing", total: 2, done: 1, progress: .5,
  counts: { completed: 1, failed: 1, rate_limited: 0 }, requests_sent: 1, created_at: "2026-12-04T10:00:00Z", finished_at: null, ...extra,
});

type Route = (url: string, init: RequestInit) => unknown;
let routes: [RegExp, Route][] = [];
let calls: { method: string; url: string; body: any }[] = [];
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });

beforeEach(() => {
  calls = [];
  routes = [];
  vi.stubGlobal("fetch", vi.fn(async (input: string, init: RequestInit = {}) => {
    const url = String(input).replace(/^\/api/, "");
    const method = init.method ?? "GET";
    calls.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : null });
    if (url.startsWith("/ai/photos/image")) return new Response("jpeg", { status: 200 });
    for (const [pattern, handler] of routes) {
      if (pattern.test(`${method} ${url}`)) {
        const out = handler(url, init);
        return out instanceof Response ? out : json(out);
      }
    }
    return json({ detail: `unexpected ${method} ${url}` }, 500);
  }));
  // jsdom does not implement <dialog>.showModal()/close().
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) { this.removeAttribute("open"); };
  URL.createObjectURL = vi.fn(() => "blob:photo");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe("AiPhotoViewer", () => {
  const open = (findings: Finding[] | null, onClose = vi.fn(), onChanged = vi.fn()) => {
    routes.push([/^GET \/ai\/results/, () => ({ current: findings ? result(findings) : null,
      task: findings ? null : { status: "failed", error: "Quota Groq atteint." } })]);
    routes.push([/^POST /, () => ({ ok: true, mission_id: "abcdef1234567890" })]);
    render(<AiPhotoViewer photo={photo(0, { analysis_state: findings ? "defects_found" : "failed" })} onClose={onClose} onChanged={onChanged} />);
    return { onClose, onChanged };
  };

  it("shows a photo without result, its error, and queues an analysis in the chosen mode", async () => {
    open(null);
    expect(await screen.findByText("Cette photo n’a pas encore de résultat d’analyse.")).toBeTruthy();
    expect(screen.getByText("Quota Groq atteint.")).toBeTruthy();
    await waitFor(() => expect(document.querySelector(".ai-stage")!.innerHTML).toContain("blob:photo"));
    fireEvent.change(screen.getByLabelText("Mode"), { target: { value: "adaptive" } });
    fireEvent.click(screen.getByText("Analyser"));
    await screen.findByText("Analyse ajoutée à la file d’attente.");
    expect(calls.find((c) => c.method === "POST")).toMatchObject({ url: "/ai/jobs", body: { photo_keys: [photo(0).key], mode: "adaptive", force: false } });
  });

  it("reviews findings: confirm, reject, restore, change class, zoom and hide annotations", async () => {
    const { onChanged } = open([finding(1), finding(2, { review_status: "rejected" })]);
    await screen.findByText("Constats (2)");
    expect(screen.getAllByText("Indices : ligne sombre")).toHaveLength(2);
    expect(document.querySelectorAll("[data-testid=ai-box]").length).toBe(1);          // rejected box hidden
    fireEvent.click(screen.getByTitle("Masquer les annotations"));
    expect(document.querySelectorAll("[data-testid=ai-box]").length).toBe(0);
    fireEvent.click(screen.getByLabelText("Zoomer"));
    expect(screen.getByText("150 %")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Dézoomer"));
    expect(screen.getByText("100 %")).toBeTruthy();

    const items = screen.getAllByRole("listitem");
    fireEvent.click(within(items[0]).getByText(/Confirmer/));
    await screen.findByText("Anomalie confirmée et enregistrée.");
    expect(onChanged).toHaveBeenCalled();
    fireEvent.click(within(items[0]).getByText(/Écarter/));
    await screen.findByText("Constat écarté.");
    fireEvent.click(within(items[1]).getByText(/Rétablir/));
    await screen.findByText("Constat remis à examiner.");
    fireEvent.change(within(items[0]).getByLabelText("Classe du constat"), { target: { value: "bulge" } });
    await screen.findByText("Classe modifiée.");
    const reviews = calls.filter((c) => c.url.startsWith("/ai/findings/"));
    expect(reviews.map((c) => c.body.decision)).toEqual(["confirm", "reject", "reset", "reset"]);
    expect(reviews[3].body.class_name).toBe("bulge");
  });

  it("corrects a box by drawing and adds a manual finding", async () => {
    open([finding(1)]);
    await screen.findByText("Constats (1)");
    const stage = document.querySelector(".ai-stage") as HTMLDivElement;
    stage.getBoundingClientRect = () => ({ left: 0, top: 0, width: 1000, height: 500, right: 1000, bottom: 500, x: 0, y: 0, toJSON: () => ({}) });
    fireEvent.click(screen.getByText(/Corriger la zone/));
    expect(screen.getByText(/Tracez la zone/)).toBeTruthy();
    fireEvent.pointerDown(stage, { clientX: 100, clientY: 50 });
    fireEvent.pointerMove(stage, { clientX: 400, clientY: 250 });
    fireEvent.pointerUp(stage);
    await screen.findByText("Zone corrigée.");
    const corrected = calls.find((c) => c.url === "/ai/findings/1/review")!;
    expect(corrected.body.bbox.x).toBeCloseTo(.1) ;
    expect(corrected.body.bbox.w).toBeCloseTo(.3);

    fireEvent.click(screen.getByText(/Ajouter une anomalie manuellement/));
    fireEvent.change(screen.getByLabelText("Classe"), { target: { value: "corrosion" } });
    fireEvent.change(screen.getByLabelText("Description"), { target: { value: "Rouille sur garde-corps" } });
    fireEvent.click(screen.getByText(/Tracer la zone/));
    fireEvent.pointerDown(stage, { clientX: 500, clientY: 100 });
    fireEvent.pointerMove(stage, { clientX: 600, clientY: 200 });
    fireEvent.pointerUp(stage);
    expect(screen.getByText(/Zone tracée/)).toBeTruthy();
    fireEvent.click(screen.getByText("Ajouter"));
    await screen.findByText("Anomalie ajoutée (à confirmer).");
    const manual = calls.find((c) => c.url === "/ai/results/7/findings")!;
    expect(manual.body).toMatchObject({ class_name: "corrosion", description_fr: "Rouille sur garde-corps" });
    expect(manual.body.bbox.x).toBeCloseTo(.5);
  });

  it("proposes a revisit only after explicit confirmation, and closes with Escape", async () => {
    routes.push([/^GET \/ai\/findings\/1\/revisit-proposal/, () => ({ scope: "apartments", target_references: ["A01"],
      explanation: "Revisite de la façade.", notice: "À vérifier." })]);
    const { onClose } = open([finding(1, { review_status: "confirmed", anomaly_id: 12 })]);
    await screen.findByText("Constats (1)");
    expect(screen.getByText("Voir l’anomalie")).toBeTruthy();
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    fireEvent.click(screen.getByText("Proposer une revisite"));
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(1));
    expect(calls.some((c) => c.url === "/saada/missions/plan")).toBe(false);          // declined: nothing planned
    fireEvent.click(screen.getByText("Proposer une revisite"));
    await screen.findByText(/Revisite planifiée \(mission abcdef12\)/);
    expect(calls.find((c) => c.url === "/saada/missions/plan")!.body).toEqual({ scope: "apartments", target_references: ["A01"] });
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
  });

  it("shows API errors instead of hiding them", async () => {
    routes.push([/^GET \/ai\/results/, () => json({ detail: "Photo introuvable." }, 404)]);
    render(<AiPhotoViewer photo={photo(0)} onClose={vi.fn()} onChanged={vi.fn()} />);
    expect(await screen.findByText("Photo introuvable.")).toBeTruthy();
  });
});

describe("AiAnalysisPage", () => {
  const listing = { total: 2, items: [photo(0), photo(1, { analysis_state: "failed", task_error: "Délai dépassé." })],
    missions: [{ mission_id: MISSION, photos: 2, source: "run" }], buildings: ["SAADA-PREVIEW-42-B01"], facades: ["SAADA-PREVIEW-42-B01-FAC1"] };
  const setup = (st: Partial<AiStatus> = {}, jobs: AiJob[] = [job()]) => {
    routes.push([/^GET \/ai\/status/, () => status(st)]);
    routes.push([/^GET \/ai\/jobs\/job-1$/, () => job({ errors: [{ task_id: 1, photo_key: photo(1).key, status: "failed",
      error_code: "timeout", error: "Délai dépassé.", attempts: 3 }] })]);
    routes.push([/^GET \/ai\/jobs/, () => jobs]);
    routes.push([/^GET \/ai\/photos/, () => listing]);
    routes.push([/^GET \/ai\/results/, () => ({ current: null, task: null })]);
  };

  it("renders KPIs, quotas and classes, and launches the selection", async () => {
    setup();
    routes.push([/^POST \/ai\/jobs$/, () => ({ ...job({ status: "queued", total: 1 }), skipped_already_queued: 1 })]);
    render(<AiAnalysisPage />);
    expect(await screen.findByText("Photos disponibles")).toBeTruthy();
    expect(screen.getByText(/997 \/ 1000 requêtes restantes/)).toBeTruthy();
    expect(screen.getByText(/1 refus 429 aujourd’hui/)).toBeTruthy();
    expect(screen.getByText("Délai dépassé.")).toBeTruthy();
    const launch = screen.getByText(/Analyser la sélection/).closest("button")!;
    expect(launch.disabled).toBe(true);
    fireEvent.click(screen.getByLabelText(`Sélectionner ${photo(0).name}`));
    fireEvent.change(screen.getByLabelText("Mode"), { target: { value: "detailed" } });
    fireEvent.click(launch);
    await screen.findByText(/1 photo\(s\) ajoutée\(s\) à la file .* 1 déjà en file/);
    expect(calls.find((c) => c.method === "POST")!.body).toEqual({ mode: "detailed", scope: "photos", photo_keys: [photo(0).key] });
  });

  it("asks for confirmation before a mass analysis and sends confirm_mass only after it", async () => {
    setup();
    let attempt = 0;
    routes.push([/^POST \/ai\/jobs$/, () => (++attempt === 1
      ? json({ detail: { code: "confirmation_required", photos: 1628, estimated_requests: [1628, 1628], message: "Confirmer." } }, 409)
      : job({ status: "queued", total: 1628 }))]);
    render(<AiAnalysisPage />);
    await screen.findByText("Photos disponibles");
    fireEvent.click(screen.getByText("Toute la mission"));
    expect(await screen.findByText("Confirmer l’analyse massive")).toBeTruthy();
    expect(screen.getByText(/environ/).closest("p")!.textContent).toMatch(/1628 photos · 1628 requêtes · environ 3 jours/);
    fireEvent.click(screen.getByText("Confirmer et lancer"));
    await screen.findByText(/1628 photo\(s\) ajoutée\(s\)/);
    const posts = calls.filter((c) => c.method === "POST");
    expect(posts[0].body.confirm_mass).toBeUndefined();
    expect(posts[1].body).toMatchObject({ scope: "mission", mission_id: MISSION, confirm_mass: true });
  });

  it("cancels, retries and lists job errors; filters by building and facade", async () => {
    setup();
    routes.push([/^POST \/ai\/jobs\/job-1\/(cancel|retry)$/, () => ({ ok: true })]);
    render(<AiAnalysisPage />);
    await screen.findByText("Tâches d’analyse");
    fireEvent.click(screen.getByText("Annuler"));
    fireEvent.click(screen.getByText("Reprendre"));
    fireEvent.click(screen.getByText("Erreurs"));
    expect(await screen.findByText("Erreurs de la tâche")).toBeTruthy();
    expect(screen.getByText(/timeout — Délai dépassé. \(3 tentative/)).toBeTruthy();
    await waitFor(() => expect(calls.filter((c) => c.method === "POST").map((c) => c.url)).toEqual(
      ["/ai/jobs/job-1/cancel", "/ai/jobs/job-1/retry"]));
    fireEvent.change(screen.getByLabelText("Bâtiment"), { target: { value: "SAADA-PREVIEW-42-B01" } });
    fireEvent.change(screen.getByLabelText("Façade"), { target: { value: "SAADA-PREVIEW-42-B01-FAC1" } });
    await waitFor(() => expect(calls.some((c) => c.url.includes("facade=SAADA-PREVIEW-42-B01-FAC1"))).toBe(true));
  });

  it("explains a disabled server, a paused provider, and opens the viewer", async () => {
    setup({ enabled: false, paused_reason: "Accès refusé par Groq (HTTP 401).", worker_running: false }, []);
    routes.push([/^POST \/ai\/provider\/resume$/, () => ({ ok: true })]);
    render(<AiAnalysisPage />);
    expect(await screen.findByText(/Analyse désactivée sur ce serveur/)).toBeTruthy();
    expect(screen.getByText(/Traitement arrêté sur ce serveur/)).toBeTruthy();
    fireEvent.click(screen.getByText("Reprendre"));
    await waitFor(() => expect(calls.some((c) => c.url === "/ai/provider/resume")).toBe(true));
    fireEvent.click(screen.getByLabelText(`Ouvrir ${photo(0).name}`));
    expect(await screen.findByRole("dialog", { name: `Analyse de la photo ${photo(0).name}` })).toBeTruthy();
  });

  it("paginates, filters by state and selects or clears a whole page", async () => {
    routes.push([/^GET \/ai\/status/, () => status({ quota: { ...status().quota, blocked_for_s: 12.2, block_reason: "429 reçu" } })]);
    routes.push([/^GET \/ai\/jobs/, () => []]);
    routes.push([/^GET \/ai\/photos/, () => ({ ...listing, total: 100 })]);
    render(<AiAnalysisPage />);
    expect(await screen.findByText("1–48 / 100")).toBeTruthy();
    expect(screen.getByText(/En attente du quota \(13 s\) : 429 reçu/)).toBeTruthy();
    fireEvent.click(screen.getByText("Suivant"));
    expect(await screen.findByText("49–96 / 100")).toBeTruthy();
    fireEvent.click(screen.getByText("Précédent"));
    expect(await screen.findByText("1–48 / 100")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("État"), { target: { value: "failed" } });
    await waitFor(() => expect(calls.some((c) => c.url.includes("status=failed"))).toBe(true));
    fireEvent.click(screen.getByText("Sélectionner la page"));
    expect(screen.getByText(/Analyser la sélection \(2\)/)).toBeTruthy();
    fireEvent.click(screen.getByText(/Vider la sélection/));
    expect(screen.getByText(/Analyser la sélection \(0\)/)).toBeTruthy();
  });

  it("shows a retryable error when the status cannot be loaded", async () => {
    routes.push([/^GET /, () => json({ detail: "Le serveur est indisponible." }, 503)]);
    await act(async () => { render(<AiAnalysisPage />); });
    expect(await screen.findByText("Le serveur est indisponible.")).toBeTruthy();
  });
});
