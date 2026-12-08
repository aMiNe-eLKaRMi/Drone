import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { login, sessionToken, simulatorRoot } from "./saada-helpers";

// Building mission resumed from the browser until every facade view is
// photographed. Progress is read from the mission's own checkpoint between
// sorties; landing evidence from each run status (never an HTTP 200).
let missionId = process.env.RESUME_MISSION_ID || "";
const planBuilding = process.env.PLAN_BUILDING || "";   // e.g. "Bâtiment L": plan + launch from the UI
const evidenceDir = process.env.RESUME_EVIDENCE_DIR || "test-results/evidence/dernieres_simulations_20261129";
fs.mkdirSync(evidenceDir, { recursive: true });

function checkpoint() {
  try {
    const c = JSON.parse(fs.readFileSync(path.join(simulatorRoot, "rosbags/app_missions", missionId, "checkpoint.json"), "utf8"));
    return { completed: (c.completed || []).length, total: (c.total_keys || []).length };
  } catch { return { completed: -1, total: -1 }; }
}

test(`bâtiment jusqu'à couverture complète ${missionId.slice(0, 8) || planBuilding}`, async ({ page }) => {
  test.skip(!missionId && !planBuilding, "RESUME_MISSION_ID ou PLAN_BUILDING requis");
  test.setTimeout(150 * 60_000);
  await login(page);
  const auth = { Authorization: `Bearer ${await sessionToken(page)}` };
  if (!missionId) {
    await page.goto("/app/inspections");
    await page.getByRole("radio", { name: /Bâtiments/ }).click();
    await page.locator(".saada-target-list label").filter({ has: page.locator("strong", { hasText: new RegExp(`^${planBuilding}$`) }) }).locator("input").check();
    const planned = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/api/saada/missions/plan"));
    await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
    missionId = (await (await planned).json()).mission_id;
    const launch = page.getByRole("button", { name: "Lancer l’inspection" });
    await expect(launch).toBeEnabled({ timeout: 10 * 60_000 });
    await page.screenshot({ path: path.join(evidenceDir, `plan-${planBuilding.replace(/\W+/g, "_")}.png`) });
    await launch.click();
    await page.goto("about:blank");
  }
  const snap = async () => (await page.request.get(`/api/saada/missions/${missionId}`, { headers: auth, timeout: 60_000 })).json();
  const log = (event: any) => { console.log("EVENT", JSON.stringify(event)); fs.appendFileSync(path.join(evidenceDir, `reprise_${missionId.slice(0, 8)}.jsonl`), JSON.stringify({ t: new Date().toISOString(), ...event }) + "\n"); };

  let s = await snap();
  log({ step: "avant", status: s.status, checkpoint: checkpoint(), runs: (s.executor?.runs || []).map((r: any) => r.run_id) });
  if (s.status === "recovery_required") {
    await page.goto("/app/inspections");
    await page.locator(`[data-mission-id="${missionId}"]`).click();
    const resume = page.getByTestId("resume-outside-h");
    await expect(resume).toBeVisible({ timeout: 60_000 });
    await expect(resume).toBeEnabled({ timeout: 60_000 });
    await page.screenshot({ path: path.join(evidenceDir, `reprise-${missionId.slice(0, 8)}-controles.png`), fullPage: false });
    page.once("dialog", d => void d.accept());
    await resume.click();
    await expect.poll(async () => (await snap()).status, { timeout: 120_000 }).not.toBe("recovery_required");
    await page.goto("about:blank");
  }
  let lastRuns = -1;
  let lastStatus = "";
  await expect.poll(async () => {
    s = await snap();
    const runs = s.executor?.runs || [];
    if (runs.length !== lastRuns || s.status !== lastStatus) {
      const st = runs.slice(-1)[0]?.run_status || {};
      log({ status: s.status, checkpoint: checkpoint(), run: runs.slice(-1)[0]?.run_id, run_mission: st.mission,
        stop: st.stop_reason, landing: st.landing_result?.status, error_m: st.landing_result?.horizontal_error_m,
        disarm: st.disarm_confirmed, video: runs.slice(-1)[0]?.video?.state });
      lastRuns = runs.length; lastStatus = s.status;
    }
    return ["finished", "failed", "recovery_required", "interrupted_sitl"].includes(s.status) ? s.status : "pending";
  }, { timeout: 140 * 60_000, intervals: [30_000] }).not.toBe("pending");

  const runs = s.executor?.runs || [];
  const table = runs.map((r: any) => ({ run: r.run_id, mission: r.run_status?.mission, stop: r.run_status?.stop_reason,
    landing: r.run_status?.landing_result?.status, error_m: r.run_status?.landing_result?.horizontal_error_m,
    disarm: r.run_status?.disarm_confirmed, photographed: (r.run_status?.coverage_keys_photographed || []).length, video: r.video?.state }));
  log({ step: "fin", status: s.status, checkpoint: checkpoint(), runs: table });
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${missionId}"]`).click();
  await page.waitForTimeout(5_000);
  await page.screenshot({ path: path.join(evidenceDir, `reprise-${missionId.slice(0, 8)}-fin.png`), fullPage: true });
  const cp = checkpoint();
  expect(s.status).toBe("finished");
  expect(cp.completed).toBe(cp.total);
});
