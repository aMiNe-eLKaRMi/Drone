import { test, expect, Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const missionId = process.env.SAADA_RECOVERY_MISSION_ID || "451c830f-8ec5-4102-868f-0fdc50ad7fc7";
const oldRunId = "full_inspection_20261117_175650_58759";
const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
const checkpointPath = path.join(simulatorRoot, "rosbags/app_missions", missionId, "checkpoint.json");
const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_b13_sitl_recovery_20261118/screenshots";
fs.mkdirSync(evidence, { recursive: true });

async function snapshot(page: Page) {
  return page.evaluate(async (id) => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    if (!response.ok) throw new Error(`mission status HTTP ${response.status}`);
    return response.json();
  }, missionId);
}
const checkpoint = () => JSON.parse(fs.readFileSync(checkpointPath, "utf8"));

test("B13 : reprendre après retour H vérifié et terminer la couverture", async ({ page }) => {
  test.setTimeout(6 * 60 * 60 * 1000);
  let outsideHRestartUsed: boolean;
  let startupRetryUsed = false;
  expect(process.env.E2E_ADMIN_PASSWORD).toBeTruthy();
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(process.env.E2E_ADMIN_PASSWORD!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });
  await page.evaluate(id => localStorage.setItem("residia.saada.selectedMissionId", id), missionId);
  await page.goto("/app/inspections");
  await expect(page.locator(".saada-status-pill")).toBeVisible({ timeout: 30_000 });

  let state = await snapshot(page);
  expect(state.mission_id).toBe(missionId);
  const alreadyRunning = ["running","queued","stop_requested"].includes(state.status);
  const initialRuns: any[] = state.executor?.runs || [];
  const priorOutsideH = [...initialRuns].reverse().find((r: any) => r.run_status?.landing_result?.status === "outside_H");
  outsideHRestartUsed = !!priorOutsideH && priorOutsideH.run_id !== initialRuns.at(-1)?.run_id;
  const startCount = checkpoint().completed.length;
  expect(startCount).toBeGreaterThanOrEqual(24);
  const latest = [...(state.executor?.runs || [])].at(-1);
  if (alreadyRunning) {
    console.log(`B13_MONITOR_EXISTING ${state.executor?.runs?.at(-1)?.run_id || "run en initialisation"} checkpoint=${startCount}/96`);
  } else if (state.status === "failed" && latest?.run_status?.mission === "startup_failed") {
    expect(String(latest.run_status.navigation_failure_reason || latest.first_error || "").trim()).not.toBe("");
    await expect(page.getByRole("button", { name: "Réessayer après échec de démarrage" })).toBeEnabled({ timeout: 30_000 });
    await page.screenshot({ path: path.join(evidence, "09-b13-echec-avant-navigation.png"), fullPage: true });
    page.once("dialog", dialog => dialog.accept());
    const responsePromise = page.waitForResponse(r => r.request().method() === "POST" && r.url().includes(`/api/saada/missions/${missionId}/retry-safe-startup`));
    await page.getByRole("button", { name: "Réessayer après échec de démarrage" }).click();
    expect((await responsePromise).status()).toBe(200);
    startupRetryUsed = true;
    console.log(`B13_SAFE_STARTUP_RETRY ${latest.run_id} checkpoint=${checkpoint().completed.length}/96`);
  } else if (state.status === "finished") {
    console.log(`B13_ALREADY_FINISHED ${missionId} checkpoint=${startCount}/96`);
  } else {
    expect(["failed","recovery_required"]).toContain(state.status);
    const navigationFailure = [...(state.executor?.runs || [])].reverse().find((r: any) => r.run_status?.mission === "navigation_failed");
    expect(navigationFailure, "dernier run de navigation disponible").toBeTruthy();
    const failedRun = navigationFailure;
    const landing = failedRun.run_status.landing_result;
    expect(landing.armed ?? failedRun.run_status.armed).not.toBe(true);
    if (state.status === "failed") {
    expect(failedRun.run_status.return_result.status).toBe("returned");
    expect(landing.status).toBe("landed_on_H");
    expect(Number(landing.horizontal_error_m)).toBeLessThan(0.5);
    await expect(page.getByTestId("resume-safe-landing")).toBeVisible({ timeout: 30_000 });
    await page.screenshot({ path: path.join(evidence, "05-b13-retour-h-erreur-fraicheur.png"), fullPage: true });
    page.once("dialog", dialog => dialog.accept());
    const responsePromise = page.waitForResponse(r => r.request().method() === "POST" && r.url().includes(`/api/saada/missions/${missionId}/resume-after-safe-landing`));
    await page.getByTestId("resume-safe-landing").click();
    expect((await responsePromise).status()).toBe(200);
    } else {
    expect(failedRun.run_status.return_result.status).toBe("failed");
    expect(landing.status).toBe("outside_H");
    expect(Number(landing.horizontal_error_m)).toBeGreaterThan(0.5);
    await expect(page.getByTestId("resume-outside-h")).toBeEnabled({ timeout: 60_000 });
    await page.screenshot({ path: path.join(evidence, `08-b13-reprise-explicite-apres-${failedRun.run_id}.png`), fullPage: true });
    page.once("dialog", dialog => dialog.accept());
    const responsePromise = page.waitForResponse(r => r.request().method() === "POST" && r.url().includes(`/api/saada/missions/${missionId}/resume-after-outside-h`));
    await page.getByTestId("resume-outside-h").click();
    expect((await responsePromise).status()).toBe(200);
    outsideHRestartUsed = true;
    console.log(`B13_OUTSIDE_H_RECOVERY ${failedRun.run_id} checkpoint=${checkpoint().completed.length}/96`);
    }
  }

  const existingRuns = new Set((state.executor.runs || []).map((r: any) => r.run_id));
  // If this browser run is attached after the recovery click was accepted,
  // continue tracking the active latest sortie as newly launched evidence.
  const activeRunId = alreadyRunning ? state.executor?.runs?.at(-1)?.run_id : undefined;
  if (activeRunId) existingRuns.delete(activeRunId);
  const newlyLaunched: any[] = [];
  const landedScreenshots = new Set<string>();
  const deadline = Date.now() + 5 * 60 * 60 * 1000;
  while (Date.now() < deadline) {
    state = await snapshot(page);
    const runs: any[] = state.executor?.runs || [];
    for (const run of runs) {
      if (run.run_id === oldRunId) continue;
      const result = run.run_status?.landing_result || run.mission_summary?.landing_result;
      if (result?.status === "landed_on_H" && Number(result.horizontal_error_m) < 0.5 && !landedScreenshots.has(run.run_id)) {
        landedScreenshots.add(run.run_id);
        await page.screenshot({ path: path.join(evidence, `06-b13-sortie-h-${run.run_id}.png`), fullPage: true });
        console.log(`B13_LANDING ${run.run_id} ${JSON.stringify(result)}`);
      }
      if (!existingRuns.has(run.run_id) && !newlyLaunched.some(x => x.run_id === run.run_id)) {
        newlyLaunched.push(run);
        console.log(`B13_RUN ${run.run_id} checkpoint=${checkpoint().completed.length}/96`);
      }
    }
    if (state.status === "failed") {
      const latestNewRun = [...runs].reverse().find((r: any) => !existingRuns.has(r.run_id));
      if (startupRetryUsed && latestNewRun?.run_status?.mission === "startup_failed") {
        throw new Error(`Nouvel échec avant décollage (${latestNewRun.run_id}): ${latestNewRun.first_error || latestNewRun.run_status.navigation_failure_reason || "cause absente"}; checkpoint conservé.`);
      }
      const failed = (latestNewRun?.run_status?.mission === "navigation_failed" ? latestNewRun : null) ||
        [...runs].reverse().find((r: any) => r.run_status?.mission === "navigation_failed");
      const safe = failed?.run_status?.return_result?.status === "returned" && failed?.run_status?.landing_result?.status === "landed_on_H" && Number(failed.run_status.landing_result.horizontal_error_m) < 0.5;
      if (!safe) throw new Error(`Arrêt sans retour H sûr: ${state.error || state.executor?.error || "cause absente"}`);
      await page.screenshot({ path: path.join(evidence, `07-b13-echec-retour-sur-h-${failed.run_id}.png`), fullPage: true });
      page.once("dialog", dialog => dialog.accept());
      const resume = page.waitForResponse(r => r.request().method() === "POST" && r.url().includes(`/api/saada/missions/${missionId}/resume-after-safe-landing`));
      await page.getByTestId("resume-safe-landing").click();
      expect((await resume).status()).toBe(200);
      console.log(`B13_SAFE_RETRY ${failed.run_id} checkpoint=${checkpoint().completed.length}/96`);
    } else if (state.status === "recovery_required") {
      if (outsideHRestartUsed) {
        // The mission status can remain recovery_required briefly after the
        // explicit restart is accepted. Do not mistake the historical
        // outside-H run for the result of the new sortie.
        const latest = runs.at(-1);
        if (!latest || existingRuns.has(latest.run_id)) {
          await page.waitForTimeout(10_000);
          continue;
        }
        const latestStatus = latest.run_status || {};
        const latestLanding = latestStatus.landing_result || {};
        if (latestLanding.status === "outside_H") {
          throw new Error(`Nouvel atterrissage hors H après reprise explicite (${latest.run_id}, ${latestLanding.horizontal_error_m} m); arrêt sans autre décollage automatique.`);
        }
        if (latestStatus.mission && latestStatus.mission !== "succeeded") {
          throw new Error(`Nouvelle sortie B13 interrompue (${latest.run_id}, mission=${latestStatus.mission}, retour=${latestStatus.return_result?.status || "non confirmé"}); checkpoint préservé.`);
        }
        await page.waitForTimeout(10_000);
        continue;
      }
      const outside = [...runs].reverse().find((r: any) => r.run_status?.landing_result?.status === "outside_H");
      if (!outside || Number(outside.run_status.landing_result.horizontal_error_m) <= 0.5) {
        throw new Error(`Récupération requise: ${state.status}; aucune fin hors H vérifiée pour une reprise explicite.`);
      }
      await expect(page.getByTestId("resume-outside-h")).toBeEnabled({ timeout: 60_000 });
      await page.screenshot({ path: path.join(evidence, `08-b13-reprise-apres-${outside.run_id}.png`), fullPage: true });
      page.once("dialog", dialog => dialog.accept());
      const resume = page.waitForResponse(r => r.request().method() === "POST" && r.url().includes(`/api/saada/missions/${missionId}/resume-after-outside-h`));
      await page.getByTestId("resume-outside-h").click();
      expect((await resume).status()).toBe(200);
      outsideHRestartUsed = true;
      console.log(`B13_OUTSIDE_H_RECOVERY ${outside.run_id} checkpoint=${checkpoint().completed.length}/96`);
    } else if (state.status === "interrupted_sitl") {
      throw new Error("Récupération requise: session SITL perdue; reprise interrompue sans confirmation distincte.");
    } else if (state.status === "finished") break;
    await page.waitForTimeout(10_000);
  }
  expect(state.status, "la campagne B13 doit se terminer").toBe("finished");
  const final = checkpoint();
  expect(final.total_keys).toHaveLength(96);
  expect(final.completed).toHaveLength(96);
  // A waypoint can yield multiple valid photos (for example, a retake).
  // Coverage is counted by stable point key; capture records are checked for
  // import duplication independently instead of requiring one photo per key.
  const observedCoverage = new Set(final.observations.map((item: any) => item.coverage_key));
  expect(observedCoverage.size).toBe(96);
  const captureIdentities = final.observations.map((item: any) => `${item.run}:${item.request_id}`);
  expect(new Set(captureIdentities).size).toBe(final.observations.length);
  expect(new Set(final.observations.map((item: any) => item.image_sha256)).size).toBe(final.observations.length);
  const finalRun = [...(state.executor?.runs || [])].at(-1);
  expect(finalRun?.run_id).toBe("full_inspection_20261118_215434_102638");
  const finalStatus = finalRun?.run_status || finalRun?.mission_summary;
  expect(finalStatus?.landing_result?.status).toBe("landed_on_H");
  expect(Number(finalStatus?.landing_result?.horizontal_error_m)).toBeLessThan(0.5);
  const progress = page.getByRole("progressbar", { name: "Progression cumulée des points photo distincts avec capture valide" });
  await expect(progress).toHaveAttribute("aria-valuenow", "96");
  await expect(page.getByText("96 / 96 point(s) photo validé(s)", { exact: false })).toBeVisible();
  // Earlier recovery attempts may correctly remain outside H in the
  // historical mission record. Only sorties launched by this browser run
  // are expected to satisfy the new landing assertion.
  const finalRuns = newlyLaunched;
  for (const run of finalRuns) {
    const result = run.run_status?.landing_result || run.mission_summary?.landing_result;
    expect(result?.status, `${run.run_id} landing`).toBe("landed_on_H");
    expect(Number(result.horizontal_error_m)).toBeLessThan(0.5);
  }
  await page.screenshot({ path: path.join(evidence, "98-b13-couverture-complete-96-sur-96.png"), fullPage: true });
  const firstPhoto = page.locator(".saada-gallery .saada-photo-card").first();
  await expect(firstPhoto).toBeVisible({ timeout: 30_000 });
  await firstPhoto.click();
  const lightbox = page.getByRole("dialog", { name: "Détail de la capture" });
  await expect(lightbox).toBeVisible();
  await expect(lightbox.locator("img").first()).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "99-b13-galerie-ouverte.png"), fullPage: true });
  console.log(`B13_FINAL ${missionId} ${finalRuns.map((r: any) => r.run_id).join(",")} ${final.completed.length}/96`);
});
