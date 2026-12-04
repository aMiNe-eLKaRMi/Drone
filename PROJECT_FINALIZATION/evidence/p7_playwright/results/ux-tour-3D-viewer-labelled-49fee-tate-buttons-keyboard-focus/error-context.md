# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: ux-tour.spec.ts >> 3D viewer: labelled buildings, zoom/rotate buttons, keyboard focus
- Location: e2e/ux-tour.spec.ts:80:1

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByRole('heading', { name: /Bonjour,/ })
Expected: visible
Timeout: 30000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" getByRole('heading', { name: /Bonjour,/ }) with timeout 30000ms
  - waiting for getByRole('heading', { name: /Bonjour,/ })

```

```yaml
- complementary:
  - img
  - text: résidia.
  - img
  - text: L’immobilier, dans la durée.
  - heading "Chaque adresse mérite toute votre attention." [level=1]
  - paragraph: Un espace commun pour suivre vos biens, entretenir la confiance et voir plus loin.
  - text: GESTION IMMOBILIÈRE & MAINTENANCE Depuis le premier jour.
- main:
  - img
  - heading "Bienvenue chez vous." [level=2]
  - paragraph: Connectez-vous pour prendre soin de votre patrimoine.
  - text: Adresse email
  - textbox "Adresse email":
    - /placeholder: vous@exemple.ma
    - text: admin@residia.demo
  - text: Mot de passe
  - textbox "Mot de passe Afficher le mot de passe":
    - /placeholder: Votre mot de passe
    - text: DemoResidia2026!
  - button "Afficher le mot de passe":
    - img
  - link "Mot de passe oublié ?":
    - /url: /mot-de-passe-oublie
  - alert: Trop de tentatives. Réessayez dans 15 minutes.
  - button "Se connecter":
    - text: Se connecter
    - img
  - img
  - text: Un accès personnel. Des informations protégées. © 2026 Résidia · Votre patrimoine, en confiance.
