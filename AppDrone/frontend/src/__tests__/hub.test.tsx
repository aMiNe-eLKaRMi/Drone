// @vitest-environment jsdom
// Business inspections, interventions, client and technician spaces (refonte 08/12/2026).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import type { ReactNode } from "react";
import type { Counts, InspectionSummary, InterventionSummary, Photo } from "../hub";
import { apartmentList, fmtSlot, percent, typeLabel } from "../hub";

const app = { user: { id: 1, role: "admin", name: "Lina Benali", email: "a@x" } as any, version: 0, toast: vi.fn(), refresh: vi.fn() };
vi.mock("../context", () => ({ useApp: () => app }));

const { InspectionExplorer } = await import("../pages/hub/InspectionExplorer");
const { InspectionDetail } = await import("../pages/hub/InspectionDetail");
const { InterventionDetail, InterventionsList } = await import("../pages/hub/Interventions");
const { ClientApartmentsPanel, MyProperties, NotificationsPage, TechDashboard } = await import("../pages/hub/Spaces");
const { InterventionWizard } = await import("../pages/hub/InterventionWizard");
const { ReportsPage } = await import("../pages/hub/Reports");

type Handler = (url: string, body: any) => unknown;
let routes: [RegExp, Handler][] = [];
let calls: { method: string; url: string; body: any }[] = [];
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
const on = (pattern: RegExp, handler: Handler | unknown) => routes.unshift([pattern, typeof handler === "function" ? handler as Handler : () => handler]);

