import { test, expect, Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const missionId = "c880868e-7eb0-4d77-8a2b-c7fb931100ed";
const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
const missionDir = path.join(simulatorRoot, "rosbags/app_missions", missionId);
const checkpointPath = path.join(missionDir, "checkpoint.json");
const evidenceDir = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_resume_campaign_20261122/screenshots";
fs.mkdirSync(evidenceDir, { recursive: true });

function localEnv(name: string) {
  if (process.env[name]) return process.env[name]!;
  const file = path.resolve(process.cwd(), "../.env");
  if (!fs.existsSync(file)) return "";
  const line = fs.readFileSync(file, "utf8").split(/\r?\n/).find(item => item.startsWith(`${name}=`));
  return line ? line.slice(name.length + 1).trim().replace(/^['"]|['"]$/g, "") : "";
}

async function missionSnapshot(page: Page) {
  return page.evaluate(async id => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, body: await response.json() };
  }, missionId);
}

function coverageKey(view: any) {
  return JSON.stringify([view.building_id, view.facade_id, view.floor_ref ?? null,
    Number(Number(view.sample).toFixed(8))]);
}

test("Reprendre la campagne Saada après contrôle du retour hors H", async ({ page }) => {
  test.setTimeout(60 * 60_000);
  const password = localEnv("DEMO_PASSWORD");
  expect(password, "DEMO_PASSWORD doit être défini dans le .env local").toBeTruthy();

  const initial = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  expect(initial.completed).toHaveLength(347);
  expect(initial.total_keys).toHaveLength(1628);
  const initialImages = new Set<string>(initial.observations.map((item: any) => item.image));
  const plan = JSON.parse(fs.readFileSync(path.join(missionDir, "plan.json"), "utf8"));
  const firstPending = plan.waypoints.find((view: any) => !initial.completed.includes(coverageKey(view)));
  expect(firstPending, "le plan doit encore contenir un point sans photo").toBeTruthy();
  const firstPendingKey = coverageKey(firstPending);
  console.log(`CAMPAIGN_BEFORE mission=${missionId} completed=347/1628 first_pending=${firstPending.waypoint_id} key=${firstPendingKey}`);

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });

  await page.goto("/app/inspections");
  await expect(page.getByRole("heading", { name: "Mission en cours" })).toBeVisible({ timeout: 30_000 });
  let current = await missionSnapshot(page);
  expect(current.status).toBe(200);
  expect(current.body.mission_id).toBe(missionId);
  expect(current.body.status).toBe("recovery_required");
  const previousRunIds = new Set<string>((current.body.executor?.runs || []).map((run: any) => run.run_id));
  await expect(page.getByText(/347 \/ 1628 point\(s\) photo validé\(s\)/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("resume-outside-h")).toBeEnabled({ timeout: 90_000 });
  await page.screenshot({ path: path.join(evidenceDir, "01-recovery-check-347-sur-1628.png"), fullPage: true });

  page.once("dialog", dialog => dialog.accept());
  const resumeResponse = page.waitForResponse(response => response.request().method() === "POST" &&
    response.url().includes(`/api/saada/missions/${missionId}/resume-after-outside-h`));
  await page.getByTestId("resume-outside-h").click();
  const response = await resumeResponse;
  const responseBody = await response.json();
  expect(response.status(), JSON.stringify(responseBody)).toBe(202);
  expect(responseBody.mission_id).toBe(missionId);
  console.log(`CAMPAIGN_RESUME_HTTP=${response.status()} mission=${missionId}`);

  const stopMarker = path.join(missionDir, "stop.request");
  await expect.poll(() => fs.existsSync(stopMarker), { timeout: 15_000 }).toBe(false);
  const consumedDir = path.join(missionDir, "stop_requests/consumed");
  const consumed = fs.readdirSync(consumedDir).filter(name => name.endsWith(".json"));
  expect(consumed.length).toBeGreaterThan(0);
  const archivedStop = JSON.parse(fs.readFileSync(path.join(consumedDir, consumed.at(-1)!), "utf8"));
  expect(archivedStop.mission_id).toBe(missionId);
  expect(archivedStop.requested_by).toBe("AppDrone");
  await page.screenshot({ path: path.join(evidenceDir, "02-reprise-explicite-acceptee.png"), fullPage: true });

  // Capture the live UI while the actual SITL vehicle is airborne.
  await expect.poll(() => {
    try { return JSON.parse(fs.readFileSync(path.join(missionDir, "live.json"), "utf8")).armed === true; }
    catch { return false; }
  }, { timeout: 15 * 60_000, intervals: [2_000, 5_000] }).toBeTruthy();
  await expect(page.getByText(/Inspection en cours|En attente de démarrage/)).toBeVisible({ timeout: 60_000 });
  await page.screenshot({ path: path.join(evidenceDir, "03-suivi-vol-repris.png"), fullPage: true });

  await expect.poll(() => {
    try { return JSON.parse(fs.readFileSync(checkpointPath, "utf8")).completed.length; }
    catch { return 0; }
  }, { timeout: 30 * 60_000, intervals: [2_000, 5_000] }).toBeGreaterThan(347);
  const checkpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  const firstPhoto = checkpoint.observations.find((item: any) => !initialImages.has(item.image));
  expect(firstPhoto, "une nouvelle photo doit être ajoutée au checkpoint").toBeTruthy();
  expect(firstPhoto.coverage_key).toBe(firstPendingKey);
  expect(fs.existsSync(firstPhoto.image)).toBeTruthy();
  expect(fs.existsSync(firstPhoto.sidecar)).toBeTruthy();
  console.log(`CAMPAIGN_FIRST_PHOTO progress=${checkpoint.completed.length}/1628 waypoint=${firstPending.waypoint_id} run=${path.basename(firstPhoto.run)} image=${firstPhoto.image}`);

  // The gallery receives a run only after that sortie's export has completed.
  await expect.poll(async () => {
    current = await missionSnapshot(page);
    const runs: any[] = current.body.executor?.runs || [];
    return runs.some(run => run.run_id === path.basename(firstPhoto.run) &&
      (run.frames || []).some((frame: any) => frame.name === path.basename(firstPhoto.image)));
  }, { timeout: 30 * 60_000, intervals: [5_000, 10_000] }).toBeTruthy();
  await expect(page.locator(`.saada-gallery .saada-photo-card[data-run-id="${path.basename(firstPhoto.run)}"][data-capture-name="${path.basename(firstPhoto.image)}"]`)).toBeVisible({ timeout: 60_000 });
  await page.screenshot({ path: path.join(evidenceDir, "04-premiere-nouvelle-photo-galerie.png"), fullPage: true });

  // Do not let an E2E assertion stop the campaign. Require two real, finalized
  // H returns and confirm that a later run starts under the same mission ID.
  const firstRunStatus = path.join(firstPhoto.run, "run_status.json");
  await expect.poll(() => {
    try {
      const run = JSON.parse(fs.readFileSync(firstRunStatus, "utf8"));
      return run.landing_result?.status === "landed_on_H" && run.export;
    } catch { return false; }
  }, { timeout: 30 * 60_000, intervals: [5_000, 10_000] }).toBeTruthy();
  const firstLanding = JSON.parse(fs.readFileSync(firstRunStatus, "utf8")).landing_result;
  expect(firstLanding.status).toBe("landed_on_H");
  expect(firstLanding.horizontal_error_m).toBeLessThan(0.5);
  let secondRun: any = null;
  await expect.poll(async () => {
    current = await missionSnapshot(page);
    secondRun = (current.body.executor?.runs || []).find((run: any) => !previousRunIds.has(run.run_id) &&
      run.run_id !== path.basename(firstPhoto.run)) || null;
    return secondRun;
  }, { timeout: 15 * 60_000, intervals: [5_000, 10_000] }).toBeTruthy();
  const secondRunPath = secondRun.path || path.join(simulatorRoot, "rosbags", secondRun.run_id);
  const secondRunStatus = path.join(secondRunPath, "run_status.json");
  await expect.poll(() => {
    try {
      const run = JSON.parse(fs.readFileSync(secondRunStatus, "utf8"));
      return run.landing_result?.status === "landed_on_H" && run.export;
    } catch { return false; }
  }, { timeout: 40 * 60_000, intervals: [5_000, 10_000] }).toBeTruthy();
  const secondLanding = JSON.parse(fs.readFileSync(secondRunStatus, "utf8")).landing_result;
  expect(secondLanding.horizontal_error_m).toBeLessThan(0.5);
  const finalCheckpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  console.log(`CAMPAIGN_RETURNS first_run=${path.basename(firstPhoto.run)} first_landing=${firstLanding.status}:${firstLanding.horizontal_error_m} second_run=${secondRun.run_id} second_landing=${secondLanding.status}:${secondLanding.horizontal_error_m} progress=${finalCheckpoint.completed.length}/1628`);
});
