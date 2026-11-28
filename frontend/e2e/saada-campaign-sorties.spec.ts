import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { apiSnapshot, login, missionId, missionSnapshot, readCheckpoint, sessionToken, simulatorRoot, sortieVerdict } from "./saada-helpers";

// Resume the whole-residence campaign from the visible AppDrone action, then
// follow N consecutive sorties to a terminal verdict each. A failed sortie
// ends the test with its diagnostic instead of waiting for a return that
// cannot happen.
const evidenceDir = process.env.SAADA_EVIDENCE_DIR || "../docs/validation/saada_campaign_20261127_soir";
const sorties = Number(process.env.SAADA_SORTIES || "2");
const journal = path.join(evidenceDir, "sorties.jsonl");
fs.mkdirSync(evidenceDir, { recursive: true });

function hostPath(p: string) {
  return p.replace(/^\/home\/uas\/rosbags\//, `${simulatorRoot}/rosbags/`);
}

function navigationFacts(runPath: string) {
  let log = "";
  try { log = fs.readFileSync(path.join(hostPath(runPath), "navigation.log"), "utf8"); } catch { /* absent */ }
  const trigger = log.match(/\[RETURN_TRIGGER\] (\{.*\})/);
  let returnTrigger: any = null;
  try { returnTrigger = trigger ? JSON.parse(trigger[1]) : null; } catch { returnTrigger = trigger?.[1]; }
  const plans = [...log.matchAll(/\[RETURN_ROUTE_PLAN\] (\{.*\})/g)].map(m => { try { return JSON.parse(m[1]).strategy; } catch { return "?"; } });
  const escapes = (log.match(/\[ENVELOPE_ESCAPE\]/g) || []).length;
  return { returnTrigger, returnPlanStrategies: plans, envelopeEscapes: escapes };
}

async function clickResumeAction(page: Page) {
  const actions = [
    "Réessayer après échec de démarrage",
    "Réessayer après échec avant armement",
    "Réessayer après vérification au sol",
    "Reprendre après retour confirmé au H",
    "Reprendre dans une nouvelle session SITL au H",
  ];
  for (const name of actions) {
    const button = page.getByRole("button", { name });
    if (await button.isVisible().catch(() => false)) {
      page.once("dialog", dialog => dialog.accept());
      const response = page.waitForResponse(r => r.request().method() === "POST" &&
        r.url().includes(`/api/saada/missions/${missionId}/`), { timeout: 60_000 });
      await button.click();
      const result = await response;
      console.log(`RESUME_ACTION="${name}" HTTP=${result.status()} url=${result.url()}`);
      expect([200, 202]).toContain(result.status());
      return name;
    }
  }
  return null;
}

test("campagne Saada : reprise et sorties consécutives jusqu'au verdict", async ({ page }) => {
  test.setTimeout((30 + sorties * 75) * 60_000);
  await login(page);
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${missionId}"]`).click();
  const start = await missionSnapshot(page);
  const knownRuns = new Set<string>((start.body.executor?.runs || []).map((r: any) => r.run_id));
  const active = ["running", "queued", "stop_requested"].includes(start.body.executor?.state);
  if (active) {
    // Attach to the sortie already in progress: its run has no status yet.
    const current = (start.body.executor?.runs || []).filter((r: any) => !r.run_status)
      .sort((a: any, b: any) => String(a.run_id).localeCompare(String(b.run_id))).pop();
    if (current) knownRuns.delete(current.run_id);
  }
  if (!active) {
    const action = await clickResumeAction(page);
    expect(action, "aucune action de reprise visible").not.toBeNull();
  }
  await page.screenshot({ path: path.join(evidenceDir, "01-reprise-lancee.png") });
  const token = await sessionToken(page);
  expect(token).not.toBe("");
  // Keep the browser idle during flights; reopen the page only for evidence.
  await page.goto("about:blank");
  const shoot = async (name: string) => {
    await page.goto("/app/inspections");
    await page.locator(`[data-mission-id="${missionId}"]`).click().catch(() => undefined);
    await page.waitForTimeout(4_000);
    await page.screenshot({ path: path.join(evidenceDir, name) });
    await page.goto("about:blank");
  };

  for (let index = 1; index <= sorties; index++) {
    const before = readCheckpoint();
    const doneBefore = new Set<string>(before.completed);
    let runId = "";
    const startedPolling = Date.now();
    await expect.poll(async () => {
      const snap = await apiSnapshot(page, token);
      const run = (snap.body.executor?.runs || []).find((r: any) => !knownRuns.has(r.run_id));
      runId = run?.run_id || "";
      // A mission that ends without a new run is itself a terminal verdict.
      if (!runId && ["failed", "recovery_required"].includes(snap.body.executor?.state) &&
          Date.now() - startedPolling > 90_000) {
        runId = `__terminal__ ${snap.body.executor?.state} ${JSON.stringify(snap.body.executor?.error || "")}`;
      }
      return runId;
    }, { timeout: 15 * 60_000, intervals: [3_000, 5_000] }).not.toBe("");
    if (runId.startsWith("__terminal__")) throw new Error(`Mission terminée sans nouveau run :${runId.slice(12)}`);
    knownRuns.add(runId);
    console.log(`SORTIE_${index}_RUN=${runId}`);

    let photoShot = false;
    let verdict: any = null;
    await expect.poll(async () => {
      const snap = await apiSnapshot(page, token);
      verdict = sortieVerdict(snap, runId);
      const progress = readCheckpoint().completed.length;
      if (!photoShot && progress > doneBefore.size) {
        photoShot = true;
        await shoot(`s${index}-premiere-photo-${runId}.png`);
      }
      return verdict ? verdict.kind : "pending";
    }, { timeout: 70 * 60_000, intervals: [10_000, 20_000] }).not.toBe("pending");

    if (verdict.kind === "retried") {
      fs.appendFileSync(journal, JSON.stringify({ sortie: index, run: runId, verdict: "retried",
        diagnostic: verdict.diagnostic }) + "\n");
      console.log(`SORTIE_${index}_RETRIED run=${runId} ${verdict.diagnostic}`);
      index--;
      continue;
    }
    const after = readCheckpoint();
    const newKeys = after.completed.filter((key: string) => !doneBefore.has(key));
    const status = verdict.status || {};
    const facts = navigationFacts(verdict.run.path);
    const record = {
      sortie: index, mission: missionId, run: runId, verdict: verdict.kind,
      new_points: newKeys.length, progress: `${after.completed.length}/${after.total_keys.length}`,
      first_point: status.sortie?.selected_keys?.find((key: string) => newKeys.includes(key)) || newKeys[0] || null,
      first_point_was_pending: newKeys.length ? !doneBefore.has(newKeys[0]) : null,
      return_reason: status.initial_return_reason, battery_at_return: facts.returnTrigger?.battery_percent ?? null,
      landing: status.landing_result?.status, distance_to_H_m: status.landing_result?.horizontal_error_m ?? null,
      disarm_confirmed: status.disarm_confirmed, return_plan: facts.returnPlanStrategies,
      envelope_escapes: facts.envelopeEscapes, diagnostic: verdict.kind === "failed" ? verdict.diagnostic : null,
    };
    fs.appendFileSync(journal, JSON.stringify(record) + "\n");
    console.log(`SORTIE_${index}=${JSON.stringify(record)}`);
    await shoot(`s${index}-fin-${runId}.png`);
    if (verdict.kind === "failed") {
      throw new Error(`Sortie ${index} en échec : ${verdict.diagnostic}`);
    }
    expect(status.landing_result?.status).toBe("landed_on_H");
    expect(status.landing_result?.horizontal_error_m).toBeLessThanOrEqual(0.5);
    expect(status.disarm_confirmed).toBe(true);
    expect(new Set(after.completed).size).toBe(after.completed.length);
  }
});
