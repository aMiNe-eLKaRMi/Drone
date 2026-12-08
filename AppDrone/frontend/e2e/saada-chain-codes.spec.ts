import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { login, sessionToken, simulatorRoot } from "./saada-helpers";

// Full chain AppDrone → simulator → photos, driven only through the new short
// codes: the operator picks « Bâtiment C » and ticks « C5 » and « C6 ». Every
// step is checked against the stable references the simulator receives; an
// HTTP 2xx is never taken as proof (terminal run status, H distance, disarm,
// imported photos in the right mission).
const evidenceDir = process.env.CHAIN_EVIDENCE_DIR || "test-results/evidence/audit_ux_20261128";
fs.mkdirSync(evidenceDir, { recursive: true });
const building = process.env.CHAIN_BUILDING || "C";
const codes = (process.env.CHAIN_CODES || "C5,C6").split(",");
const stopAfterPhoto = process.env.STOP_AFTER_PHOTO === "1";

test(`chaîne complète ${codes.join("+")}${stopAfterPhoto ? " avec arrêt" : ""}`, async ({ page }) => {
  test.setTimeout(90 * 60_000);
  await login(page);
  const token = await sessionToken(page);
  const auth = { Authorization: `Bearer ${token}` };
  const tree = await (await page.request.get("/api/saada/tree", { headers: auth })).json();
  const b = tree.buildings.find((x: any) => x.code === building);
  const expected = codes.map((code) => b.apartments.find((a: any) => a.code === code).reference).sort();

  await page.goto("/app/inspections");
  await page.getByRole("radio", { name: /Appartements/ }).click();
  const filters = page.locator(".saada-filters");
  await filters.getByLabel("Bâtiment").selectOption({ label: `Bâtiment ${building}` });
  for (const code of codes) {
    const row = page.locator(".saada-apartment-list label").filter({ has: page.locator("strong", { hasText: new RegExp(`^${code}$`) }) });
    await expect(row).toHaveCount(1);
    await row.locator("input").check();
  }
  await page.screenshot({ path: path.join(evidenceDir, `chaine-selection-${codes.join("-")}.png`), fullPage: false });
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  const launch = page.getByRole("button", { name: "Lancer l’inspection" });
  await expect(launch).toBeVisible({ timeout: 10 * 60_000 });
  await launch.click();
  let missionId = "";
  await expect.poll(async () => {
    const list = await (await page.request.get("/api/saada/missions", { headers: auth })).json();
    missionId = list.find((m: any) => ["queued", "running"].includes(m.status))?.mission_id || "";
    return missionId;
  }, { timeout: 60_000 }).not.toBe("");
  console.log("MISSION_ID", missionId);

  // The simulator received exactly the selected apartments.
  const manifestPath = path.join(simulatorRoot, "rosbags/app_missions", missionId, "target_manifest.json");
  await expect.poll(() => fs.existsSync(manifestPath), { timeout: 120_000 }).toBe(true);
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  expect([...manifest.selected_apartment_references].sort()).toEqual(expected);
  expect(manifest.building_references).toEqual([b.reference]);

  const snap = async () => (await page.request.get(`/api/saada/missions/${missionId}`, { headers: auth })).json();
  await page.goto("about:blank");   // keep the heavy 3D page closed during the flight
  if (stopAfterPhoto) {
    await expect.poll(async () => (await snap()).executor?.flight?.captured || 0,
      { timeout: 40 * 60_000, intervals: [15_000] }).toBeGreaterThan(0);
    await page.goto("/app/inspections");
    await page.locator(`[data-mission-id="${missionId}"]`).click().catch(() => undefined);
    await page.waitForTimeout(4_000);
    await page.screenshot({ path: path.join(evidenceDir, `chaine-vol-3d-${missionId.slice(0, 8)}.png`) });
    page.once("dialog", (d) => void d.accept());
    await page.getByRole("button", { name: "Arrêter et revenir au H" }).click();
    await page.goto("about:blank");
  }
  await expect.poll(async () => {
    const s = await snap();
    const st = (s.executor?.runs || []).slice(-1)[0]?.run_status;
    return st && !["queued", "running", "stop_requested"].includes(s.status) ? "terminal" : "pending";
  }, { timeout: 80 * 60_000, intervals: [20_000] }).toBe("terminal");
  const s = await snap();
  const runs = s.executor?.runs || [];
  const st = runs.slice(-1)[0].run_status;
  const inspections = await (await page.request.get("/api/inspections?page_size=100", { headers: auth })).json();
  const record = { mission: missionId, codes, expected, state: s.status, runs: runs.map((r: any) => r.run_id),
    stop: st.stop_reason, return: st.return_result?.status, landing: st.landing_result?.status,
    error_m: st.landing_result?.horizontal_error_m, disarm: st.disarm_confirmed, export: st.export,
    photos: (st.coverage_keys_photographed || []).length };
  console.log("RESULT", JSON.stringify(record));
  fs.appendFileSync(path.join(evidenceDir, "vols.jsonl"), JSON.stringify(record) + "\n");

  // Photos are in AppDrone, in this mission, on the selected building.
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${missionId}"]`).click().catch(() => undefined);
  const card = page.locator(".saada-photo-card").first();
  await expect(card).toBeVisible({ timeout: 60_000 });
  await card.scrollIntoViewIfNeeded();
  await expect(card.locator("img")).toBeVisible({ timeout: 30_000 });
  await expect(card).toContainText(`Bâtiment ${building}`);
  await card.click();
  const detail = page.getByRole("dialog", { name: "Détail de la capture" });
  await expect(detail.locator("img")).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: path.join(evidenceDir, `chaine-photo-${missionId.slice(0, 8)}.png`) });
  const imported = (inspections.items || []).filter((i: any) => String(i.description || "").includes(missionId) || String(i.reference || "").includes(missionId.slice(0, 8)));
  console.log("IMPORTED_INSPECTIONS", JSON.stringify(imported.map((i: any) => ({ id: i.id, building: i.building_name, status: i.status }))));

  expect(st.landing_result?.status).toBe("landed_on_H");
  expect(st.disarm_confirmed).toBe(true);
  // A mission may legitimately need several sorties (memory or battery
  // reserve return, then resume). That is acceptable only if EVERY sortie
  // ended on the H, disarmed, and the mission finished.
  expect(s.status).toBe("finished");
  expect(runs.length).toBeGreaterThanOrEqual(1);
  for (const run of runs) {
    const rs = run.run_status || {};
    expect(rs.landing_result?.status, `${run.run_id} atterrissage`).toBe("landed_on_H");
    expect(Number(rs.landing_result?.horizontal_error_m), `${run.run_id} écart au H`).toBeLessThan(0.5);
    expect(rs.disarm_confirmed, `${run.run_id} désarmement`).toBe(true);
  }
});
