import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { login, sessionToken } from "./saada-helpers";

const evidenceDir = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_app_audit_20261128";
fs.mkdirSync(evidenceDir, { recursive: true });

async function chooseScope(page: Page, title: string) {
  await page.getByRole("radio", { name: new RegExp(title) }).click();
}

async function planAndWait(page: Page) {
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  // Terminal verdict: a launchable plan or a visible planning error.
  const launch = page.getByRole("button", { name: "Lancer l’inspection" });
  const failure = page.locator(".saada-inline-error, [role=alert]").filter({ hasText: /plan|route|échec|Erreur/i });
  await expect.poll(async () => (await launch.isVisible()) ? "ready" :
    (await failure.count()) ? `failed: ${await failure.first().innerText()}` : "pending",
    { timeout: 10 * 60_000, intervals: [3_000] }).toBe("ready");
}

test("planification par appartements : portée réelle affichée et plan calculé", async ({ page }) => {
  test.setTimeout(15 * 60_000);
  await login(page);
  await page.goto("/app/inspections");
  await chooseScope(page, "Appartements");
  const filters = page.locator(".saada-filters");
  await filters.getByLabel("Bâtiment").selectOption("SAADA-PREVIEW-42-B03");
  await filters.getByLabel("Étage").selectOption("1");
  const boxes = page.locator(".saada-apartment-list input[type=checkbox]");
  await boxes.nth(0).check();
  await boxes.nth(1).check();
  const notice = page.getByTestId("apartment-scope-notice");
  // Since 29 Nov: only the selected units' own facade cells, never the floor.
  await expect(notice).toContainText("Seules les surfaces extérieures de chaque logement choisi");
  await expect(notice).not.toContainText("toutes les vues de façade");
  console.log("APARTMENT_NOTICE", (await notice.innerText()).replace(/\s+/g, " "));
  await planAndWait(page);
  await expect(page.getByTestId("apartment-plan-scope")).toContainText("Façade");
  await page.screenshot({ path: path.join(evidenceDir, "01-plan-appartements.png") });
  console.log("PLAN_SUMMARY", (await page.locator(".saada-launchbar").innerText()).replace(/\s+/g, " ").slice(0, 400));
});

test("vol court : double clic, vol concurrent refusé, suivi 3D, arrêt et retour au H", async ({ page }) => {
  test.setTimeout(60 * 60_000);
  await login(page);
  await page.goto("/app/inspections");
  await chooseScope(page, "Bâtiments");
  // The list shows building labels (« Bâtiment C »), not source references
  // (30 Nov 2026): resolve the label of B03 through the API.
  const treeToken = await sessionToken(page);
  const tree = await (await page.request.get("/api/saada/tree", { headers: { Authorization: `Bearer ${treeToken}` } })).json();
  const b03 = tree.buildings.find((b: any) => b.reference === "SAADA-PREVIEW-42-B03");
  await page.locator(".saada-target").filter({ has: page.locator("strong", { hasText: new RegExp(`^${b03.label || b03.reference}$`) }) })
    .locator("input[type=checkbox]").check();
  await planAndWait(page);
  const token = await sessionToken(page);
  const auth = { Authorization: `Bearer ${token}` };
  const list = async () => (await page.request.get("/api/saada/missions", { headers: auth })).json();
  const missions: any[] = await list();
  const planned = missions.filter((m: any) => m.status === "planned");
  const mine = planned[0];
  // Double clic sur « Lancer l’inspection ».
  const startResponses: number[] = [];
  page.on("response", r => { if (r.request().method() === "POST" && /\/missions\/[^/]+\/start$/.test(r.url())) startResponses.push(r.status()); });
  await page.getByRole("button", { name: "Lancer l’inspection" }).dblclick();
  await expect.poll(async () => (await list()).filter((m: any) => ["queued", "running"].includes(m.status)).length,
    { timeout: 60_000 }).toBe(1);
  console.log("START_RESPONSES", JSON.stringify(startResponses));
  // Un second vol pendant le premier doit être refusé côté serveur.
  const other = planned.find((m: any) => m.mission_id !== mine?.mission_id);
  if (other) {
    const r = await page.request.post(`/api/saada/missions/${other.mission_id}/start`, { headers: auth, failOnStatusCode: false });
    console.log("CONCURRENT_START", r.status());
    // The executor serialises flights: a second start is refused or queued,
    // never flown at the same time; a queued mission is cancelled here.
    const states = (await list()).map((m: any) => m.status);
    expect(states.filter((x: string) => ["running", "stop_requested"].includes(x)).length).toBeLessThanOrEqual(1);
    if (r.status() < 400) {
      const cancel = await page.request.post(`/api/saada/missions/${other.mission_id}/stop`, { headers: auth });
      const body = await cancel.json();
      console.log("QUEUED_CANCELLED", body.status, body.executor?.error);
      expect(body.executor?.error).toBe("operator_stop_before_first_sortie");
    }
  }
  const active = (await list()).find((m: any) => ["queued", "running"].includes(m.status));
  const snap = async () => (await page.request.get(`/api/saada/missions/${active.mission_id}`, { headers: auth })).json();
  await page.goto("about:blank");
  // Première photo validée, puis capture du suivi 3D.
  await expect.poll(async () => {
    const s = await snap();
    return (s.executor?.runs || []).reduce((n: number, r: any) => n + (r.frames?.length || 0), 0) + (s.executor?.flight?.captured || 0);
  }, { timeout: 25 * 60_000, intervals: [15_000] }).toBeGreaterThan(0);
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${active.mission_id}"]`).click().catch(() => undefined);
  await page.waitForTimeout(5_000);
  await page.screenshot({ path: path.join(evidenceDir, "02-vol-suivi-3d.png") });
  console.log("FLIGHT_PANEL", (await page.locator(".saada-statusline, .saada-mission-grid").allInnerTexts()).join(" | ").replace(/\s+/g, " ").slice(0, 400));
  await page.getByRole("button", { name: "Arrêter et revenir au H" }).click();
  await page.goto("about:blank");
  await expect.poll(async () => {
    const s = await snap();
    const latest = (s.executor?.runs || []).slice(-1)[0];
    const st = latest?.run_status;
    return st ? `${st.landing_result?.status}:${st.disarm_confirmed}` : "pending";
  }, { timeout: 20 * 60_000, intervals: [15_000] }).toMatch(/^(landed_on_H|outside_H):/);
  const final = await snap();
  const st = (final.executor?.runs || []).slice(-1)[0].run_status;
  console.log("STOP_RESULT", JSON.stringify({ mission: final.status, run: st.mission, stop: st.stop_reason, landing: st.landing_result?.status, error_m: st.landing_result?.horizontal_error_m, disarm: st.disarm_confirmed }));
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${active.mission_id}"]`).click().catch(() => undefined);
  await page.waitForTimeout(4_000);
  await page.screenshot({ path: path.join(evidenceDir, "03-apres-arret.png") });
  expect(st.landing_result?.status).toBe("landed_on_H");
  expect(st.disarm_confirmed).toBe(true);
});