beforeEach(() => {
  calls = []; routes = [];
  app.user = { id: 1, role: "admin", name: "Lina Benali", email: "a@x" };
  vi.stubGlobal("fetch", vi.fn(async (input: string, init: RequestInit = {}) => {
    const url = String(input).replace(/^\/api/, "");
    const method = init.method ?? "GET";
    const body = init.body && typeof init.body === "string" ? JSON.parse(init.body) : null;
    calls.push({ method, url, body });
    if (/\/image|\/pdf|\/preview|\/video/.test(url)) {
      const type = url.includes("/video") ? "video/mp4" : url.includes("/image") ? "image/jpeg" : "application/pdf";
      return new Response("x", { status: 200, headers: { "Content-Type": type } }); // jsdom Blob is not accepted by Response
    }
    for (const [pattern, handler] of routes) if (pattern.test(`${method} ${url}`)) {
      const out = handler(url, body); return out instanceof Response ? out : json(out);
    }
    return json({ detail: `no route ${method} ${url}` }, 404);
  }));
  vi.stubGlobal("IntersectionObserver", class { constructor(private cb: any) {} observe() { this.cb([{ isIntersecting: true }]); } disconnect() {} unobserve() {} });
  URL.createObjectURL = vi.fn(() => "blob:x"); URL.revokeObjectURL = vi.fn();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const at = (path: string, pattern: string, el: ReactNode) => render(
  <MemoryRouter initialEntries={[path]}><Routes><Route path={pattern} element={el} /><Route path="*" element={<div>ailleurs</div>} /></Routes></MemoryRouter>);

const counts = (x: Partial<Counts> = {}): Counts => ({ total: 3, validated: 1, defect: 1, no_defect: 1, to_review: 1, confirmed_defects: 0,
  validated_no_defect: 1, by_type: { crack: 1, leakage: 0, abscission: 0, corrosion: 0, bulge: 0 },
  confirmed_by_type: { crack: 0, leakage: 0, abscission: 0, corrosion: 0, bulge: 0 }, ...x });
const summary = (x: Partial<InspectionSummary> = {}): InspectionSummary => ({
  id: 7, reference: "INS-CF438240", title: "Inspection par drone — Bâtiments A & H", date: "2026-12-08", created_at: null, drone: true,
  status: "completed", buildings: [{ id: 1, code: "A", name: "A" }, { id: 8, code: "H", name: "H" }], apartments: [],
  photo_count: 3, video_count: 2, sortie_count: 2, findings_count: 1, validated_anomalies: 0, validated_count: 1,
  validation_state: "in_progress", validation_label: "Validation en cours", report: { state: "none", version: null },
  coverage: { complete: false, planned_points: 112, photographed_points: 109, planned_buildings: 2, photographed_buildings: 1, mission_status: "finished", scope: "buildings" },
  published: false, ...x });
const photo = (id: number, status: Photo["effective_status"], x: Partial<Photo> = {}): Photo => ({
  id, inspection_id: 7, business_name: `BA_F01_E0${id}_I00${id}.jpg`, building_id: 1, building_code: "A", apartment_id: null, apartment_code: null,
  floor: id, facade_code: "F01", floor_code: `E0${id}`, location: `Bâtiment A · façade 1 · étage ${id}`, sortie_index: 1,
  effective_status: status, effective_types: status === "defect" ? ["crack"] : [], validation_status: id === 2 ? "validated" : "not_validated",
  validated_at: null, validated_by: null, proposed_status: status, proposed_types: status === "defect" ? ["crack"] : [], proposed_source: "reference",
  proposed_reason: "Référence", final_status: null, final_types: [], association_status: "uncertain", apartment_candidates: ["SAADA-A-E01-A01"], ...x });
const detail = (x: any = {}) => ({ ...summary(), counts: counts(), photos: [photo(1, "defect"), photo(2, "no_defect"), photo(3, "to_review")],
  sorties: [{ index: 1, run_id: "run_1", video_state: "ready", video_reason: "" }, { index: 2, run_id: "run_2", video_state: "missing", video_reason: "Aucune vidéo" }],
  reports: [], interventions: [], residence: "Résidence Saada", redirected_from: null,
  apartment_choices: [{ id: 11, code: "A01", building_id: 1, building_code: "A", floor: 1, reference: "A-101" }], ...x });
const facets = { building: [{ value: 1, label: "Bâtiment A", count: 3 }], apartment: [], facade: [{ value: "1|F01", label: "A · Façade 1", count: 3 }],
  floor: [{ value: 1, label: "Étage 1", count: 1 }], defect: [{ value: "crack", label: "Fissure", count: 1 }], inspection: [{ value: 7, label: "x", count: 1 }],
  status: [{ value: "in_progress", label: "Validation en cours", count: 1 }] };
const iv = (x: Partial<InterventionSummary> & Record<string, any> = {}) => ({
  id: 5, reference: "INT-2026-AB", title: "Réparation — Bâtiment A (A01) : Fissure", status: "pending_confirmation", status_label: "En attente",
  late: false, start: "2026-12-11T08:00:00Z", end: "2026-12-11T10:00:00Z", date: null, building: { id: 1, code: "A" },
  apartments: [{ id: 11, code: "A01", building_id: 1, building_code: "A", floor: 1, reference: "A-101" }],
  inspection: { id: 7, title: "Inspection par drone — Bâtiment A", reference: "INS-1" }, technicians: [{ id: 3, name: "Amine Idrissi" }, { id: 4, name: "Nora Mansouri" }],
  lock_version: 2, legacy: false, responses: { total: 1, accepted: 0, pending: 1, postpone: 0 }, my_response: null, ...x });
const ivDetail = (x: any = {}) => ({ ...iv(), instructions: "Prévoir nacelle.", cancellation_reason: "", started_at: null, finished_at: null,
  anomalies: [{ ...photo(1, "defect"), types: ["crack"] }],
  slots: [{ id: 2, start: "2026-12-11T08:00:00Z", end: "2026-12-11T10:00:00Z", active: true, reason: "Report demandé", created_at: "2026-12-08T10:00:00Z",
    responses: [{ id: 9, client_id: 20, client: "Yasmine El Amrani", response: "pending", reason: "", proposed_start: null, proposed_end: null, responded_at: null, apartment_ids: [11] }] },
    { id: 1, start: "2026-12-10T08:00:00Z", end: "2026-12-10T10:00:00Z", active: false, reason: "", created_at: "2026-12-07T10:00:00Z",
    responses: [{ id: 8, client_id: 20, client: "Yasmine El Amrani", response: "postpone_requested", reason: "Absente", proposed_start: "2026-12-11T08:00:00Z", proposed_end: null, responded_at: null, apartment_ids: [11] }] }],
  history: [{ at: "2026-12-08T10:00:00Z", actor: "Lina Benali", previous: null, new: "pending_confirmation", reason: "Création" }],
  can: { respond: false, reschedule: true, start: false, complete: false, cancel: true }, ...x });

describe("helpers", () => {
  it("formats slots, apartments, types and percentages", () => {
    expect(fmtSlot(null)).toBe("Créneau non défini");
    expect(fmtSlot(null, null, "2026-11-04")).toMatch(/horaire non précisé/);
    expect(fmtSlot("2026-12-11T08:00:00Z", "2026-12-11T10:00:00Z")).toMatch(/–/);
    expect(apartmentList([{ id: 1, code: "A01", building_id: 1, building_code: "A", floor: 1, reference: "" }])).toContain("A01");
    expect(typeLabel("leakage")).toBe("Fuite");
    expect(percent(1, 3)).toBe(33);
    expect(percent(0, 0)).toBe(0);
  });
});

describe("InspectionExplorer", () => {
  it("lists business inspections, applies a filter through the API and resets it", async () => {
    on(/GET \/hub\/inspections/, (url: string) => ({ items: url.includes("building=1") ? [] : [summary()], facets, total: 1 }));
    at("/x", "/x", <InspectionExplorer variant="terrain" />);
    expect(await screen.findByText("Inspection par drone — Bâtiments A & H")).toBeTruthy();
    expect(screen.queryByText(/Planifier une inspection/)).toBeNull();
    for (const label of ["Bâtiment", "Appartement", "Statut", "Type de défaut"]) expect(screen.getByLabelText(label)).toBeTruthy();
    for (const label of ["Façade", "Étage", "Inspection"]) expect(screen.queryByLabelText(label)).toBeNull();
    fireEvent.change(screen.getByLabelText("Bâtiment"), { target: { value: "1" } });
    await waitFor(() => expect(calls.some((c) => c.url.includes("building=1"))).toBe(true));
    expect(await screen.findByText(/Aucune inspection/)).toBeTruthy();
    fireEvent.click(screen.getAllByRole("button", { name: /Réinitialiser/ })[0]);
    expect(await screen.findByText("Inspection par drone — Bâtiments A & H")).toBeTruthy();
  });
  it("paginates the terrain list by 12 and returns to page 1 when a filter changes", async () => {
    const items = Array.from({ length: 30 }, (_, i) => summary({ id: i + 1, title: `Inspection ${i + 1}` }));
    on(/GET \/hub\/inspections/, () => ({ items, facets, total: 30 }));
    at("/x", "/x", <InspectionExplorer variant="terrain" />);
    expect(await screen.findByText("Inspection 1")).toBeTruthy();
    expect(screen.queryByText("Inspection 13")).toBeNull();
    expect(screen.getByText("1–12 sur 30 résultats")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Page suivante" }));
    expect(await screen.findByText("Inspection 13")).toBeTruthy();
    expect(screen.queryByText("Inspection 1")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Page suivante" }));
    expect(await screen.findByText("Inspection 30")).toBeTruthy();
    expect(screen.getByText("Page 3 sur 3")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Bâtiment"), { target: { value: "1" } });
    expect(await screen.findByText("Page 1 sur 3")).toBeTruthy();
  });
  it("shows the API error", async () => {
    on(/GET \/hub\/inspections/, json({ detail: "Panne" }, 500));
    at("/x", "/x", <InspectionExplorer variant="client" />);
    expect(await screen.findByText(/Panne/)).toBeTruthy();
  });
});

describe("InspectionDetail", () => {
  it("shows the three galleries and validates a photo in the viewer", async () => {
    let d = detail();
    on(/GET \/hub\/inspections\/7$/, () => d);
    on(/POST \/hub\/photos\/3\/decision/, (_u: string, body: any) => {
      const p = { ...d.photos[2], effective_status: body.decision, effective_types: body.types, validation_status: "validated" };
      d = { ...d, photos: [d.photos[0], d.photos[1], p] };
      return { photo: p, counts: counts({ validated: 2, to_review: 0, defect: 2 }) };
    });
    on(/GET \/hub\/photos\/\d+\/history/, [{ id: 1, action: "anomaly_declared", actor: "Lina Benali", at: "2026-12-08T10:00:00Z", previous: { final_status: null, final_types: [], business_name: "x" }, note: "" }]);
    at("/app/inspections/7", "/app/inspections/:id", <InspectionDetail />);
    expect(await screen.findByRole("heading", { name: /Photographies avec anomalie présumée/ })).toBeTruthy();
    expect(screen.getByRole("heading", { name: /Photographies sans anomalie présumée/ })).toBeTruthy();
    expect(screen.getByRole("heading", { name: /À examiner/ })).toBeTruthy();
    expect(screen.getByText("BA_F01_E03_I003.jpg")).toBeTruthy();
    fireEvent.click(screen.getByText("BA_F01_E03_I003.jpg").closest(".hx-photo")!.querySelector(".hx-photo-open")!);
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByText("Fissure"));
    fireEvent.click(within(dialog).getByRole("button", { name: /Déclarer une anomalie/ }));
    await waitFor(() => expect(calls.some((c) => c.url === "/hub/photos/3/decision" && c.body.decision === "defect" && c.body.types.includes("crack"))).toBe(true));
    // The viewer moves on to the next photo after a decision (remounted dialog).
    fireEvent.click(await screen.findByRole("button", { name: /Historique/ }));
    expect(await screen.findByText(/Lina Benali/)).toBeTruthy();
    fireEvent.keyDown(window, { key: "Escape" });
  });
  it("bulk validation per gallery keeps proposed types and asks before saving", async () => {
    on(/GET \/hub\/inspections\/7$/, detail({ photos: [photo(1, "defect"), photo(4, "defect", { effective_types: ["leakage", "crack"] }), photo(2, "no_defect"), photo(3, "to_review")],
      counts: counts({ total: 4, defect: 2 }) }));
    on(/POST \/hub\/inspections\/7\/photos\/bulk/, { counts: counts({ validated: 3 }), photos: detail().photos, updated: 2, unchanged: 0 });
    at("/app/inspections/7", "/app/inspections/:id", <InspectionDetail />);
    await screen.findByText("BA_F01_E01_I001.jpg");
    expect((screen.getByRole("button", { name: /Publier le rapport/ }) as HTMLButtonElement).disabled).toBe(true);
    const defects = screen.getByRole("group", { name: /Validation groupée — Photographies avec anomalie présumée/ });
    // Individual selection, then select all of the section (all pages).
    fireEvent.click(screen.getByLabelText("Sélectionner BA_F01_E01_I001.jpg"));
    expect(within(defects).getByText("1 sélectionnée")).toBeTruthy();
    fireEvent.click(within(defects).getByLabelText(/Tout sélectionner/));
    expect(within(defects).getByText("2 sélectionnées")).toBeTruthy();
    fireEvent.click(within(defects).getByRole("button", { name: /Désélectionner tout/ }));
    expect(within(defects).getByText("0 sélectionnée")).toBeTruthy();
    fireEvent.click(within(defects).getByRole("button", { name: /Confirmer toutes les anomalies présumées \(2\)/ }));
    const dialog = await screen.findByRole("dialog", { name: /validation groupée/ });
    expect(within(dialog).getByText(/types proposés pour chaque photographie/)).toBeTruthy();
    expect(within(dialog).getByText(/Fuite \(1\)/)).toBeTruthy();
    expect(calls.some((c) => c.url.endsWith("/photos/bulk"))).toBe(false);
    fireEvent.click(within(dialog).getByRole("button", { name: /Valider 2 photographie/ }));
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("/photos/bulk"))?.body).toMatchObject({ decision: "defect", keep_types: true, gallery: "defect", photo_ids: [1, 4] }));
    // Normal photographs: explicit « no defect ».
    const normals = screen.getByRole("group", { name: /Photographies sans anomalie présumée/ });
    fireEvent.click(within(normals).getByRole("button", { name: /Confirmer toutes les photographies normales/ }));
    fireEvent.click(within(await screen.findByRole("dialog", { name: /validation groupée/ })).getByRole("button", { name: /Valider/ }));
    await waitFor(() => expect(calls.filter((c) => c.url.endsWith("/photos/bulk"))[1]?.body).toMatchObject({ decision: "no_defect", gallery: "no_defect" }));
    // Photos to examine need an explicit classification.
    const review = screen.getByRole("group", { name: /Validation groupée — À examiner/ });
    const applyAll = within(review).getByRole("button", { name: /Appliquer à toutes/ }) as HTMLButtonElement;
    expect(applyAll.disabled).toBe(true);
    fireEvent.change(within(review).getByLabelText("Classification à appliquer"), { target: { value: "defect" } });
    expect(applyAll.disabled).toBe(true);
    fireEvent.click(within(review).getByText("Corrosion"));
    expect(applyAll.disabled).toBe(false);
    fireEvent.click(applyAll);
    fireEvent.click(within(await screen.findByRole("dialog", { name: /validation groupée/ })).getByRole("button", { name: /Valider/ }));
    await waitFor(() => expect(calls.filter((c) => c.url.endsWith("/photos/bulk"))[2]?.body).toMatchObject({ decision: "defect", types: ["corrosion"], gallery: "to_review" }));
  });
  it("blocks the inspection validation until every photo is validated, then validates and retries on error", async () => {
    on(/GET \/hub\/inspections\/7$/, detail());
    at("/app/inspections/7", "/app/inspections/:id", <InspectionDetail />);
    const panel = await screen.findByTestId("validation-summary");
    expect((within(panel).getByRole("button", { name: /Valider l’inspection/ }) as HTMLButtonElement).disabled).toBe(true);
    expect(within(panel).getByText(/2 photographie\(s\) restent à valider/)).toBeTruthy();
    expect(within(panel).getByText("33 %")).toBeTruthy();
    cleanup();
    const ready = detail({ photos: [{ ...photo(1, "defect"), validation_status: "validated", final_status: "defect", final_types: ["crack"] }],
      counts: counts({ total: 1, validated: 1, confirmed_defects: 1, to_review: 0, validated_no_defect: 0 }), validation_state: "ready", validation_label: "Prête à être validée" });
    on(/GET \/hub\/inspections\/7$/, ready);
    let attempts = 0;
    on(/POST \/hub\/inspections\/7\/validate/, () => (++attempts === 1 ? json({ detail: "La génération du rapport PDF a échoué." }, 500)
      : { created: true, report: { version: 1 } }));
    at("/app/inspections/7", "/app/inspections/:id", <InspectionDetail />);
    const panel2 = await screen.findByTestId("validation-summary");
    expect(within(panel2).getByText("100 %")).toBeTruthy();
    fireEvent.click(within(panel2).getByRole("button", { name: /Valider l’inspection/ }));
    const dialog = await screen.findByRole("dialog", { name: /Valider définitivement/ });
    fireEvent.click(within(dialog).getByRole("button", { name: "Valider l’inspection" }));
    expect(await within(dialog).findByText(/validations sont conservées/)).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Valider l’inspection" }));
    await waitFor(() => expect(attempts).toBe(2));
    await waitFor(() => expect(app.toast).toHaveBeenCalledWith(expect.stringMatching(/rapport V1 généré/)));
  });
  it("computes only the photos a bulk decision really changes", async () => {
    const { changesFor } = await import("../pages/hub/InspectionDetail");
    const done = { ...photo(1, "defect"), validation_status: "validated", final_status: "defect", final_types: ["crack"] } as Photo;
    expect(changesFor([done, photo(4, "defect")], { decision: "defect", types: [], keepTypes: true }).map((p) => p.id)).toEqual([4]);
    expect(changesFor([done], { decision: "defect", types: ["leakage"], keepTypes: false })).toHaveLength(1);
    expect(changesFor([{ ...photo(2, "no_defect"), final_status: "no_defect" } as Photo], { decision: "no_defect", types: [], keepTypes: false })).toHaveLength(0);
  });
  it("opens the PDF preview and the intervention wizard", async () => {
    on(/GET \/hub\/inspections\/7$/, detail({ photos: [{ ...photo(1, "defect"), validation_status: "validated", final_status: "defect" }], counts: counts({ total: 1, validated: 1, confirmed_defects: 1 }),
      validation_state: "validated", report: { state: "generated", version: 1, id: 5, label: "Généré, non publié" },
      reports: [{ id: 5, version: 1, status: "generated", generated_at: "2026-12-09T10:00:00Z", published_at: null, format: "v3" }] }));
    on(/POST \/hub\/reports\/5\/publish/, { version: 1, recipients: 1 });
    on(/GET \/hub\/inspections\/7\/intervention-options/, { inspection: { id: 7, title: "T", reference: "INS-1", validated: true,
      buildings: [{ id: 1, code: "F", name: "F" }], apartments: [{ id: 11, code: "A01", building_id: 1, building_code: "F", floor: 1, reference: "F-101" }],
      clients: [{ id: 2, name: "Yasmine El Amrani" }], types: ["crack"] },
      anomalies: [{ ...photo(1, "defect"), types: ["crack"], already_in: null, client_count: 1 }], technicians: [{ id: 3, name: "Amine Idrissi", specialty: "" }, { id: 4, name: "Nora Mansouri", specialty: "" }] });
    at("/app/inspections/7", "/app/inspections/:id", <InspectionDetail />);
    await screen.findByText("BA_F01_E01_I001.jpg");
    fireEvent.click(screen.getByRole("button", { name: /Aperçu du rapport/ }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/report/preview"))).toBe(true));
    fireEvent.click(await screen.findByRole("button", { name: /Fermer l’aperçu/ }));
    expect(screen.getByText(/générée le .* · non publiée/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Publier le rapport V1/ }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url === "/hub/reports/5/publish")).toBe(true));
    fireEvent.click(screen.getAllByRole("button", { name: /Créer une intervention/ })[0]);
    expect(await screen.findByRole("dialog", { name: /Créer une intervention/ })).toBeTruthy();
  });
  it("plays a sortie video, filters a gallery and corrects an association", async () => {
    const d = detail({ sorties: [{ index: 1, run_id: "run_1", video_state: "available", video_reason: "", duration_s: 42 }] });
    on(/GET \/hub\/inspections\/7$/, d);
    on(/POST \/hub\/photos\/1\/association/, { photo: { ...d.photos[0], apartment_id: 11, apartment_code: "A01", business_name: "BA_A01_I001.jpg" }, counts: counts() });
    at("/app/inspections/7", "/app/inspections/:id", <InspectionDetail />);
    await screen.findByText("BA_F01_E01_I001.jpg");
    fireEvent.click(screen.getByRole("button", { name: "Lire la vidéo" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/sorties/1/video"))).toBe(true));
    await waitFor(() => expect(document.querySelector("[data-testid=sortie-video]")!.innerHTML).toContain("<video"));
    fireEvent.change(screen.getByLabelText(/Filtrer Photographies avec anomalie présumée/), { target: { value: "validated" } });
    expect(screen.queryByText("BA_F01_E01_I001.jpg")).toBeNull();
    fireEvent.change(screen.getByLabelText(/Filtrer Photographies avec anomalie présumée/), { target: { value: "all" } });
    fireEvent.click(screen.getByText("BA_F01_E01_I001.jpg").closest(".hx-photo")!.querySelector(".hx-photo-open")!);
    fireEvent.change(await screen.findByLabelText("Appartement associé"), { target: { value: "11" } });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("/association"))?.body.apartment_id).toBe(11));
    fireEvent.keyDown(window, { key: "ArrowRight" });
    fireEvent.keyDown(window, { key: "ArrowLeft" });
    fireEvent.click(screen.getAllByRole("button", { name: /Télécharger/ })[0]);
  });
  it("puts a validated photo back to « Non validée »", async () => {
    const d = detail({ photos: [{ ...photo(2, "no_defect"), final_status: "no_defect" }] });
    on(/GET \/hub\/inspections\/7$/, d);
    on(/POST \/hub\/photos\/2\/decision/, { photo: { ...d.photos[0], final_status: null, validation_status: "not_validated" }, counts: counts() });
    at("/app/inspections/7", "/app/inspections/:id", <InspectionDetail />);
    fireEvent.click((await screen.findByText("BA_F01_E02_I002.jpg")).closest(".hx-photo")!.querySelector(".hx-photo-open")!);
    fireEvent.click(await screen.findByRole("button", { name: /Remettre en « Non validée »/ }));
    await waitFor(() => expect(calls.find((c) => c.url === "/hub/photos/2/decision")?.body.decision).toBe("reset"));
  });
  it("reports an inaccessible inspection", async () => {
    on(/GET \/hub\/inspections\/9$/, json({ detail: "Inspection introuvable" }, 404));
    at("/app/inspections/9", "/app/inspections/:id", <InspectionDetail />);
    expect(await screen.findByText(/Inspection introuvable/)).toBeTruthy();
  });
});

describe("InterventionWizard", () => {
  it("walks the four steps and posts photos, technicians and slot", async () => {
    on(/GET \/hub\/inspections\/7\/intervention-options/, { inspection: { id: 7, title: "T", reference: "INS-1", validated: true,
      buildings: [{ id: 1, code: "F", name: "F" }], apartments: [{ id: 11, code: "A01", building_id: 1, building_code: "F", floor: 1, reference: "F-101" }],
      clients: [{ id: 2, name: "Yasmine El Amrani" }], types: ["crack"] },
      anomalies: [{ ...photo(1, "defect"), types: ["crack"], already_in: null, client_count: 1 }],
      technicians: [{ id: 3, name: "Amine Idrissi", specialty: "Étanchéité" }, { id: 4, name: "Nora Mansouri", specialty: "" }] });
    on(/POST \/hub\/interventions$/, { id: 99, reference: "INT-1", clients_notified: 1 });
    const created = vi.fn();
    render(<InterventionWizard inspectionId={7} onClose={vi.fn()} onCreated={created} />);
    // The chosen inspection prefills its scope and its untreated confirmed anomalies.
    expect(await screen.findByText("Yasmine El Amrani")).toBeTruthy();
    expect(screen.getByText("F·A01")).toBeTruthy();
    expect(((await screen.findByText("BA_F01_E01_I001.jpg")).closest("label")!.querySelector("input") as HTMLInputElement).checked).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: /Continuer/ }));
    fireEvent.click(screen.getByLabelText("Amine Idrissi")); fireEvent.click(screen.getByLabelText("Nora Mansouri"));
    fireEvent.click(screen.getByRole("button", { name: /Continuer/ }));
    fireEvent.change(screen.getByLabelText(/Instructions/), { target: { value: "Prévoir nacelle" } });
    fireEvent.change(screen.getByLabelText(/Fin prévue/), { target: { value: "end" } });
    fireEvent.change(screen.getByLabelText(/Fin prévue/), { target: { value: "duration" } });
    fireEvent.click(screen.getByRole("button", { name: /Continuer/ }));
    expect(screen.getByText(/Amine Idrissi, Nora Mansouri/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Enregistrer et envoyer/ }));
    await waitFor(() => expect(created).toHaveBeenCalledWith(99));
    const body = calls.find((c) => c.method === "POST" && c.url === "/hub/interventions")!.body;
    expect(body).toMatchObject({ inspection_id: 7, photo_ids: [1], technician_ids: [3, 4], duration_minutes: 120, instructions: "Prévoir nacelle" });
  });
});

