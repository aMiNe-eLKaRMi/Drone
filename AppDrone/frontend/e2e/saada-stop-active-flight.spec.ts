import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const missionId = process.env.SAADA_ACTIVE_MISSION_ID;
const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_3d_viewer_20261113";

test("Saada : demander le retour coopératif du vol actif et vérifier l’export", async ({ page }) => {
  test.setTimeout(20 * 60 * 1000);
  fs.mkdirSync(evidence, { recursive: true });
  const password = process.env.E2E_ADMIN_PASSWORD;
  expect(missionId).toBeTruthy();
  expect(password).toBeTruthy();
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();
  const historyResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/saada/missions") && response.request().method() === "GET");
  await page.goto("/app/saada");
  const history = await (await historyResponse).json();
  const index = history.findIndex((item: any) => item.mission_id === missionId);
  expect(index).toBeGreaterThanOrEqual(0);
  const statusResponse = page.waitForResponse((response) =>
    response.url().endsWith(`/api/saada/missions/${missionId}`) && response.request().method() === "GET");
  await page.locator(".saada-history-row").nth(index).click();
  let mission = await (await statusResponse).json();
  await expect(page.getByRole("button", { name: "Arrêter et revenir au H" })).toBeEnabled();
  await page.screenshot({ path: path.join(evidence, "03-vol-anomalie-avant-arret.png"), fullPage: true });
  page.once("dialog", (dialog) => dialog.accept());
  const stopResponse = page.waitForResponse((response) =>
    response.url().endsWith(`/api/saada/missions/${missionId}/stop`) && response.request().method() === "POST");
  await page.getByRole("button", { name: "Arrêter et revenir au H" }).click();
  await stopResponse;
  await expect(page.getByText("Arrêt demandé", { exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("Retour au H", { exact: true })).toBeVisible({ timeout: 180_000 });

  await expect.poll(async () => {
    const response = await page.request.get(`/api/saada/missions/${missionId}`);
    mission = await response.json();
    const flight = mission.executor?.flight || mission.executor?.runs?.at(-1)?.flight;
    return flight?.return_result?.status || "pending";
  }, { timeout: 10 * 60 * 1000, interval: 2000 }).toBe("landed_on_H");
  await expect.poll(async () => {
    const response = await page.request.get(`/api/saada/missions/${missionId}`);
    mission = await response.json();
    return mission.executor?.runs?.[0]?.run_status?.export || "pending";
  }, { timeout: 10 * 60 * 1000, interval: 2000 }).toBe("succeeded");
  const finalResponse = await page.request.get(`/api/saada/missions/${missionId}`);
  mission = await finalResponse.json();
  expect(mission.status).toBe("finished");
  expect(mission.executor.runs).toHaveLength(1);
  expect(mission.executor.runs[0].mission_summary.landing_result.horizontal_error_m).toBeLessThan(0.5);
  await page.screenshot({ path: path.join(evidence, "04-retour-export-apres-anomalie.png"), fullPage: true });
  console.log(`SAADA_STOPPED_MISSION=${missionId}`);
  console.log(`SAADA_STOPPED_RUN=${mission.executor.runs[0].run_id} path=${mission.executor.runs[0].path}`);
  console.log(`SAADA_STOPPED_RESULT=${JSON.stringify({status:mission.status,landing:mission.executor.runs[0].mission_summary.landing_result,captures:mission.executor.runs[0].frames.length,export:mission.executor.runs[0].run_status.export})}`);
});