```

# Test source

```ts
  1  | import { expect, type Page } from "@playwright/test";
  2  | import fs from "node:fs";
  3  | import path from "node:path";
  4  | 
  5  | export const missionId = process.env.SAADA_MISSION_ID || "c880868e-7eb0-4d77-8a2b-c7fb931100ed";
  6  | export const simulatorRoot = process.env.SIMULATOR_ROOT || "/home/amine/Project/Autonomous-Drone-Inspection";
  7  | export const missionDir = path.join(simulatorRoot, "rosbags/app_missions", missionId);
  8  | export const checkpointPath = path.join(missionDir, "checkpoint.json");
  9  | 
  10 | export function credential(name: string) {
  11 |   if (process.env[name]) return process.env[name]!;
  12 |   const envPath = path.resolve(process.cwd(), "../.env");
  13 |   const row = fs.readFileSync(envPath, "utf8").split(/\r?\n/).find(line => line.startsWith(`${name}=`));
  14 |   return row ? row.slice(name.length + 1).trim().replace(/^['"]|['"]$/g, "") : "";
  15 | }
  16 | 
  17 | export async function login(page: Page, email = "admin@residia.demo") {
  18 |   await page.goto("/connexion");
  19 |   await page.getByLabel("Adresse email").fill(email);
  20 |   await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
  21 |   await page.getByRole("button", { name: "Se connecter", exact: true }).click();
> 22 |   await expect(page.getByRole("heading", { name: /Bonjour,/ })).toBeVisible({ timeout: 30_000 });
     |                                                                 ^ Error: expect(locator).toBeVisible() failed
  23 | }
  24 | 
  25 | /** Poll the API without keeping the heavy Inspections page (3D + gallery)
  26 |  *  rendering: on 27 Nov an always-open headless page used ~400 % CPU during a
  27 |  *  flight and contributed to swap exhaustion and a PX4 telemetry freeze. */
  28 | export async function apiSnapshot(page: Page, token: string, id = missionId) {
  29 |   const response = await page.request.get(`/api/saada/missions/${id}`, {
  30 |     headers: { Authorization: `Bearer ${token}` }, timeout: 30_000 });
  31 |   return { status: response.status(), body: await response.json().catch(() => ({})) };
  32 | }
  33 | 
  34 | export async function sessionToken(page: Page) {
  35 |   return page.evaluate(() => sessionStorage.getItem("residia.session") || "");
  36 | }
  37 | 
  38 | export async function missionSnapshot(page: Page, id = missionId) {
  39 |   return page.evaluate(async mid => {
  40 |     const token = sessionStorage.getItem("residia.session");
  41 |     const response = await fetch(`/api/saada/missions/${mid}`, {
  42 |       headers: token ? { Authorization: `Bearer ${token}` } : {},
  43 |     });
  44 |     return { status: response.status, body: await response.json() };
  45 |   }, id);
  46 | }
  47 | 
  48 | export function readCheckpoint() {
  49 |   return JSON.parse(fs.readFileSync(checkpointPath, "utf8"));
  50 | }
  51 | 
  52 | export function runStatus(runPath: string) {
  53 |   const host = runPath.replace(/^\/home\/uas\/rosbags\//, `${simulatorRoot}/rosbags/`);
  54 |   try { return JSON.parse(fs.readFileSync(path.join(host, "run_status.json"), "utf8")); } catch { return null; }
  55 | }
  56 | 
  57 | const FAILED_MISSION = new Set(["startup_failed", "navigation_failed", "runtime_failed", "timeout"]);
  58 | const FAILED_STATE = new Set(["failed", "recovery_required", "interrupted_sitl"]);
  59 | 
  60 | /** Terminal verdict for one sortie; never waits on a success that cannot come. */
  61 | export type SortieVerdict =
  62 |   | { kind: "succeeded"; run: any; status: any }
  63 |   | { kind: "retried"; run: any; status: any; state: string; diagnostic: string }
  64 |   | { kind: "failed"; run: any; status: any; state: string; diagnostic: string };
  65 | 
  66 | export function sortieVerdict(snapshot: any, runId: string): SortieVerdict | null {
  67 |   const body = snapshot.body || {};
  68 |   const run = (body.executor?.runs || []).find((item: any) => item.run_id === runId);
  69 |   if (!run) return null;
  70 |   const status = run.run_status || runStatus(run.path);
  71 |   const state = body.executor?.state || body.status || "";
  72 |   if (status?.mission === "succeeded" && status?.return_result?.status === "returned") {
  73 |     return { kind: "succeeded", run, status };
  74 |   }
  75 |   // Aborted before arming while the campaign driver keeps running: it is
  76 |   // retrying in a fresh SITL session (bounded); not a terminal verdict.
  77 |   if (status?.flight_attempted === false && ["running", "queued"].includes(state)) {
  78 |     return { kind: "retried", run, status, state,
  79 |       diagnostic: `mission=${status.mission} reason=${status.navigation_failure_reason || status.stop_reason}` };
  80 |   }
  81 |   if ((status && FAILED_MISSION.has(status.mission)) || (FAILED_STATE.has(state) && status)) {
  82 |     const diag = body.executor?.diagnostic || body.diagnostic || {};
  83 |     const diagnostic = [
  84 |       `state=${state}`, `mission=${status?.mission}`, `stop_reason=${status?.stop_reason}`,
  85 |       `navigation_failure_reason=${status?.navigation_failure_reason}`,
  86 |       `return=${JSON.stringify(status?.return_result)}`,
  87 |       `landing=${status?.landing_result?.status}@${status?.landing_result?.horizontal_error_m}`,
  88 |       `stage=${diag.failure_stage || ""}`, `first_error=${diag.first_error || body.error || ""}`,
  89 |     ].join(" ");
  90 |     return { kind: "failed", run, status, state, diagnostic };
  91 |   }
  92 |   return null;
  93 | }
  94 | 
```