describe("Interventions", () => {
  it("chooses an inspection in a modal and continues in the creation wizard", async () => {
    on(/GET \/hub\/interventions$/, []);
    on(/GET \/hub\/intervention-candidates/, [
      { id: 7, reference: "INS-1", title: "Inspection Bâtiment F", date: "2026-12-08", state: "validated", state_label: "Validée", confirmed: 2, available: 2,
        buildings: [{ id: 1, code: "F", name: "F" }], apartments: [{ id: 11, code: "A01", building_id: 1, building_code: "F", floor: 1, reference: "F-101" }],
        clients: [{ id: 2, name: "Yasmine El Amrani" }], types: ["crack"] },
      { id: 8, reference: "INS-2", title: "Inspection Bâtiment H", date: "2026-12-07", state: "published", state_label: "Rapport publié", confirmed: 1, available: 1,
        buildings: [{ id: 2, code: "H", name: "H" }], apartments: [], clients: [], types: ["leakage"] },
      { id: 9, reference: "INS-3", title: "Déjà traitée", date: null, state: "validated", state_label: "Validée", confirmed: 1, available: 0,
        buildings: [{ id: 2, code: "H", name: "H" }], apartments: [], clients: [], types: ["leakage"] },
    ]);
    on(/GET \/hub\/inspections\/7\/intervention-options/, { inspection: { id: 7, title: "Inspection Bâtiment F", reference: "INS-1", validated: true,
      buildings: [{ id: 1, code: "F", name: "F" }], apartments: [], clients: [{ id: 2, name: "Yasmine El Amrani" }], types: ["crack"] },
      anomalies: [], technicians: [] });
    at("/app/interventions", "/app/interventions", <InterventionsList />);
    fireEvent.click(await screen.findByRole("button", { name: /Choisir une inspection/ }));
    const dialog = await screen.findByRole("dialog", { name: "Choisir une inspection" });
    expect(await within(dialog).findByText("Inspection Bâtiment F")).toBeTruthy();
    expect(within(dialog).queryByText("Déjà traitée")).toBeNull();
    fireEvent.change(within(dialog).getByLabelText("Bâtiment"), { target: { value: "2" } });
    expect(within(dialog).queryByText("Inspection Bâtiment F")).toBeNull();
    fireEvent.change(within(dialog).getByLabelText("Bâtiment"), { target: { value: "" } });
    fireEvent.change(within(dialog).getByLabelText("Rechercher une inspection"), { target: { value: "INS-1" } });
    expect(within(dialog).queryByText("Inspection Bâtiment H")).toBeNull();
    const confirm = within(dialog).getByRole("button", { name: /Confirmer l’inspection/ }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    fireEvent.click(within(dialog).getByRole("radio", { name: /INS-1/ }));
    fireEvent.click(confirm);
    expect(await screen.findByRole("dialog", { name: /Créer une intervention/ })).toBeTruthy();
    expect(screen.queryByRole("dialog", { name: "Choisir une inspection" })).toBeNull();
    await waitFor(() => expect(calls.some((c) => c.url === "/hub/inspections/7/intervention-options")).toBe(true));
  });
  it("filters the list by status tab", async () => {
    on(/GET \/hub\/interventions$/, [iv(), iv({ id: 6, title: "Terminée X", status: "completed" }), iv({ id: 7, title: "Retard Y", status: "planned", late: true })]);
    at("/i", "/i", <InterventionsList />);
    expect(await screen.findByText(/Réparation — Bâtiment A/)).toBeTruthy();
    expect(screen.queryByText("Terminée X")).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: /Terminées/ }));
    expect(screen.getByText("Terminée X")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: /En retard/ }));
    expect(screen.getByText("Retard Y")).toBeTruthy();
  });
  it("admin sees slot history and reschedules", async () => {
    on(/GET \/hub\/interventions\/5$/, ivDetail());
    on(/POST \/hub\/interventions\/5\/reschedule/, ivDetail());
    at("/app/interventions/5", "/app/interventions/:id", <InterventionDetail />);
    expect(await screen.findByText("Créneau précédent")).toBeTruthy();
    expect(screen.getByText(/Motif : Absente/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Modifier le rendez-vous/ }));
    const dialog = screen.getByRole("dialog");
    const future = new Date(Date.now() + 5 * 86400000); const p = (n: number) => String(n).padStart(2, "0");
    fireEvent.change(dialog.querySelector("input[type=datetime-local]")!, { target: { value: `${future.getFullYear()}-${p(future.getMonth() + 1)}-${p(future.getDate())}T10:00` } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Envoyer" }));
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("/reschedule"))?.body.lock_version).toBe(2));
  });
  it("technician cancels only with a reason", async () => {
    app.user = { id: 3, role: "technician", name: "Amine Idrissi", email: "t@x" };
    on(/GET \/hub\/interventions\/5$/, ivDetail({ status: "planned", can: { respond: false, reschedule: false, start: true, complete: false, cancel: true } }));
    on(/POST \/hub\/interventions\/5\/status/, (_u: string, b: any) => ivDetail({ status: b.action === "start" ? "in_progress" : "cancelled", can: { respond: false, reschedule: false, start: false, complete: false, cancel: false } }));
    at("/app/interventions/5", "/app/interventions/:id", <InterventionDetail />);
    fireEvent.click(await screen.findByRole("button", { name: /^Annuler$/ }));
    const confirm = screen.getByRole("button", { name: /Confirmer l’annulation/ }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    fireEvent.change(screen.getByRole("dialog").querySelector("textarea")!, { target: { value: "Accès impossible au toit" } });
    fireEvent.click(confirm);
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("/status"))?.body).toMatchObject({ action: "cancel", reason: "Accès impossible au toit" }));
    expect(screen.queryByRole("button", { name: /Modifier le rendez-vous/ })).toBeNull();
  });
  it("client accepts or asks for a postponement", async () => {
    app.user = { id: 20, role: "client", name: "Yasmine El Amrani", email: "c@x" };
    const d = ivDetail({ can: { respond: true, reschedule: false, start: false, complete: false, cancel: false } });
    on(/GET \/hub\/interventions\/5$/, d);
    on(/POST \/hub\/interventions\/5\/respond/, d);
    at("/app/interventions/5", "/app/interventions/:id", <InterventionDetail />);
    fireEvent.click(await screen.findByRole("button", { name: /Accepter le rendez-vous/ }));
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("/respond"))?.body.response).toBe("accept"));
    fireEvent.click(screen.getByRole("button", { name: /Demander un report/ }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(dialog.querySelector("textarea")!, { target: { value: "Absente ce jour" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Envoyer" }));
    await waitFor(() => expect(calls.filter((c) => c.url.endsWith("/respond")).pop()?.body).toMatchObject({ response: "postpone", reason: "Absente ce jour" }));
    expect(screen.queryByText("Instructions")).toBeNull();
  });
});

describe("Spaces", () => {
  it("technician dashboard shows exclusive categories with numbers and percentages", async () => {
    app.user = { id: 3, role: "technician", name: "Amine Idrissi", email: "t@x" };
    on(/GET \/hub\/technician\/stats/, { total: 4, statuses: { completed: 2, in_progress: 1, planned: 1, cancelled: 0 }, late: 1,
      chart: { completed: 2, in_progress: 1, late: 1, planned: 0, cancelled: 0 }, next: [iv({ status: "planned" })] });
    at("/", "/", <TechDashboard />);
    const legend = await screen.findByRole("table");
    const rows = within(legend).getAllByRole("row");
    expect(rows).toHaveLength(5);
    expect(rows[0].textContent).toMatch(/Terminées.*2.*50 %/);
    expect(rows[3].textContent).toMatch(/En retard.*1.*25 %/);
    fireEvent.mouseEnter(rows[0]);
    expect(screen.getByText(/Réparation — Bâtiment A/)).toBeTruthy();
  });
  it("client properties and the empty state", async () => {
    app.user = { id: 20, role: "client", name: "Yasmine El Amrani", email: "c@x" };
    on(/GET \/hub\/me\/properties/, [{ id: 11, code: "A01", display_code: "A01", reference: "A-101", floor: 1, floor_label: "étage 1", surface: 85, rooms: 3,
      building: { id: 1, code: "A", name: "A", residence: "Les Jardins" }, last_inspection: { id: 7, title: "T", date: "2026-12-08" },
      next_intervention: { id: 5, title: "R", start: "2026-12-11T08:00:00Z", status: "planned" } }]);
    at("/", "/", <MyProperties />);
    expect(await screen.findByRole("heading", { name: "Mes biens" })).toBeTruthy();
    expect(screen.getByText(/Bâtiment A · Appartement A01/)).toBeTruthy();
    cleanup(); on(/GET \/hub\/me\/properties/, []);
    at("/", "/", <MyProperties />);
    expect(await screen.findByText("Aucun bien associé")).toBeTruthy();
  });
  it("admin edits the apartments associated with a client", async () => {
    const owned = { id: 11, code: "A01", display_code: "A01", reference: "A-101", floor: 1, floor_label: "étage 1", surface: null, rooms: null,
      building: { id: 1, code: "A", name: "A", residence: "R" }, last_inspection: null, next_intervention: null, link: "owner", owner: null };
    on(/GET \/hub\/clients\/20\/apartments/, [owned]);
    on(/GET \/hub\/apartments\/search/, { items: [{ id: 12, code: "A02", reference: "A-102", floor: 1, floor_label: "étage 1", building: { id: 1, code: "A", name: "A" }, owner: null, associated_clients: [] }],
      buildings: [{ id: 1, code: "A", name: "A", residence: "R" }] });
    on(/POST \/hub\/clients\/20\/apartments/, { added: [12], removed: [], apartments: [owned] });
    at("/", "/", <ClientApartmentsPanel clientId={20} />);
    fireEvent.click(await screen.findByRole("button", { name: /Modifier les appartements associés/ }));
    fireEvent.click(await screen.findByLabelText("Bâtiment A · A02"));
    expect(screen.getByText(/A · A01 · propriétaire/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Enregistrer les associations/ }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body.apartment_ids).toEqual([12]));
  });
  it("notifications: unread filter, mark one and mark all", async () => {
    app.user = { id: 20, role: "client", name: "Yasmine El Amrani", email: "c@x" };
    on(/GET \/hub\/notifications/, { unread: 1, items: [
      { id: 1, title: "Nouveau rendez-vous", body: "Créneau proposé", category: "intervention_proposed", link: "", read: false, created_at: "2026-12-08T10:00:00Z" },
      { id: 2, title: "Rapport disponible", body: "V1", category: "report_available", link: "", read: true, created_at: "2026-12-07T10:00:00Z" }] });
    on(/POST \/hub\/notifications/, { ok: true });
    at("/", "/", <NotificationsPage />);
    expect(await screen.findByText("Nouveau rendez-vous")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Non lues uniquement/ }));
    expect(screen.queryByText("Rapport disponible")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Marquer comme lue" }));
    await waitFor(() => expect(calls.some((c) => c.url === "/hub/notifications/1/read")).toBe(true));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /Tout marquer comme lu/ })); });
    await waitFor(() => expect(calls.some((c) => c.url === "/hub/notifications/read-all")).toBe(true));
  });
});

