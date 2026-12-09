import { test, expect, Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const missionId = "c880868e-7eb0-4d77-8a2b-c7fb931100ed";
const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
const missionDir = path.join(simulatorRoot, "rosbags/app_missions", missionId);
const checkpointPath = path.join(missionDir, "checkpoint.json");
const evidenceDir = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_resume_campaign_20261126";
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

function hostPath(value: string) {
  const prefix = "/home/uas/rosbags/";
  return value.startsWith(prefix) ? path.join(simulatorRoot, "rosbags", value.slice(prefix.length)) : value;
}

test("reprise AppDrone du prévol SITL interrompu, preuve photo durable et sortie suivante", async ({ page }) => {
  test.setTimeout(3 * 60 * 60_000);
  const password = envValue("DEMO_PASSWORD");
  expect(password, "DEMO_PASSWORD absent de la configuration locale").toBeTruthy();
  const before = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  const initialCount = new Set<string>(before.completed).size;
  expect(initialCount).toBeGreaterThan(0);
  expect(before.total_keys).toHaveLength(1628);
  const previousImagePaths = new Set<string>(before.observations.map((item: any) => item.image));
  const firstPending = before.total_keys.find((key: string) => !before.completed.includes(key));
  expect(firstPending).toBeTruthy();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });
  await page.goto("/app/inspections");

  const history = await page.evaluate(async () => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch("/api/saada/missions", {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, rows: await response.json() };
  });
  expect(history.status).toBe(200);
  const historyIndex = history.rows.findIndex((item: any) => item.mission_id === missionId);
  expect(historyIndex).toBeGreaterThanOrEqual(0);
  await page.locator(".saada-history-row").nth(historyIndex).click();

  let snapshot: any;
  await expect.poll(async () => {
    snapshot = await missionSnapshot(page);
    return snapshot.body.mission_id;
  }, { timeout: 30_000 }).toBe(missionId);
  expect(snapshot.body.status).toBe("failed");
  await expect(page.getByText(new RegExp(`${initialCount} / 1628 point\\(s\\) photo validé\\(s\\)`)))
    .toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("button", { name: "Réessayer après échec de démarrage" })).toBeVisible();
  await page.screenshot({ path: path.join(evidenceDir, `01-echec-prevol-${initialCount}-sur-1628.png`), fullPage: true });

  page.once("dialog", dialog => dialog.accept());
  const responsePromise = page.waitForResponse(response => response.request().method() === "POST" &&
    response.url().includes(`/api/saada/missions/${missionId}/retry-safe-startup`));
  await page.getByRole("button", { name: "Réessayer après échec de démarrage" }).click();
  const response = await responsePromise;
  const responseBody = await response.json();
  expect([200, 202], JSON.stringify(responseBody)).toContain(response.status());
  console.log(`RETRY_HTTP=${response.status()} mission=${missionId} state=${responseBody.status}`);

  const oldRunIds = new Set<string>((snapshot.body.executor?.runs || []).map((run: any) => run.run_id));
  for (const item of before.sorties || []) oldRunIds.add(path.basename(item.run || ""));
  let firstRun: any;
  await expect.poll(async () => {
    snapshot = await missionSnapshot(page);
    firstRun = [...(snapshot.body.executor?.runs || [])].reverse().find((run: any) => !oldRunIds.has(run.run_id));
    return firstRun?.run_id || "";
  }, { timeout: 15 * 60_000, intervals: [2_000, 5_000] }).not.toBe("");
  console.log(`NEW_RUN=${firstRun.run_id} path=${firstRun.path}`);
  await page.screenshot({ path: path.join(evidenceDir, "02-reprise-preflight.png"), fullPage: true });

  let checkpoint: any;
  await expect.poll(() => {
    checkpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
    return new Set<string>(checkpoint.completed).size;
  }, { timeout: 75 * 60_000, intervals: [2_000, 5_000, 10_000] }).toBeGreaterThan(initialCount);
  checkpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  const newProof = checkpoint.observations.find((item: any) => !previousImagePaths.has(item.image));
  expect(newProof, "une preuve photo doit être durable dans le checkpoint").toBeTruthy();
  expect(newProof.coverage_key).toBe(firstPending);
  expect(fs.existsSync(hostPath(newProof.image))).toBeTruthy();
  expect(fs.existsSync(hostPath(newProof.sidecar))).toBeTruthy();
  console.log(`FIRST_PHOTO progress=${checkpoint.completed.length}/1628 key=${newProof.coverage_key} image=${hostPath(newProof.image)} sidecar=${hostPath(newProof.sidecar)}`);
  await page.screenshot({ path: path.join(evidenceDir, "03-premiere-photo-checkpoint.png"), fullPage: true });

  const runStatusPath = path.join(simulatorRoot, "rosbags", firstRun.run_id, "run_status.json");
  await expect.poll(() => {
    try { return JSON.parse(fs.readFileSync(runStatusPath, "utf8")).landing_result?.status || ""; }
    catch { return ""; }
  }, { timeout: 80 * 60_000, intervals: [3_000, 10_000] }).toBe("landed_on_H");
  const runStatus = JSON.parse(fs.readFileSync(runStatusPath, "utf8"));
  expect(runStatus.disarm_confirmed).toBe(true);
  expect(runStatus.landing_result.horizontal_error_m).toBeLessThan(0.5);
  expect(["succeeded", "csv_only"]).toContain(runStatus.export);
  console.log(`FIRST_RETURN run=${firstRun.run_id} reason=${runStatus.initial_return_reason} battery=${runStatus.battery_percent} h_error_m=${runStatus.landing_result.horizontal_error_m} export=${runStatus.export}`);

  let nextRun: any;
  await expect.poll(async () => {
    snapshot = await missionSnapshot(page);
    nextRun = [...(snapshot.body.executor?.runs || [])].reverse().find((run: any) => run.run_id !== firstRun.run_id && !oldRunIds.has(run.run_id));
    return nextRun?.run_id || "";
  }, { timeout: 20 * 60_000, intervals: [3_000, 8_000] }).not.toBe("");
  console.log(`AUTOMATIC_NEXT_RUN=${nextRun.run_id} mission_state=${snapshot.body.status}`);
  await page.screenshot({ path: path.join(evidenceDir, "04-sortie-suivante-automatique.png"), fullPage: true });
});
