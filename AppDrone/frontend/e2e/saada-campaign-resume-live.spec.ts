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

function hostArtifactPath(value: string) {
  // Run sidecars preserve the path used inside uas_sim. This test runs on the
  // WSL host, where that same bind-mounted artifact lives under the simulator
  // checkout instead of /home/uas.
  const containerPrefix = "/home/uas/rosbags/";
  if (value.startsWith(containerPrefix)) {
    return path.join(simulatorRoot, "rosbags", value.slice(containerPrefix.length));
  }
  return value;
}

test("Reprendre Saada depuis AppDrone et vérifier deux sorties réelles", async ({ page }) => {
  test.setTimeout(90 * 60_000);
  const password = envValue("DEMO_PASSWORD");
  expect(password, "DEMO_PASSWORD absent de l’environnement de test local").toBeTruthy();

  const before = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  expect(before.completed).toHaveLength(368);
  expect(before.total_keys).toHaveLength(1628);
  const originalImages = new Set<string>(before.observations.map((item: any) => item.image));
  const plan = JSON.parse(fs.readFileSync(path.join(missionDir, "plan.json"), "utf8"));
  const firstPending = plan.waypoints.find((point: any) => !before.completed.includes(keyFor(point)));
  expect(firstPending, "le plan conserve des points à traiter").toBeTruthy();
  const firstPendingKey = keyFor(firstPending);

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });
  await page.goto("/app/inspections");
  await expect(page.getByRole("heading", { name: "Mission en cours" })).toBeVisible({ timeout: 30_000 });

  const history = await page.evaluate(async () => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch("/api/saada/missions", { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    return { status: response.status, rows: await response.json() };
  });
  expect(history.status).toBe(200);
  const rowIndex = history.rows.findIndex((item: any) => item.mission_id === missionId);
  expect(rowIndex).toBeGreaterThanOrEqual(0);
  const rows = page.locator(".saada-history-row");
  await rows.nth(rowIndex).click();

  let snapshot = await missionSnapshot(page);
  expect(snapshot.status).toBe(200);
  expect(snapshot.body.mission_id).toBe(missionId);
  expect(["failed", "recovery_required"]).toContain(snapshot.body.status);
  let previousRunIds = new Set<string>((snapshot.body.executor?.runs || []).map((run: any) => run.run_id));
  await expect(page.getByText(/368 \/ 1628 point\(s\) photo validé\(s\)/)).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: path.join(evidenceDir, "01-campagne-368-sur-1628-avant-reprise.png"), fullPage: true });
  console.log(`CAMPAIGN_READY mission=${missionId} checkpoint=368/1628 next=${firstPendingKey}`);

  if (snapshot.body.status === "recovery_required") {
    page.once("dialog", dialog => dialog.accept());
    const ackResponse = page.waitForResponse(response => response.request().method() === "POST" &&
      response.url().includes(`/api/saada/missions/${missionId}/acknowledge-recovery`));
    await page.getByRole("button", { name: "Vérifier une fin de vol terminale" }).click();
    expect((await ackResponse).status()).toBe(200);
    await expect.poll(async () => (await missionSnapshot(page)).body.status,
      { timeout: 30_000, intervals: [1_000, 2_000] }).toBe("failed");
    snapshot = await missionSnapshot(page);
    previousRunIds = new Set<string>((snapshot.body.executor?.runs || []).map((run: any) => run.run_id));
  }
  expect(snapshot.body.status).toBe("failed");
  await expect(page.getByRole("button", { name: "Reprendre après retour confirmé au H" })).toBeVisible();

  page.once("dialog", dialog => dialog.accept());
  const resumeResponse = page.waitForResponse(response => response.request().method() === "POST" &&
    response.url().includes(`/api/saada/missions/${missionId}/resume-after-safe-landing`));
  await page.getByRole("button", { name: "Reprendre après retour confirmé au H" }).click();
  const response = await resumeResponse;
  expect([200, 202]).toContain(response.status());
  console.log(`CAMPAIGN_RESUME accepted_http=${response.status()} mission=${missionId}`);

  await expect.poll(async () => {
    snapshot = await missionSnapshot(page);
    const latest = [...(snapshot.body.executor?.runs || [])].reverse().find((run: any) => !previousRunIds.has(run.run_id));
    return latest?.run_id || "";
  }, { timeout: 15 * 60_000, intervals: [2_000, 5_000] }).not.toBe("");
  const firstNewRun = [...snapshot.body.executor.runs].reverse().find((run: any) => !previousRunIds.has(run.run_id));
  const firstRunPath = firstNewRun.path || path.join(simulatorRoot, "rosbags", firstNewRun.run_id);
  console.log(`CAMPAIGN_RUN_STARTED mission=${missionId} run=${firstNewRun.run_id}`);

  await expect.poll(() => {
    try { return JSON.parse(fs.readFileSync(checkpointPath, "utf8")).completed.length; }
    catch { return 0; }
  }, { timeout: 30 * 60_000, intervals: [2_000, 5_000] }).toBeGreaterThan(368);
  let checkpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  const firstPhoto = checkpoint.observations.find((item: any) => !originalImages.has(item.image));
  expect(firstPhoto).toBeTruthy();
  expect(firstPhoto.coverage_key).toBe(firstPendingKey);
  expect(fs.existsSync(hostArtifactPath(firstPhoto.image))).toBeTruthy();
  expect(fs.existsSync(hostArtifactPath(firstPhoto.sidecar))).toBeTruthy();
  await page.screenshot({ path: path.join(evidenceDir, "02-premiere-photo-checkpoint.png"), fullPage: true });
  console.log(`CAMPAIGN_PHOTO progress=${checkpoint.completed.length}/1628 run=${path.basename(firstPhoto.run)} image=${firstPhoto.image}`);

  const firstStatusPath = path.join(firstRunPath, "run_status.json");
  await expect.poll(() => {
    try { const result = JSON.parse(fs.readFileSync(firstStatusPath, "utf8")); return result.export && result.landing_result?.status; }
    catch { return ""; }
  }, { timeout: 45 * 60_000, intervals: [3_000, 8_000] }).toBe("landed_on_H");
  const landing1 = JSON.parse(fs.readFileSync(firstStatusPath, "utf8")).landing_result;
  expect(landing1.horizontal_error_m).toBeLessThan(0.5);

  let secondRun: any;
  await expect.poll(async () => {
    snapshot = await missionSnapshot(page);
    secondRun = snapshot.body.executor?.runs?.find((run: any) => !previousRunIds.has(run.run_id) && run.run_id !== firstNewRun.run_id);
    return secondRun?.run_id || "";
  }, { timeout: 20 * 60_000, intervals: [3_000, 8_000] }).not.toBe("");
  const secondPath = secondRun.path || path.join(simulatorRoot, "rosbags", secondRun.run_id);
  const secondStatus = path.join(secondPath, "run_status.json");
  await expect.poll(() => {
    try { return JSON.parse(fs.readFileSync(secondStatus, "utf8")).landing_result?.status || ""; }
    catch { return ""; }
  }, { timeout: 45 * 60_000, intervals: [3_000, 8_000] }).toBe("landed_on_H");
  const landing2 = JSON.parse(fs.readFileSync(secondStatus, "utf8")).landing_result;
  expect(landing2.horizontal_error_m).toBeLessThan(0.5);
  checkpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  console.log(`CAMPAIGN_TWO_RETURNS first=${firstNewRun.run_id}:${landing1.horizontal_error_m}m second=${secondRun.run_id}:${landing2.horizontal_error_m}m progress=${checkpoint.completed.length}/1628`);
  await page.screenshot({ path: path.join(evidenceDir, "03-deux-sorties-retour-h.png"), fullPage: true });
});
