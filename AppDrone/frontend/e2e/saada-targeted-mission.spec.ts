import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { login, sessionToken } from "./saada-helpers";

// Full targeted mission from the browser: plan one apartment, launch, then a
// terminal verdict from the archived run status (an HTTP 2xx is not proof).
const evidenceDir = "test-results/evidence/audit_20261128";
fs.mkdirSync(evidenceDir, { recursive: true });
const apartment = process.env.TARGET_APARTMENT || "SAADA-PREVIEW-42-B08-E02-A03";
const stopAfterPhoto = process.env.STOP_AFTER_PHOTO === "1";

test(`mission ciblée ${apartment}${stopAfterPhoto ? " avec arrêt" : ""}`, async ({ page }) => {
  test.setTimeout(75 * 60_000);
  await login(page);
  await page.goto("/app/inspections");
  await page.getByRole("radio", { name: /Appartements/ }).click();
  const filters = page.locator(".saada-filters");
  await filters.getByLabel("Rechercher").fill(apartment);
  await page.locator(".saada-apartment-list label", { hasText: apartment }).locator("input").check();
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  const launch = page.getByRole("button", { name: "Lancer l’inspection" });
  await expect(launch).toBeVisible({ timeout: 10 * 60_000 });
  const token = await sessionToken(page);
  const auth = { Authorization: `Bearer ${token}` };
  await launch.click();
  let missionId = "";
  await expect.poll(async () => {
    const list = await (await page.request.get("/api/saada/missions", { headers: auth })).json();
    missionId = list.find((m: any) => ["queued", "running"].includes(m.status))?.mission_id || "";
    return missionId;
  }, { timeout: 60_000 }).not.toBe("");
  console.log("MISSION_ID", missionId);
  const snap = async () => (await page.request.get(`/api/saada/missions/${missionId}`, { headers: auth })).json();
  await page.goto("about:blank");
  if (stopAfterPhoto) {
    await expect.poll(async () => (await snap()).executor?.flight?.captured || 0,
      { timeout: 30 * 60_000, intervals: [15_000] }).toBeGreaterThan(0);
    await page.goto("/app/inspections");
    await page.locator(`[data-mission-id="${missionId}"]`).click().catch(() => undefined);
    await page.waitForTimeout(4_000);
    page.once("dialog", d => void d.accept());
    await page.getByRole("button", { name: "Arrêter et revenir au H" }).click();
    await expect.poll(async () => (await snap()).status, { timeout: 30_000 }).toMatch(/stop_requested|running|failed|finished/);
    await page.goto("about:blank");
  }
  await expect.poll(async () => {
    const s = await snap();
    const st = (s.executor?.runs || []).slice(-1)[0]?.run_status;
    return st && !["queued", "running", "stop_requested"].includes(s.status) ? "terminal" : "pending";
  }, { timeout: 70 * 60_000, intervals: [20_000] }).toBe("terminal");
  const s = await snap();
  const runs = s.executor?.runs || [];
  const st = runs.slice(-1)[0].run_status;
  const record = { mission: missionId, state: s.status, runs: runs.map((r: any) => r.run_id), run_mission: st.mission,
    stop: st.stop_reason, return: st.return_result?.status, landing: st.landing_result?.status,
    error_m: st.landing_result?.horizontal_error_m, disarm: st.disarm_confirmed, export: st.export,
    photos: (st.coverage_keys_photographed || []).length, frames: runs.reduce((n: number, r: any) => n + (r.frames?.length || 0), 0) };
  console.log("RESULT", JSON.stringify(record));
  fs.appendFileSync(path.join(evidenceDir, "vols.jsonl"), JSON.stringify(record) + "\n");
  // Photo visible and openable in AppDrone.
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${missionId}"]`).click().catch(() => undefined);
  const card = page.locator(".saada-photo-card").first();
  await expect(card).toBeVisible({ timeout: 30_000 });
  await card.scrollIntoViewIfNeeded();
  await expect(card.locator("img")).toBeVisible({ timeout: 30_000 });
  await card.click();
  await expect(page.getByRole("dialog", { name: "Détail de la capture" }).locator("img")).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: path.join(evidenceDir, `photo-${stopAfterPhoto ? "arret" : "mission"}-${missionId.slice(0, 8)}.png`) });
  expect(st.landing_result?.status).toBe("landed_on_H");
  expect(st.disarm_confirmed).toBe(true);
  expect(runs.length).toBe(1);   // no further sortie after the result/stop
});
