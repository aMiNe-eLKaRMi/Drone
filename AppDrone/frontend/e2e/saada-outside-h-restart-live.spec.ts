import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const missionId = "c880868e-7eb0-4d77-8a2b-c7fb931100ed";
const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
const missionDir = path.join(simulatorRoot, "rosbags/app_missions", missionId);
const checkpointPath = path.join(missionDir, "checkpoint.json");
const evidenceDir = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_campaign_20261125_resume2";
fs.mkdirSync(evidenceDir, { recursive: true });

function credential(name: string) {
  if (process.env[name]) return process.env[name]!;
  const envPath = path.resolve(process.cwd(), "../.env");
  const row = fs.readFileSync(envPath, "utf8").split(/\r?\n/).find(line => line.startsWith(`${name}=`));
  return row ? row.slice(name.length + 1).trim().replace(/^['"]|['"]$/g, "") : "";
}

async function snapshot(page: import("@playwright/test").Page) {
  return page.evaluate(async id => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, body: await response.json() };
  }, missionId);
}

test("récupération explicite après atterrissage hors H puis reprise depuis AppDrone", async ({ page }) => {
  test.setTimeout(30 * 60_000);
  const checkpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  const initialCompleted = checkpoint.completed.length;
  expect(initialCompleted).toBeGreaterThan(0);
  expect(checkpoint.total_keys).toHaveLength(1628);
  const beforeImages = new Set<string>(checkpoint.observations.map((item: any) => item.image));
  const oldRuns = new Set<string>();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });
  const checkResponsePromise = page.waitForResponse(response => response.request().method() === "POST" &&
    response.url().includes(`/api/saada/missions/${missionId}/outside-h-restart-check`), { timeout: 30_000 })
    .catch(() => null);
  await page.goto("/app/inspections");
  const initialMission = await snapshot(page);
  for (const run of initialMission.body.executor?.runs || []) oldRuns.add(run.run_id);
  // A fresh browser context has no saved mission selection. Select the archived
  // recovery row through the visible history control before using its action.
  await page.locator(`[data-mission-id="${missionId}"]`).click();
  const startupRetry = page.getByRole("button", { name: "Réessayer après échec de démarrage" });
  const outsideHPanel = page.locator('section[aria-labelledby="outside-h-restart-title"]');
  await expect.poll(async () => (await startupRetry.isVisible().catch(() => false)) ||
    (await outsideHPanel.isVisible().catch(() => false)), { timeout: 30_000 }).toBe(true);
  if (await startupRetry.isVisible().catch(() => false)) {
    // A previous explicit recovery attempt may itself fail before SITL starts.
    // Retry that unarmed startup from the visible admin action; do not invent
    // a landing result for either startup-only run.
    await expect(page.getByText(/Échec avant décollage/)).toBeVisible();
    await page.screenshot({ path: path.join(evidenceDir, "04-reprise-echec-demarrage.png"), fullPage: true });
    page.once("dialog", dialog => dialog.accept());
    const restartResponsePromise = page.waitForResponse(response => response.request().method() === "POST" &&
      response.url().includes(`/api/saada/missions/${missionId}/retry-safe-startup`));
    await startupRetry.click();
    const restartResponse = await restartResponsePromise;
    expect([200, 202]).toContain(restartResponse.status());
    console.log(`STARTUP_RETRY_HTTP=${restartResponse.status()} mission=${missionId}`);
  } else {
    await expect(outsideHPanel).toBeVisible({ timeout: 30_000 });
    await expect(outsideHPanel.getByText(new RegExp(`${initialCompleted}\\/1628 preuves vérifiées`)).last())
      .toBeVisible({ timeout: 30_000 });

    const checkResponse = await checkResponsePromise;
    expect(checkResponse?.status()).toBe(200);
    const checks = await checkResponse.json();
    console.log(`OUTSIDE_H_CHECK=${JSON.stringify({recoverable:checks.recoverable,run_id:checks.run_id,checkpoint_summary:checks.checkpoint_summary,checks:checks.checks})}`);
    expect(checks.recoverable).toBe(true);
    expect(checks.checks.every((item: any) => item.passed)).toBe(true);
    await page.screenshot({ path: path.join(evidenceDir, "04-reprise-hors-h-verifications.png"), fullPage: true });

    page.once("dialog", dialog => dialog.accept());
    const restartResponsePromise = page.waitForResponse(response => response.request().method() === "POST" &&
      response.url().includes(`/api/saada/missions/${missionId}/resume-after-outside-h`));
    await page.getByRole("button", { name: "Reprendre dans une nouvelle session SITL au H" }).click();
    const restartResponse = await restartResponsePromise;
    expect([200, 202]).toContain(restartResponse.status());
    console.log(`OUTSIDE_H_RESTART_HTTP=${restartResponse.status()} mission=${missionId}`);
  }

  let state: any;
  await expect.poll(async () => {
    state = await snapshot(page);
    const runs = state.body.executor?.runs || [];
    return runs.find((run: any) => !oldRuns.has(run.run_id))?.run_id || "";
  }, { timeout: 15 * 60_000, intervals: [2_000, 5_000] }).not.toBe("");
  const newRun = (state.body.executor?.runs || []).find((run: any) => !oldRuns.has(run.run_id));
  console.log(`OUTSIDE_H_NEW_RUN=${newRun.run_id} path=${newRun.path}`);
  await expect.poll(() => {
    const latest = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
    return latest.completed.length;
  }, { timeout: 20 * 60_000, intervals: [2_000, 5_000] }).toBeGreaterThan(initialCompleted);
  const updated = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  const firstPhoto = updated.observations.find((item: any) => !beforeImages.has(item.image));
  expect(firstPhoto).toBeTruthy();
  expect(fs.existsSync(firstPhoto.image.replace(/^\/home\/uas\/rosbags\//, `${simulatorRoot}/rosbags/`))).toBeTruthy();
  expect(fs.existsSync(firstPhoto.sidecar.replace(/^\/home\/uas\/rosbags\//, `${simulatorRoot}/rosbags/`))).toBeTruthy();
  await page.screenshot({ path: path.join(evidenceDir, "05-reprise-premiere-photo-validee.png"), fullPage: true });
  console.log(`OUTSIDE_H_FIRST_PHOTO=${JSON.stringify({progress:`${updated.completed.length}/1628`,run:path.basename(firstPhoto.run),image:firstPhoto.image,coverage_key:firstPhoto.coverage_key})}`);
});
