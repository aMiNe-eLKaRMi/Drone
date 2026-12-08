import { expect, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

export const missionId = process.env.SAADA_MISSION_ID || "c880868e-7eb0-4d77-8a2b-c7fb931100ed";
export const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
export const missionDir = path.join(simulatorRoot, "rosbags/app_missions", missionId);
export const checkpointPath = path.join(missionDir, "checkpoint.json");

export function credential(name: string) {
  if (process.env[name]) return process.env[name]!;
  const envPath = path.resolve(process.cwd(), "../.env");
  const row = fs.readFileSync(envPath, "utf8").split(/\r?\n/).find(line => line.startsWith(`${name}=`));
  return row ? row.slice(name.length + 1).trim().replace(/^['"]|['"]$/g, "") : "";
}

// Session cache (RI-08 / A-19): the API allows 10 login attempts per account
// per 15 minutes, successful ones included, so a full Playwright run used to
// lock itself out. The first login of each account goes through the real form;
// later calls reuse its token once /api/auth/me accepts it. E2E_FRESH_LOGIN=1
// forces the form every time. Tokens stay in test-results/ (mode 600, ignored).
const SESSION_DIR = path.resolve(process.cwd(), "test-results/.sessions");
const sessionFile = (email: string) => path.join(SESSION_DIR, `${email.replace(/[^a-z0-9.@_-]/gi, "_")}.token`);

async function reuseSession(page: Page, email: string) {
  if (process.env.E2E_FRESH_LOGIN === "1" || !fs.existsSync(sessionFile(email))) return false;
  const token = fs.readFileSync(sessionFile(email), "utf8").trim();
  const me = await page.request.get("/api/auth/me", { headers: { Authorization: `Bearer ${token}` } });
  if (!me.ok() || (await me.json().catch(() => ({}))).email !== email) return false;
  await page.goto("/connexion");
  await page.evaluate(t => sessionStorage.setItem("residia.session", t), token);
  await page.goto("/app");
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });
  return true;
}

export async function login(page: Page, email = "admin@residia.demo") {
  if (await reuseSession(page, email)) return;
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });
  const token = await page.evaluate(() => sessionStorage.getItem("residia.session") || "");
  if (token) {
    fs.mkdirSync(SESSION_DIR, { recursive: true, mode: 0o700 });
    fs.writeFileSync(sessionFile(email), token, { mode: 0o600 });
  }
}

/** Poll the API without keeping the heavy Inspections page (3D + gallery)
 *  rendering: on 27 Nov an always-open headless page used ~400 % CPU during a
 *  flight and contributed to swap exhaustion and a PX4 telemetry freeze. */
export async function apiSnapshot(page: Page, token: string, id = missionId) {
  const response = await page.request.get(`/api/saada/missions/${id}`, {
    headers: { Authorization: `Bearer ${token}` }, timeout: 30_000 });
  return { status: response.status(), body: await response.json().catch(() => ({})) };
}

export async function sessionToken(page: Page) {
  return page.evaluate(() => sessionStorage.getItem("residia.session") || "");
}

export async function missionSnapshot(page: Page, id = missionId) {
  return page.evaluate(async mid => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${mid}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, body: await response.json() };
  }, id);
}

export function readCheckpoint() {
  return JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
}

export function runStatus(runPath: string) {
  const host = runPath.replace(/^\/home\/uas\/rosbags\//, `${simulatorRoot}/rosbags/`);
  try { return JSON.parse(fs.readFileSync(path.join(host, "run_status.json"), "utf8")); } catch { return null; }
}

const FAILED_MISSION = new Set(["startup_failed", "navigation_failed", "runtime_failed", "timeout"]);
const FAILED_STATE = new Set(["failed", "recovery_required", "interrupted_sitl"]);

/** Terminal verdict for one sortie; never waits on a success that cannot come. */
export type SortieVerdict =
  | { kind: "succeeded"; run: any; status: any }
  | { kind: "retried"; run: any; status: any; state: string; diagnostic: string }
  | { kind: "failed"; run: any; status: any; state: string; diagnostic: string };

export function sortieVerdict(snapshot: any, runId: string): SortieVerdict | null {
  const body = snapshot.body || {};
  const run = (body.executor?.runs || []).find((item: any) => item.run_id === runId);
  if (!run) return null;
  const status = run.run_status || runStatus(run.path);
  const state = body.executor?.state || body.status || "";
  if (status?.mission === "succeeded" && status?.return_result?.status === "returned") {
    return { kind: "succeeded", run, status };
  }
  // Aborted before arming while the campaign driver keeps running: it is
  // retrying in a fresh SITL session (bounded); not a terminal verdict.
  if (status?.flight_attempted === false && ["running", "queued"].includes(state)) {
    return { kind: "retried", run, status, state,
      diagnostic: `mission=${status.mission} reason=${status.navigation_failure_reason || status.stop_reason}` };
  }
  if ((status && FAILED_MISSION.has(status.mission)) || (FAILED_STATE.has(state) && status)) {
    const diag = body.executor?.diagnostic || body.diagnostic || {};
    const diagnostic = [
      `state=${state}`, `mission=${status?.mission}`, `stop_reason=${status?.stop_reason}`,
      `navigation_failure_reason=${status?.navigation_failure_reason}`,
      `return=${JSON.stringify(status?.return_result)}`,
      `landing=${status?.landing_result?.status}@${status?.landing_result?.horizontal_error_m}`,
      `stage=${diag.failure_stage || ""}`, `first_error=${diag.first_error || body.error || ""}`,
    ].join(" ");
    return { kind: "failed", run, status, state, diagnostic };
  }
  return null;
}
