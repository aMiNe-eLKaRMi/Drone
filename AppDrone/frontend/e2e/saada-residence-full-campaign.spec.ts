import { test, expect, Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_full_campaign_20261119";
fs.mkdirSync(evidence, { recursive: true });

async function missionSnapshot(page: Page, missionId: string) {
  return page.evaluate(async (id) => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, body: await response.json() };
  }, missionId);
}

function stableKey(w: any) {
  return JSON.stringify([w.building_id, w.facade_id, w.floor_ref ?? null, Number(Number(w.sample).toFixed(8))]);
}

test("Saada : campagne complète depuis AppDrone, checkpoint neuf et reprises vérifiées", async ({ page }) => {
  test.setTimeout(48 * 60 * 60 * 1000);
  const password = process.env.E2E_ADMIN_PASSWORD;
  expect(password, "E2E_ADMIN_PASSWORD must be supplied from the local .env").toBeTruthy();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });
  await page.goto("/app/inspections");
  await expect(page.getByRole("radio", { name: /Toute la résidence/ })).toBeVisible({ timeout: 30_000 });

  await page.getByRole("radio", { name: /Toute la résidence/ }).click();
  const planRequest = page.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/api/saada/missions/plan"));
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  const planRequestResponse = await planRequest;
  expect(planRequestResponse.status()).toBe(200);
  const created = await planRequestResponse.json();
  const missionId = created.mission_id as string;
  console.log(`RESIDENCE_MISSION_ID=${missionId}`);

  const launch = page.getByRole("button", { name: "Lancer l’inspection", exact: true });
  await expect(launch).toBeVisible({ timeout: 15 * 60_000 });
  await expect(launch).toBeEnabled();
  await expect(page.locator(".saada-launchbar")).toContainText("Résidence entière");
  const planResult = await page.evaluate(async (id) => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}/plan`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, body: await response.json() };
  }, missionId);
  expect(planResult.status).toBe(200);
  expect(planResult.body.status).toBe("planned");
  const plan = planResult.body.plan;
  expect(plan.scope).toBe("residence");
  expect(plan.target_references).toEqual([]);
  expect(plan.validation_limit ?? null).toBeNull();
  expect(plan.executor_busy).not.toBe(true);
  expect(plan.inspection_points).toBeGreaterThan(0);
  const plannedKeys = new Set((plan.waypoints || []).map(stableKey));
  expect(plannedKeys.size).toBe(plan.inspection_points);
  const plannedByFacade: Record<string, number> = {};
  for (const waypoint of plan.waypoints || []) {
    const facade = `${waypoint.building_id}/${waypoint.facade_id}`;
    plannedByFacade[facade] = (plannedByFacade[facade] || 0) + 1;
  }
  console.log(`RESIDENCE_PLAN ${JSON.stringify({ missionId, checkpoint: `${simulatorRoot}/rosbags/app_missions/${missionId}/checkpoint.json`, points: plan.inspection_points, buildings: plan.building_count, transits: plan.transit_segments, unavailableViews: plan.unavailable_views?.length || 0, unavailableTargets: plan.unavailable_targets || [], plannedByFacade })}`);
  await page.screenshot({ path: path.join(evidence, "01-plan-residence-entiere.png"), fullPage: true });

  const startResponsePromise = page.waitForResponse((r) => r.request().method() === "POST" && r.url() === `${new URL(page.url()).origin}/api/saada/missions/${missionId}/start`);
  await launch.click();
  const startResponse = await startResponsePromise;
  expect([200, 202]).toContain(startResponse.status());
  console.log(`RESIDENCE_START_HTTP=${startResponse.status()} mission=${missionId}`);
  await page.screenshot({ path: path.join(evidence, "02-campagne-lancee.png"), fullPage: true });

  const checkpointPath = path.join(simulatorRoot, "rosbags/app_missions", missionId, "checkpoint.json");
  const seenRuns = new Set<string>();
  const landingLogged = new Set<string>();
  const completedStates = new Map<string, any>();
  let lastProgress = "";
  let state: any = null;
  const deadline = Date.now() + 47 * 60 * 60 * 1000;
  while (Date.now() < deadline) {
    const snapshot = await missionSnapshot(page, missionId);
    expect(snapshot.status, `mission status HTTP ${snapshot.status}`).toBe(200);
    state = snapshot.body;
    const runs: any[] = state.executor?.runs || [];
    for (const run of runs) {
      const runId = String(run.run_id);
      if (!seenRuns.has(runId)) {
        seenRuns.add(runId);
        console.log(`RESIDENCE_RUN_STARTED ${JSON.stringify({ mission: missionId, run_id: runId, path: run.path })}`);
      }
      const result = run.run_status || run.mission_summary || {};
      const landing = result.landing_result;
      if (landing?.status && !landingLogged.has(runId)) {
        landingLogged.add(runId);
        completedStates.set(runId, result);
        console.log(`RESIDENCE_SORTIE_RESULT ${JSON.stringify({ run_id: runId, mission: result.mission, stop_reason: result.stop_reason, completed: result.inspection_result?.completed_points ?? result.inspection_waypoints_completed, planned: result.inspection_result?.planned_points ?? result.inspection_waypoints_generated, landing, return_result: result.return_result, sortie: result.sortie })}`);
        if (landing.status !== "landed_on_H" || Number(landing.horizontal_error_m) >= 0.5) {
          throw new Error(`Sortie ${runId} sans retour confirmé au H: ${landing.status}, ${landing.horizontal_error_m} m`);
        }
        await page.screenshot({ path: path.join(evidence, `retour-h-${runId}.png`), fullPage: true });
      }
    }

    let checkpoint: any = null;
    if (fs.existsSync(checkpointPath)) {
      checkpoint = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
      const progress = `${checkpoint.completed?.length || 0}/${checkpoint.total_keys?.length || plan.inspection_points}`;
      if (progress !== lastProgress) {
        lastProgress = progress;
        console.log(`RESIDENCE_PROGRESS mission=${missionId} checkpoint=${progress} runs=${seenRuns.size} state=${state.status}`);
      }
    }

    if (["failed", "recovery_required", "interrupted_sitl"].includes(state.status)) {
      const lastRun = runs.at(-1);
      const reason = state.error || state.executor?.error || lastRun?.run_status?.navigation_failure_reason || lastRun?.first_error || "motif absent";
      throw new Error(`Campagne interrompue: state=${state.status}, mission=${missionId}, run=${lastRun?.run_id || "aucun"}, reason=${reason}, checkpoint=${checkpoint?.completed?.length || 0}/${checkpoint?.total_keys?.length || plan.inspection_points}`);
    }
    if (state.status === "finished") break;
    await page.waitForTimeout(10_000);
  }
  expect(state?.status, "la campagne doit se terminer").toBe("finished");

  const finalSnapshot = await missionSnapshot(page, missionId);
  expect(finalSnapshot.status).toBe(200);
  state = finalSnapshot.body;
  const final = JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  const completed = new Set(final.completed || []);
  const missing = [...plannedKeys].filter((key) => !completed.has(key));
  const completedByFacade: Record<string, number> = {};
  for (const key of completed) {
    const [building, facade] = JSON.parse(key);
    const label = `${building}/${facade}`;
    completedByFacade[label] = (completedByFacade[label] || 0) + 1;
  }
  const remainingByFacade: Record<string, number> = {};
  for (const key of missing) {
    const [building, facade] = JSON.parse(key);
    const label = `${building}/${facade}`;
    remainingByFacade[label] = (remainingByFacade[label] || 0) + 1;
  }
  console.log(`RESIDENCE_FINAL ${JSON.stringify({ mission_id: missionId, status: state.status, planned_points: plannedKeys.size, photographed_distinct: completed.size, observations: final.observations?.length || 0, remaining: missing.length, failures: final.failed, unavailableViews: plan.unavailable_views, unavailableTargets: plan.unavailable_targets, runs: (state.executor?.runs || []).map((r: any) => ({ run_id: r.run_id, path: r.path, stop_reason: r.run_status?.stop_reason || r.mission_summary?.stop_reason, landing: r.run_status?.landing_result || r.mission_summary?.landing_result, first_recovered_key: r.run_status?.sortie?.selected_keys?.[0] || r.mission_summary?.sortie?.selected_keys?.[0] })), completedByFacade, remainingByFacade })}`);
  expect(missing).toEqual([]);
  expect(final.failed || []).toHaveLength(0);
  expect(completedStates.size).toBeGreaterThan(1);

  await page.goto("/app/inspections");
  await page.screenshot({ path: path.join(evidence, "99-campagne-terminee.png"), fullPage: true });
});
