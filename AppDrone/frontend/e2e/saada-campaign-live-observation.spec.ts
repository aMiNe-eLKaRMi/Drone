import { test, expect, Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const missionId = "c880868e-7eb0-4d77-8a2b-c7fb931100ed";
const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
const missionDir = path.join(simulatorRoot, "rosbags/app_missions", missionId);
const checkpointPath = path.join(missionDir, "checkpoint.json");
const evidenceDir = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_campaign_resume_live";
fs.mkdirSync(evidenceDir, { recursive: true });

function envValue(name: string) {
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

function keyFor(view: any) {
  return JSON.stringify([view.building_id, view.facade_id, view.floor_ref ?? null,
    Number(Number(view.sample).toFixed(8))]);
}

function readCheckpoint() { return JSON.parse(fs.readFileSync(checkpointPath, "utf8")); }
function runStatus(run: any) {
  const dir = run.path || path.join(simulatorRoot, "rosbags", run.run_id);
  return JSON.parse(fs.readFileSync(path.join(dir, "run_status.json"), "utf8"));
}

test("Observer dans AppDrone deux sorties de campagne, captures et retours au H", async ({ page }) => {
  test.setTimeout(120 * 60_000);
  const password = envValue("DEMO_PASSWORD");
  expect(password, "DEMO_PASSWORD absent de l’environnement de test local").toBeTruthy();
  const before = readCheckpoint();
  expect(before.total_keys).toHaveLength(1628);
  const initialKeys = new Set<string>(before.completed);
  const initialImages = new Set<string>(before.observations.map((item: any) => item.image));
  const pendingPlan = JSON.parse(fs.readFileSync(path.join(missionDir, "plan.json"), "utf8"));
  const firstPending = pendingPlan.waypoints.find((view: any) => !initialKeys.has(keyFor(view)));
  expect(firstPending).toBeTruthy();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });
  await page.goto("/app/inspections");
  await expect(page.getByRole("heading", { name: "Mission en cours" })).toBeVisible({ timeout: 30_000 });

  await expect.poll(async () => {
    const s = await missionSnapshot(page);
    return s.status === 200 && s.body.mission_id === missionId && s.body.status;
  }, { timeout: 60_000, intervals: [1_000, 2_000] }).toMatch(/queued|running|stop_requested|failed/);
  let current = await missionSnapshot(page);
  expect(current.body.mission_id).toBe(missionId);
  expect(["queued", "running"]).toContain(current.body.status);
  await page.screenshot({ path: path.join(evidenceDir, "04-suivi-sortie39-appdrone.png"), fullPage: true });

  await expect.poll(() => {
    try { return JSON.parse(fs.readFileSync(path.join(missionDir, "live.json"), "utf8")).armed === true; }
    catch { return false; }
  }, { timeout: 20 * 60_000, intervals: [2_000, 5_000] }).toBeTruthy();
  await page.screenshot({ path: path.join(evidenceDir, "05-drone-arme-dans-appdrone.png"), fullPage: true });
  console.log(`LIVE_FLIGHT mission=${missionId} checkpoint=${readCheckpoint().completed.length}/1628`);

  await expect.poll(() => readCheckpoint().completed.length,
    { timeout: 35 * 60_000, intervals: [2_000, 5_000] }).toBeGreaterThan(before.completed.length);
  let checkpoint = readCheckpoint();
  const firstPhoto = checkpoint.observations.find((item: any) => !initialImages.has(item.image));
  expect(firstPhoto).toBeTruthy();
  expect(firstPhoto.coverage_key).toBe(keyFor(firstPending));
  expect(fs.existsSync(firstPhoto.image)).toBeTruthy();
  expect(fs.existsSync(firstPhoto.sidecar)).toBeTruthy();
  const firstRunId = path.basename(firstPhoto.run);
  await page.screenshot({ path: path.join(evidenceDir, "06-premiere-photo-durable-checkpoint.png"), fullPage: true });
  console.log(`NEW_PHOTO mission=${missionId} run=${firstRunId} key=${firstPhoto.coverage_key} progress=${checkpoint.completed.length}/1628`);

  await expect.poll(async () => {
    current = await missionSnapshot(page);
    return (current.body.executor?.runs || []).some((run: any) => run.run_id === firstRunId &&
      (run.frames || []).some((frame: any) => frame.name === path.basename(firstPhoto.image)));
  }, { timeout: 40 * 60_000, intervals: [5_000, 10_000] }).toBeTruthy();
  await expect(page.locator(`.saada-gallery .saada-photo-card[data-run-id="${firstRunId}"][data-capture-name="${path.basename(firstPhoto.image)}"]`)).toBeVisible({ timeout: 60_000 });
  await page.screenshot({ path: path.join(evidenceDir, "07-premiere-photo-galerie-appdrone.png"), fullPage: true });

  const firstRun = (current.body.executor.runs as any[]).find(run => run.run_id === firstRunId);
  await expect.poll(() => {
    try { const s = runStatus(firstRun); return s.landing_result?.status === "landed_on_H" && s.export; }
    catch { return false; }
  }, { timeout: 50 * 60_000, intervals: [4_000, 10_000] }).toBeTruthy();
  const firstResult = runStatus(firstRun);
  expect(firstResult.return_result?.status).toBe("returned");
  expect(firstResult.landing_result.horizontal_error_m).toBeLessThan(0.5);
  console.log(`SORTIE_RETURN run=${firstRunId} reason=${firstResult.stop_reason} return=${firstResult.return_result.status} landing=landed_on_H:${firstResult.landing_result.horizontal_error_m}m export=${firstResult.export}`);

  const previousRuns = new Set<string>((before.sorties || []).map((s: any) => s.run_id).filter(Boolean));
  previousRuns.add(firstRunId);
  let secondRun: any;
  await expect.poll(async () => {
    current = await missionSnapshot(page);
    secondRun = (current.body.executor?.runs || []).find((run: any) => !previousRuns.has(run.run_id));
    return secondRun?.run_id || "";
  }, { timeout: 25 * 60_000, intervals: [4_000, 10_000] }).not.toBe("");
  const secondRunId = secondRun.run_id;
  await expect.poll(() => {
    try { const s = runStatus(secondRun); return s.landing_result?.status === "landed_on_H" && s.export; }
    catch { return false; }
  }, { timeout: 50 * 60_000, intervals: [4_000, 10_000] }).toBeTruthy();
  const secondResult = runStatus(secondRun);
  expect(secondResult.return_result?.status).toBe("returned");
  expect(secondResult.landing_result.horizontal_error_m).toBeLessThan(0.5);
  checkpoint = readCheckpoint();
  console.log(`SECOND_SORTIE_RETURN run=${secondRunId} reason=${secondResult.stop_reason} landing=landed_on_H:${secondResult.landing_result.horizontal_error_m}m export=${secondResult.export} progress=${checkpoint.completed.length}/1628`);
  await page.screenshot({ path: path.join(evidenceDir, "08-deux-retours-h-appdrone.png"), fullPage: true });
});