describe("ReportsPage", () => {
  const row = (x: any = {}) => ({ id: 5, version: 1, status: "generated", status_label: "Généré, non publié", published: false, format: "v3",
    title: "Rapport d’inspection — Bâtiment A", inspection: { id: 7, reference: "INS-1", title: "Bâtiment A" },
    buildings: [{ id: 1, code: "A", name: "A" }], apartments: [{ id: 11, code: "A01", building_id: 1, building_code: "A", floor: 1, reference: "A-101" }],
    generated_at: "2026-12-09T10:00:00Z", published_at: null, anomalies: 3, latest: true, can_publish: true, ...x });
  it("paginates reports by 10 and resets the page with the tab", async () => {
    const rows = Array.from({ length: 23 }, (_, i) => row({ id: 100 + i, inspection: { id: 100 + i, reference: `INS-P${i + 1}`, title: "X" } }));
    on(/GET \/hub\/reports$/, () => rows);
    at("/app/reports", "/app/reports", <ReportsPage />);
    expect(await screen.findByText("INS-P1 · Version 1")).toBeTruthy();
    expect(screen.queryByText("INS-P11 · Version 1")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Page suivante" }));
    expect(await screen.findByText("INS-P11 · Version 1")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Page suivante" }));
    expect(await screen.findByText("21–23 sur 23 résultats")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: /À publier/ }));
    expect(await screen.findByText("1–10 sur 23 résultats")).toBeTruthy();
  });
  it("lists automatic reports with their actions, publishes and regenerates", async () => {
    let rows = [row(), row({ id: 4, version: 2, status: "outdated", status_label: "À actualiser", published: true, can_publish: false,
      inspection: { id: 8, reference: "INS-2", title: "B" }, published_at: "2026-12-08T09:00:00Z" })];
    on(/GET \/hub\/reports$/, () => rows);
    on(/POST \/hub\/reports\/5\/publish/, () => { rows = [row({ status: "published", status_label: "Publié", published: true, can_publish: false }), rows[1]]; return { version: 1, recipients: 2 }; });
    on(/POST \/hub\/inspections\/8\/validate/, { created: true, report: { version: 3 } });
    at("/app/reports", "/app/reports", <ReportsPage />);
    const card = (await screen.findByText("INS-1 · Version 1")).closest("li") as HTMLElement;
    expect(within(card).getByText("A·A01")).toBeTruthy();
    expect(within(card).getByText("3")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Nouveau rapport|Créer/ })).toBeNull();
    fireEvent.click(within(card).getByRole("button", { name: /Publier/ }));
    await waitFor(() => expect(app.toast).toHaveBeenCalledWith(expect.stringMatching(/V1 publié · 2 client/)));
    const outdated = screen.getByText("INS-2 · Version 2").closest("li") as HTMLElement;
    fireEvent.click(within(outdated).getByRole("button", { name: /Régénérer/ }));
    await waitFor(() => expect(calls.some((c) => c.url === "/hub/inspections/8/validate")).toBe(true));
    fireEvent.click(within(outdated).getByRole("button", { name: /Consulter/ }));
    expect(await screen.findByRole("dialog", { name: "Rapport PDF" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Fermer le rapport" }));
    fireEvent.click(within(outdated).getByRole("button", { name: /Télécharger le PDF/ }));
    await waitFor(() => expect(calls.filter((c) => c.url.startsWith("/hub/reports/4/pdf")).length).toBe(2));
    fireEvent.click(screen.getByRole("tab", { name: /À actualiser/ }));
    expect(screen.queryByText("INS-1 · Version 1")).toBeNull();
    expect(within(screen.getByRole("link", { name: "Voir l’inspection" }).closest("li")!).getByText("INS-2 · Version 2")).toBeTruthy();
  });
  it("shows an empty state and errors", async () => {
    on(/GET \/hub\/reports$/, []);
    at("/app/reports", "/app/reports", <ReportsPage />);
    expect(await screen.findByText(/apparaîtra ici automatiquement/)).toBeTruthy();
    cleanup();
    on(/GET \/hub\/reports$/, json({ detail: "Accès refusé" }, 403));
    at("/app/reports", "/app/reports", <ReportsPage />);
    expect(await screen.findByText(/Accès refusé/)).toBeTruthy();
  });
});
