import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_3d_viewer_20261113";
const apartmentRef = process.env.SAADA_TEST_APARTMENT || "SAADA-PREVIEW-42-B01-E00-A02";
const missionScope = process.env.SAADA_TEST_SCOPE || "apartments";

test("Saada : télémétrie réelle dans la vue 3D puis retour coopératif au H", async ({ page }) => {
  test.setTimeout(35 * 60 * 1000);
  fs.mkdirSync(evidence, { recursive: true });
  const password = process.env.E2E_ADMIN_PASSWORD;
  expect(password, "E2E_ADMIN_PASSWORD doit être fourni localement").toBeTruthy();
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();

  await page.goto("/app/saada");
  await expect(page.getByText("Disponible", { exact: true })).toBeVisible({ timeout: 30_000 });
  if (missionScope === "residence") {
    await page.getByRole("radio", { name: /Toute la résidence/ }).click();
  } else {
    await page.getByRole("radio", { name: /Appartements/ }).click();
    const target = page.locator(".saada-apartment-list label").filter({ hasText: apartmentRef });
    await expect(target).toBeVisible();
    await target.locator("input[type=checkbox]").check();
  }
  const planResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/saada/missions/plan") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Calculer le plan" }).click();
  const accepted = await (await planResponse).json();
  expect(accepted.status).toBe("planning");
  const plan = await page.evaluate(async (missionId) => {
    const token = sessionStorage.getItem("residia.session");
    const deadline = Date.now() + 15 * 60 * 1000;
    while (Date.now() < deadline) {
      const response = await fetch(`/api/saada/missions/${missionId}/plan`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      const result = await response.json();
      if (result.status === "plan_failed") throw new Error(result.error || "plan_failed");
      if (result.status === "planned") return result.plan;
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
    throw new Error("plan timed out");
  }, accepted.mission_id);
  expect(plan.inspection_points, JSON.stringify(plan.unavailable_targets)).toBe(1);
  expect(plan.scope).toBe(missionScope);
  if (missionScope === "residence") expect(plan.target_references).toEqual([]);
  else expect(plan.target_references).toContain(apartmentRef);
  await expect(page.getByRole("button", { name: "Lancer l’inspection", exact: true })).toBeEnabled();
  await page.screenshot({ path: path.join(evidence, "01-preparation-vol-reel.png"), fullPage: true });

  const startResponse = page.waitForResponse((response) =>
    response.url().endsWith(`/api/saada/missions/${accepted.mission_id}/start`) && response.request().method() === "POST");
  await page.getByRole("button", { name: "Lancer l’inspection", exact: true }).click();
  const started = await (await startResponse).json();
  const missionId = started.mission_id;
  console.log(`SAADA_LIVE_MISSION=${missionId}`);
  await page.locator(".saada-tech summary").click();
  await expect(page.locator(".saada-view-canvas canvas")).toBeVisible({ timeout: 60_000 });
  await expect(page.locator(".saada-model-loading")).toHaveCount(0, { timeout: 60_000 });

  let flight: any = null;
  let livePositionObserved = false;
  let capturedObserved = false;
  const deadline = Date.now() + 12 * 60 * 1000;
  while (Date.now() < deadline) {
    const pre = page.locator(".saada-tech pre");
    const text = await pre.innerText().catch(() => "");
    try { flight = JSON.parse(text); } catch { flight = null; }
    const p = flight?.position_world;
    const distanceFromHome = Array.isArray(p) ? Math.hypot(p[0] - 54, p[1] + 44) : 0;
    if (!livePositionObserved && flight?.armed && Array.isArray(p) && p.length === 3 && distanceFromHome > 3 && p[2] > 1.5) {
      livePositionObserved = true;
      await expect(page.locator(".saada-viewer-legend")).toContainText(/Drone · (position réelle|dernière position connue)/);
      await expect(page.locator(".saada-viewer-legend")).not.toContainText("Position indisponible");
      await expect(page.getByText(/Horloge d’acquisition ROS simulée/)).toBeVisible();
      await page.screenshot({ path: path.join(evidence, "02-position-reelle-en-vol.png"), fullPage: true });
      const canvas = page.locator(".saada-view-canvas canvas");
      const box = await canvas.boundingBox();
      expect(box).toBeTruthy();
      const before = await canvas.screenshot();
      await page.mouse.move(box!.x + box!.width * 0.48, box!.y + box!.height * 0.48);
      await page.mouse.down();
      await page.mouse.move(box!.x + box!.width * 0.62, box!.y + box!.height * 0.54, { steps: 5 });
      await page.mouse.up();
      await page.waitForTimeout(300);
      expect((await canvas.screenshot()).equals(before)).toBe(false);
    }
    capturedObserved = (flight?.captured || 0) > 0;
    if (livePositionObserved && capturedObserved) break;
    if (["TAKEOFF_FAILED", "PREFLIGHT_FAILED", "FLIGHT_ENVELOPE_FAULT", "MISSION_INCOMPLETE"].includes(flight?.status)) break;
    await page.waitForTimeout(1500);
  }

  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Arrêter et revenir au H" }).click();
  await expect(page.getByText("Arrêt demandé", { exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("Retour au H", { exact: true })).toBeVisible({ timeout: 180_000 });
  await page.screenshot({ path: path.join(evidence, "03-retour-au-h-demande.png"), fullPage: true });

  await expect.poll(async () => {
    const text = await page.locator(".saada-tech pre").innerText().catch(() => "");
    try { flight = JSON.parse(text); } catch { /* status has not arrived */ }
    return flight?.return_result?.status || "pending";
  }, { timeout: 15 * 60 * 1000, interval: 2000 }).toBe("landed_on_H");
  await expect.poll(async () => page.getByText(/Repli au H · 0\.[0-4]\d? m du centre/).count(), { timeout: 15_000 }).toBeGreaterThan(0);
  await expect.poll(async () => {
    const text = await page.locator(".saada-tech pre").innerText().catch(() => "");
    try { flight = JSON.parse(text); } catch { /* wait for exporter snapshot */ }
    return flight?.captured || 0;
  }, { timeout: 20_000 }).toBeGreaterThanOrEqual(capturedObserved ? 1 : 0);
  await expect(page.getByText("Mission terminée", { exact: true })).toBeVisible({ timeout: 15 * 60 * 1000 });
  await page.screenshot({ path: path.join(evidence, "04-vol-et-retour-termine.png"), fullPage: true });

  const missionResponse = page.waitForResponse((response) =>
    response.url().endsWith(`/api/saada/missions/${missionId}`) && response.request().method() === "GET");
  await page.reload();
  const mission = await (await missionResponse).json();
  expect(mission.executor.runs).toHaveLength(1);
  expect(mission.executor.runs[0].mission_summary?.landing_result?.horizontal_error_m).toBeLessThan(0.5);
  expect(mission.executor.runs[0].run_status?.export).toBe("succeeded");
  expect(mission.executor.runs[0].frames.length).toBeGreaterThanOrEqual(capturedObserved ? 1 : 0);
  await expect(page.locator(".saada-photo-card").count()).resolves.toBe(mission.executor.runs[0].frames.length);
  console.log(`SAADA_LIVE_RUN=${mission.executor.runs[0].run_id} path=${mission.executor.runs[0].path}`);
  console.log(`SAADA_LIVE_POSITION=${JSON.stringify(flight?.position_world)} captures=${mission.executor.runs[0].frames.length} landing=${mission.executor.runs[0].mission_summary?.landing_result?.horizontal_error_m}`);
  expect(livePositionObserved, "aucune pose réelle éloignée du H et en altitude n’a été affichée").toBeTruthy();
});
