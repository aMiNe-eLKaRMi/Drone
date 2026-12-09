import { test, expect, Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const missionId = "c880868e-7eb0-4d77-8a2b-c7fb931100ed";
const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
const missionDir = path.join(simulatorRoot, "rosbags/app_missions", missionId);
const checkpointPath = path.join(missionDir, "checkpoint.json");
const evidenceDir = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_ground_abort_resume_20261126";
fs.mkdirSync(evidenceDir, { recursive: true });

function envValue(name: string) {
  if (process.env[name]) return process.env[name]!;
  const envPath = path.resolve(process.cwd(), "../.env");
  if (!fs.existsSync(envPath)) return "";
  const line = fs.readFileSync(envPath, "utf8").split(/\r?\n/).find(item => item.startsWith(`${name}=`));
  return line ? line.slice(name.length + 1).trim().replace(/^['"]|['"]$/g, "") : "";
}

function hostPath(value: string) {
  const prefix = "/home/uas/rosbags/";
  return value.startsWith(prefix) ? path.join(simulatorRoot, "rosbags", value.slice(prefix.length)) : value;
}

async function snapshot(page: Page) {
  return page.evaluate(async id => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, body: await response.json() };
  }, missionId);
}

test("reprise après échec au sol depuis AppDrone, photo durable et deux retours H", async ({ page }) => {
  test.setTimeout(90 * 60_000);
  const password = envValue("DEMO_PASSWORD");
  expect(password, "DEMO_PASSWORD absent de l’environnement local").toBeTruthy();
  const before = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  expect(before.completed).toHaveLength(516);
  expect(before.total_keys).toHaveLength(1628);
  const oldImages = new Set<string>(before.observations.map((item: any) => item.image));

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });
  await page.goto("/app/inspections");

  let state: any;
  await expect.poll(async () => {
    state = await snapshot(page);
    return state.body.status;
  }, { timeout: 30_000 }).toBe("recovery_required");
  expect(state.body.mission_id).toBe(missionId);
  await expect(page.getByText(/516 \/ 1628 point\(s\) photo validé\(s\)/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("retry-safe-ground-abort")).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: path.join(evidenceDir, "01-recovery-516-sur-1628.png"), fullPage: true });
  console.log(`RECOVERY_READY mission=${missionId} progress=516/1628 previous_run=full_inspection_20261126_090802_43210`);

  page.once("dialog", dialog => dialog.accept());
  const retryResponsePromise = page.waitForResponse(response => response.request().method() === "POST" &&
    response.url().includes(`/api/saada/missions/${missionId}/retry-safe-startup`));
  await page.getByTestId("retry-safe-ground-abort").click();
  const retryResponse = await retryResponsePromise;
  expect([200, 202]).toContain(retryResponse.status());
  const retryBody = await retryResponse.json();
  console.log(`SAFE_RETRY_HTTP=${retryResponse.status()} mission=${missionId} state=${retryBody.status}`);

  const priorRunIds = new Set<string>(before.sorties.map((item: any) => item.run_id).filter(Boolean));
  state = await snapshot(page);
  for (const run of state.body.executor?.runs || []) priorRunIds.add(run.run_id);
  let firstRun: any;
  await expect.poll(async () => {
    state = await snapshot(page);
    firstRun = [...(state.body.executor?.runs || [])].reverse().find((run: any) => !priorRunIds.has(run.run_id));
    return firstRun?.run_id || "";
  }, { timeout: 25 * 60_000, intervals: [2_000, 5_000] }).not.toBe("");
  console.log(`FIRST_RUN=${firstRun.run_id} path=${firstRun.path}`);
  await page.screenshot({ path: path.join(evidenceDir, "02-reprise-preflight.png"), fullPage: true });

  await expect.poll(() => JSON.parse(fs.readFileSync(checkpointPath, "utf8")).completed.length,
    { timeout: 40 * 60_000, intervals: [2_000, 5_000] }).toBeGreaterThan(516);
  let checkpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  const firstPhoto = checkpoint.observations.find((item: any) => !oldImages.has(item.image));
  expect(firstPhoto).toBeTruthy();
  expect(fs.existsSync(hostPath(firstPhoto.image))).toBeTruthy();
  expect(fs.existsSync(hostPath(firstPhoto.sidecar))).toBeTruthy();
  expect(checkpoint.completed).toHaveLength(517);
  await page.screenshot({ path: path.join(evidenceDir, "03-premiere-photo-checkpoint-517.png"), fullPage: true });
  console.log(`FIRST_PHOTO progress=${checkpoint.completed.length}/1628 run=${path.basename(firstPhoto.run)} key=${firstPhoto.coverage_key} image=${hostPath(firstPhoto.image)} sidecar=${hostPath(firstPhoto.sidecar)}`);

  const firstStatusPath = path.join(simulatorRoot, "rosbags", firstRun.run_id, "run_status.json");
  await expect.poll(() => {
    try { const value=JSON.parse(fs.readFileSync(firstStatusPath, "utf8")); return value.landing_result?.status || ""; }
    catch { return ""; }
  }, { timeout: 40 * 60_000, intervals: [3_000, 8_000] }).toBe("landed_on_H");
  const firstStatus = JSON.parse(fs.readFileSync(firstStatusPath, "utf8"));
  expect(firstStatus.landing_result.horizontal_error_m).toBeLessThan(0.5);
  console.log(`FIRST_RETURN run=${firstRun.run_id} reason=${firstStatus.stop_reason} battery=${firstStatus.battery_percent} h_error_m=${firstStatus.landing_result.horizontal_error_m} export=${firstStatus.export}`);

  let secondRun: any;
  await expect.poll(async () => {
    state = await snapshot(page);
    secondRun = (state.body.executor?.runs || []).find((run: any) => !priorRunIds.has(run.run_id) && run.run_id !== firstRun.run_id);
    return secondRun?.run_id || "";
  }, { timeout: 25 * 60_000, intervals: [3_000, 8_000] }).not.toBe("");
  const secondStatusPath = path.join(simulatorRoot, "rosbags", secondRun.run_id, "run_status.json");
  await expect.poll(() => {
    try { const value=JSON.parse(fs.readFileSync(secondStatusPath, "utf8")); return value.landing_result?.status || ""; }
    catch { return ""; }
  }, { timeout: 40 * 60_000, intervals: [3_000, 8_000] }).toBe("landed_on_H");
  const secondStatus = JSON.parse(fs.readFileSync(secondStatusPath, "utf8"));
  expect(secondStatus.landing_result.horizontal_error_m).toBeLessThan(0.5);
  checkpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  await page.screenshot({ path: path.join(evidenceDir, "04-deux-sorties-retour-h.png"), fullPage: true });
  console.log(`SECOND_RETURN run=${secondRun.run_id} reason=${secondStatus.stop_reason} battery=${secondStatus.battery_percent} h_error_m=${secondStatus.landing_result.horizontal_error_m} progress=${checkpoint.completed.length}/1628 export=${secondStatus.export}`);
});
