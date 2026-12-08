import { test, expect, Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const missionId = process.env.SAADA_RECOVERY_MISSION_ID || "451c830f-8ec5-4102-868f-0fdc50ad7fc7";
const oldRunId = "full_inspection_20261117_175650_58759";
const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
const checkpointPath = path.join(simulatorRoot, "rosbags/app_missions", missionId, "checkpoint.json");
const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_b13_sitl_recovery_20261118";
fs.mkdirSync(evidence, { recursive: true });

async function missionSnapshot(page: Page) {
  return page.evaluate(async (id) => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!response.ok) throw new Error(`mission status HTTP ${response.status}`);
    return response.json();
  }, missionId);
}

function readCheckpoint() {
  return JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
}

test("B13 : confirmer la perte SITL puis reprendre au checkpoint et finir toutes les sorties", async ({ page }) => {
  test.setTimeout(6 * 60 * 60 * 1000);
  expect(process.env.E2E_ADMIN_PASSWORD, "E2E_ADMIN_PASSWORD doit être configuré").toBeTruthy();
  const landedScreenshots = new Set<string>();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(process.env.E2E_ADMIN_PASSWORD!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });

  await page.goto("/app/inspections");
  await expect(page.locator(".saada-status-pill")).toHaveText(/Vérification nécessaire|Interrompu — session SITL perdue|Inspection échouée/, { timeout: 60_000 });
  await expect(page.getByText("17 / 96 capture(s) validée(s)", { exact: false })).toBeVisible();
  const initialCheckpoint = readCheckpoint();
  expect(initialCheckpoint.completed).toHaveLength(17);
  expect(initialCheckpoint.total_keys).toHaveLength(96);
  let snapshot = await missionSnapshot(page);
  expect(snapshot.mission_id).toBe(missionId);
  await page.screenshot({ path: path.join(evidence, "01-b13-recovery-17-sur-96.png"), fullPage: true });
  let failedStartupRunId = "";
  if (snapshot.status === "failed") {
    const failedRun = [...(snapshot.executor?.runs || [])].reverse().find((run: any) => run.run_status?.mission === "startup_failed");
    expect(failedRun, "échec de démarrage à retenter").toBeTruthy();
    failedStartupRunId = failedRun.run_id;
    await expect(page.getByRole("button", { name: "Réessayer après échec de démarrage" })).toBeEnabled();
    page.once("dialog", dialog => dialog.accept());
    const retryResponsePromise = page.waitForResponse(response => response.request().method() === "POST" && response.url().includes(`/api/saada/missions/${missionId}/retry-safe-startup`));
    await page.getByRole("button", { name: "Réessayer après échec de démarrage" }).click();
    const retryResponse = await retryResponsePromise;
    expect(retryResponse.status()).toBe(200);
    await page.screenshot({ path: path.join(evidence, "03-b13-reprise-apres-echec-demarrage.png"), fullPage: true });
  } else {
    if (snapshot.status === "recovery_required") {
      expect(fs.existsSync(path.join(simulatorRoot, "rosbags/full_inspection_20261117_175650_58759/run_status.json"))).toBe(false);
      await expect(page.getByTestId("confirm-sitl-loss")).toBeEnabled({ timeout: 90_000 });
      const recoveryPanel = page.getByRole("region", { name: "Récupération après perte de session Gazebo/PX4 SITL" });
      await expect(recoveryPanel).toBeVisible();
      page.once("dialog", dialog => dialog.accept());
      const confirmResponsePromise = page.waitForResponse(response => response.request().method() === "POST" && response.url().includes(`/api/saada/missions/${missionId}/confirm-sitl-loss`));
      await page.getByTestId("confirm-sitl-loss").click();
      expect((await confirmResponsePromise).status()).toBe(200);
    } else {
      expect(snapshot.status).toBe("interrupted_sitl");
      const oldStatus = JSON.parse(fs.readFileSync(path.join(simulatorRoot, "rosbags", oldRunId, "run_status.json"), "utf8"));
      expect(oldStatus.mission).toBe("interrupted_session_lost");
      expect(oldStatus.export).toBe("interrupted_unfinalized");
      expect(oldStatus.landing_result.status).toBe("unconfirmed");
      expect(oldStatus.landing_confirmed).toBe(false);
      expect(oldStatus.disarm_confirmed).toBe(false);
    }
    await expect(page.locator(".saada-status-pill")).toHaveText("Interrompu — session SITL perdue", { timeout: 30_000 });
    await expect(page.getByText("Non confirmé — session SITL perdue", { exact: true })).toBeVisible();
    await expect(page.getByText("17/96 preuves vérifiées", { exact: false }).first()).toBeVisible();
    await expect(page.getByTestId("resume-sitl-mission")).toBeEnabled();
    await page.screenshot({ path: path.join(evidence, "02-b13-session-perdue-atterrissage-non-confirme.png"), fullPage: true });
    page.once("dialog", dialog => dialog.accept());
    const resumeResponsePromise = page.waitForResponse(response => response.request().method() === "POST" && response.url().includes(`/api/saada/missions/${missionId}/resume-sitl-loss`));
    await page.getByTestId("resume-sitl-mission").click();
    expect((await resumeResponsePromise).status()).toBe(202);
    expect(readCheckpoint().completed).toHaveLength(17);
  }

  snapshot = null;
  let newRun: any = null;
  await expect.poll(async () => {
    snapshot = await missionSnapshot(page);
    newRun = snapshot.executor?.runs?.find((run: any) => run.run_id !== oldRunId && run.run_id !== failedStartupRunId);
    return newRun?.run_id || "";
  }, { timeout: 5 * 60_000, intervals: [1000, 2000, 5000] }).not.toBe("");
  expect(snapshot.mission_id).toBe(missionId);
  expect(snapshot.status).toMatch(/queued|running/);
  const newRunDir = newRun.path;
  await expect.poll(() => fs.existsSync(path.join(newRunDir, "coverage_plan.json")), {
    timeout: 20 * 60_000, intervals: [1000, 3000, 8000],
  }).toBe(true);

  const newPlan = JSON.parse(fs.readFileSync(path.join(newRunDir, "coverage_plan.json"), "utf8"));
  const firstRemainingKey = newPlan.sortie?.selected_keys?.[0];
  expect(firstRemainingKey, "la première route reprise doit cibler un point du plan").toBeTruthy();
  expect(initialCheckpoint.completed).not.toContain(firstRemainingKey);
  console.log(`B13_RESUME_MISSION=${missionId}`);
  console.log(`B13_NEW_RUN=${newRun.run_id}`);
  console.log(`B13_FIRST_REMAINING_KEY=${firstRemainingKey}`);
  console.log(`B13_RESUME_PLAN=${path.join(newRunDir, "coverage_plan.json")}`);

  let checkpointAtPhoto: any = null;
  await expect.poll(() => {
    checkpointAtPhoto = readCheckpoint();
    return checkpointAtPhoto.completed.length;
  }, { timeout: 45 * 60_000, intervals: [2000, 5000, 10000] }).toBeGreaterThan(17);
  expect(checkpointAtPhoto.completed).toContain(firstRemainingKey);
  await expect(page.getByRole("button", { name: "Arrêter et revenir au H" })).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: path.join(evidence, "03-b13-reprise-premiere-nouvelle-photo.png"), fullPage: true });

  const startedAt = Date.now();
  let previousLandingCount = 0;
  let lastLoggedState = "";
  while (Date.now() - startedAt < 5 * 60 * 60 * 1000) {
    snapshot = await missionSnapshot(page);
    const state = snapshot.status;
    if (state !== lastLoggedState) {
      console.log(`B13_STATE=${state} captures=${readCheckpoint().completed.length}/96`);
      lastLoggedState = state;
    }
    const runs = (snapshot.executor?.runs || []).filter((run: any) => run.run_id !== oldRunId && run.run_id !== failedStartupRunId);
    const landed = runs.filter((run: any) => {
      const result = run.run_status?.landing_result || run.run_status?.return_result || run.mission_summary?.landing_result || run.mission_summary?.return_result;
      return result?.status === "landed_on_H" && Number(result.horizontal_error_m) < 0.5;
    });
    if (landed.length > previousLandingCount) {
      for (const run of landed.slice(previousLandingCount)) {
        const filename = `04-b13-retour-h-${run.run_id}.png`;
        if (landedScreenshots.has(run.run_id)) continue;
        landedScreenshots.add(run.run_id);
        await page.screenshot({ path: path.join(evidence, filename), fullPage: true });
        console.log(`B13_LANDING=${run.run_id} ${JSON.stringify(run.run_status?.landing_result || run.run_status?.return_result || run.mission_summary?.landing_result || run.mission_summary?.return_result)}`);
      }
      previousLandingCount = landed.length;
    }
    if (["failed", "recovery_required", "interrupted_sitl"].includes(state)) {
      await page.screenshot({ path: path.join(evidence, `99-b13-echec-${state}.png`), fullPage: true });
      throw new Error(`B13 s’est interrompu à l’état ${state}: ${snapshot.error || snapshot.executor?.error || "motif absent"}`);
    }
    if (state === "finished") break;
    await page.waitForTimeout(10_000);
  }
  expect(snapshot?.status, "la mission B13 doit se terminer dans le délai").toBe("finished");
  const finalCheckpoint = readCheckpoint();
  expect(finalCheckpoint.total_keys).toHaveLength(96);
  expect(finalCheckpoint.completed).toHaveLength(96);
  expect(finalCheckpoint.observations).toHaveLength(96);

  const finalRuns = (snapshot.executor?.runs || []).filter((run: any) => run.run_id !== oldRunId && run.run_id !== failedStartupRunId);
  expect(finalRuns.length).toBeGreaterThan(0);
  for (const run of finalRuns) {
    const landing = run.run_status?.landing_result || run.run_status?.return_result || run.mission_summary?.landing_result || run.mission_summary?.return_result;
    expect(landing?.status, `${run.run_id} doit confirmer son atterrissage`).toBe("landed_on_H");
    expect(Number(landing.horizontal_error_m), `${run.run_id} doit atterrir à moins de 0,5 m du H`).toBeLessThan(0.5);
  }
  await page.screenshot({ path: path.join(evidence, "98-b13-couverture-complete-96-sur-96.png"), fullPage: true });
  console.log(`B13_FINAL_RUNS=${finalRuns.map((run: any) => run.run_id).join(",")}`);
  console.log(`B13_FINAL_COVERAGE=${finalCheckpoint.completed.length}/${finalCheckpoint.total_keys.length}`);
});
