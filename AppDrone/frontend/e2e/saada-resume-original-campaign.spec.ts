import { test, expect, Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const missionId = process.env.SAADA_RESUME_MISSION_ID || "c880868e-7eb0-4d77-8a2b-c7fb931100ed";
const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
const missionDir = path.join(simulatorRoot, "rosbags/app_missions", missionId);
const checkpointPath = path.join(missionDir, "checkpoint.json");
const evidenceDir = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_resume_campaign_20261120";
fs.mkdirSync(evidenceDir, { recursive: true });

function envValue(name: string) {
  if (process.env[name]) return process.env[name]!;
  const file = path.resolve(process.cwd(), "../.env");
  if (!fs.existsSync(file)) return "";
  const line = fs.readFileSync(file, "utf8").split(/\r?\n/).find(item => item.startsWith(`${name}=`));
  return line ? line.slice(name.length + 1).trim().replace(/^['"]|['"]$/g, "") : "";
}

async function snapshot(page: Page) {
  return page.evaluate(async (id) => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, body: await response.json() };
  }, missionId);
}

test("Reprendre la campagne Saada c880 avec son checkpoint et sa demande d’arrêt archivée", async ({ page }) => {
  test.setTimeout(45 * 60_000);
  const password = envValue("DEMO_PASSWORD");
  expect(password, "DEMO_PASSWORD must be available in the local AppDrone .env").toBeTruthy();

  const initial = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  expect(initial.completed).toHaveLength(155);
  expect(initial.total_keys).toHaveLength(1628);
  const completedBefore = new Set<string>(initial.completed);
  const campaignPlan = JSON.parse(fs.readFileSync(path.join(missionDir, "plan.json"), "utf8"));
  const firstPending = campaignPlan.waypoints.find((w: any) => {
    const key = JSON.stringify([w.building_id, w.facade_id, w.floor_ref ?? null, Number(Number(w.sample).toFixed(8))]);
    return !completedBefore.has(key);
  });
  expect(firstPending, "the campaign plan must contain a point without a validated photo").toBeTruthy();
  const firstPendingKey = JSON.stringify([firstPending.building_id, firstPending.facade_id, firstPending.floor_ref ?? null, Number(Number(firstPending.sample).toFixed(8))]);
  console.log(`RESUME_BEFORE mission=${missionId} checkpoint=155/1628 first_pending=${firstPendingKey}`);

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });
  await page.goto("/app/inspections");
  await expect(page.getByRole("heading", { name: "Mission en cours" })).toBeVisible({ timeout: 30_000 });

  const historyResponse = await page.evaluate(async () => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch("/api/saada/missions", { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    return { status: response.status, rows: await response.json() };
  });
  expect(historyResponse.status).toBe(200);
  const historyIndex = historyResponse.rows.findIndex((item: any) => item.mission_id === missionId);
  expect(historyIndex, `mission ${missionId} must appear in AppDrone history`).toBeGreaterThanOrEqual(0);
  const historyRows = page.locator(".saada-history-row");
  await expect(historyRows.nth(historyIndex)).toBeVisible();
  await historyRows.nth(historyIndex).click();

  let current = await snapshot(page);
  expect(current.status).toBe(200);
  expect(current.body.mission_id).toBe(missionId);
  await expect(page.getByRole("button", { name: "Reprendre après retour confirmé au H" })).toBeVisible({ timeout: 20_000 });
  await page.screenshot({ path: path.join(evidenceDir, "01-reprise-155-sur-1628.png"), fullPage: true });

  page.once("dialog", dialog => dialog.accept());
  const resumeResponse = page.waitForResponse(response => response.request().method() === "POST" &&
    response.url().includes(`/api/saada/missions/${missionId}/resume-after-safe-landing`));
  await page.getByRole("button", { name: "Reprendre après retour confirmé au H" }).click();
  const response = await resumeResponse;
  const resumeBody = await response.json();
  expect([200, 202], JSON.stringify(resumeBody)).toContain(response.status());
  console.log(`RESUME_ACCEPTED mission=${missionId} status=${resumeBody.status}`);

  const stopMarker = path.join(missionDir, "stop.request");
  await expect.poll(() => fs.existsSync(stopMarker), { timeout: 15_000 }).toBe(false);
  const consumedDir = path.join(missionDir, "stop_requests/consumed");
  const consumed = fs.readdirSync(consumedDir).filter(name => name.endsWith(".json"));
  expect(consumed.length).toBeGreaterThan(0);
  expect(JSON.parse(fs.readFileSync(path.join(consumedDir, consumed.at(-1)!), "utf8")).mission_id).toBe(missionId);
  await page.screenshot({ path: path.join(evidenceDir, "02-reprise-acceptee.png"), fullPage: true });

  await expect.poll(() => JSON.parse(fs.readFileSync(checkpointPath, "utf8")).completed.length,
    { timeout: 35 * 60_000, intervals: [2_000, 5_000, 10_000] }).toBeGreaterThan(155);
  const checkpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  const delta = checkpoint.observations.find((item: any) => !initial.observations.some((old: any) => old.image === item.image));
  expect(delta, "the new durable checkpoint proof must point to a new capture").toBeTruthy();
  expect(delta.coverage_key, "resume must photograph the first still-pending point").toBe(firstPendingKey);
  expect(fs.existsSync(delta.image)).toBeTruthy();
  console.log(`RESUME_FIRST_CAPTURE mission=${missionId} progress=${checkpoint.completed.length}/1628 key=${delta.coverage_key} run=${path.basename(delta.run)} image=${delta.image}`);

  await expect.poll(async () => {
    current = await snapshot(page);
    const runs: any[] = current.body.executor?.runs || [];
    return runs.some(run => run.run_id === path.basename(delta.run) && (run.frames || []).some((frame: any) => frame.name === path.basename(delta.image)));
  }, { timeout: 20 * 60_000, intervals: [5_000, 10_000] }).toBeTruthy();
  const photoCard=page.locator(`.saada-gallery .saada-photo-card[data-run-id="${path.basename(delta.run)}"][data-capture-name="${path.basename(delta.image)}"]`);
  await expect(photoCard).toBeVisible({ timeout: 30_000 });
  await photoCard.click();
  await expect(page.getByRole("dialog", { name: "Détail de la capture" })).toBeVisible();
  await expect(page.getByRole("dialog").locator("img")).toBeVisible();
  await page.screenshot({ path: path.join(evidenceDir, "03-premiere-nouvelle-photo-en-galerie.png"), fullPage: true });
  console.log(`RESUME_GALLERY mission=${missionId} image=${delta.image} progress=${checkpoint.completed.length}/1628`);
});
