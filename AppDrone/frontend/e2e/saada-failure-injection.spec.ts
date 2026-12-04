// Failure scenarios replayed IN FLIGHT on the isolated stack (doc 15).
// FAULT = executor_restart | px4_kill | camera_kill | mavros_kill
// A short apartment mission is planned and launched through the API, the
// fault is injected once the drone is airborne in coverage, then the test
// checks what the application reports. It never accepts « Mission terminée »
// after a lost PX4 or a lost link, nor a landing on H without evidence.
import { test, expect, type Page } from "@playwright/test";
import { execSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { login } from "./saada-helpers";

const fault = process.env.FAULT || "";
const target = process.env.FAULT_TARGET || "SAADA-PREVIEW-42-B12-E03-A01";   // L13
const dir = path.join(process.env.FAULT_EVIDENCE_DIR || "test-results/failure-injection", fault);
const commands: Record<string, string> = {
  executor_restart: "systemctl --user restart appdrone-executor",
  px4_kill: "docker exec uas_sim pkill -KILL -f 'bin/px4 -d'",
  camera_kill: "docker exec uas_sim pkill -KILL -f camera_bridge",
  mavros_kill: "docker exec uas_sim pkill -KILL -f mavros_node",
};

async function api(page: Page, method: "get" | "post", url: string, data?: unknown) {
  const token = await page.evaluate(() => sessionStorage.getItem("residia.session") || "");
  const response = await page.request[method](`/api${url}`, { headers: { Authorization: `Bearer ${token}` }, data, failOnStatusCode: false });
  return { status: response.status(), body: await response.json().catch(() => ({})) };
}

test(`scénario d’échec en vol : ${fault}`, async ({ page }) => {
  test.skip(!commands[fault], "FAULT inconnu ou absent");
  test.setTimeout(75 * 60_000);
  fs.mkdirSync(dir, { recursive: true });
  const log: string[] = [];
  const note = (line: string) => { log.push(`${new Date().toISOString()} ${line}`); fs.writeFileSync(path.join(dir, "timeline.txt"), log.join("\n")); };
  await login(page);

  const planned = await api(page, "post", "/saada/missions/plan", { scope: "apartments", target_references: [target] });
  expect(planned.status, JSON.stringify(planned.body)).toBeLessThan(300);
  const id = planned.body.mission_id as string;
  note(`mission ${id} planifiée`);
  let plan: any = {};
  for (let i = 0; i < 300 && !["planned", "plan_failed"].includes(plan.status); i++) {
    await page.waitForTimeout(2000); plan = (await api(page, "get", `/saada/missions/${id}/plan`)).body;
  }
  expect(plan.status).toBe("planned");
  const started = await api(page, "post", `/saada/missions/${id}/start`);
  expect(started.status, JSON.stringify(started.body)).toBeLessThan(300);
  note("vol lancé");

  // Wait until airborne in coverage (armed, live telemetry, coverage phase).
  let mission: any = {};
  for (let i = 0; i < 360; i++) {
    await page.waitForTimeout(5000);
    mission = (await api(page, "get", `/saada/missions/${id}`)).body;
    const flight = mission.executor?.flight || {};
    // Really airborne: armed AND more than 2 m above the pad (the first run
    // of px4_kill matched « NAV » while still armed on the H).
    const height = Number((flight.position_world || [])[2]);
    if (flight.armed && Number.isFinite(height) && height > 2) break;
    if (["failed", "finished", "recovery_required"].includes(mission.status)) break;
  }
  expect(mission.executor?.flight?.armed, "le drone doit être en vol avant l’injection").toBeTruthy();
  expect(Number((mission.executor?.flight?.position_world || [])[2]), "plus de 2 m au-dessus du sol").toBeGreaterThan(2);
  note(`en vol : ${JSON.stringify(mission.executor.flight.position_world)}`);
  await page.goto("/app/inspections");
  await page.locator(`.saada-history-row[data-mission-id="${id}"]`).click();
  await page.screenshot({ path: path.join(dir, "01-en-vol.png"), fullPage: true });

  execSync(commands[fault], { stdio: "inherit" });
  note(`panne injectée : ${commands[fault]}`);
  await page.waitForTimeout(8000);
  await page.screenshot({ path: path.join(dir, "02-apres-panne.png"), fullPage: true });

  // Let the system reach its terminal state (or stay locked for recovery).
  for (let i = 0; i < 360; i++) {
    mission = (await api(page, "get", `/saada/missions/${id}`)).body;
    if (["failed", "finished", "recovery_required", "interrupted_sitl"].includes(mission.status) &&
        !mission.executor?.flight?.armed) break;
    await page.waitForTimeout(5000);
  }
  const runs = mission.executor?.runs || [];
  const last = runs.at(-1)?.run_status || {};
  note(`état final : mission=${mission.status} run=${last.mission} landing=${JSON.stringify(last.landing_result)} disarm=${last.disarm_confirmed}`);
  fs.writeFileSync(path.join(dir, "final_state.json"), JSON.stringify({ mission_id: id, status: mission.status,
    executor_state: mission.executor?.state, error: mission.executor?.error, run: last }, null, 2));
  await page.reload();
  await page.locator(`.saada-history-row[data-mission-id="${id}"]`).click();
  await page.waitForTimeout(3000);
  await page.screenshot({ path: path.join(dir, "03-etat-final.png"), fullPage: true });

  if (fault === "executor_restart") {
    // The launcher runs in its own session: the flight must survive and finish normally.
    expect(mission.status).toBe("finished");
    expect(last.landing_result?.status).toBe("landed_on_H");
    expect(last.disarm_confirmed).toBe(true);
  } else {
    // Lost PX4, link or camera: never presented as a finished inspection,
    // and never left « running » forever (ISS-47: a lost PX4 hung the run).
    expect(["failed", "recovery_required", "interrupted_sitl"], "état terminal ou de récupération atteint").toContain(mission.status);
    expect(mission.status, "aucune mission en échec présentée comme réussie").not.toBe("finished");
    await expect(page.locator(".saada-status-pill")).not.toHaveText(/Mission terminée/);
    if (fault === "px4_kill" || fault === "mavros_kill") {
      // No confirmed landing without flight-controller evidence.
      expect(last.landing_result?.status, "pas d’atterrissage au H revendiqué sans preuve").not.toBe("landed_on_H");
    }
  }
});
