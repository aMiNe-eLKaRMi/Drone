import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { login, sessionToken } from "./saada-helpers";

// Post-flight check of an existing mission (no launch): terminal state, H
// landing, imported photos and their unit attribution as shown to the user.
const missionId = process.env.VERIFY_MISSION_ID || "";
const evidenceDir = process.env.VERIFY_EVIDENCE_DIR || "test-results/evidence/appartement_cible_20261129";

test(`vérification post-vol ${missionId.slice(0, 8)}`, async ({ page }) => {
  test.skip(!missionId, "VERIFY_MISSION_ID requis");
  test.setTimeout(10 * 60_000);
  await login(page);
  const auth = { Authorization: `Bearer ${await sessionToken(page)}` };
  const snap = await (await page.request.get(`/api/saada/missions/${missionId}`, { headers: auth })).json();
  const runs = snap.executor?.runs || [];
  const st = runs.slice(-1)[0]?.run_status || {};
  const imports = snap.executor?.imports || [];
  const record = { mission: missionId, state: snap.status, runs: runs.map((r: any) => r.run_id), stop: st.stop_reason,
    landing: st.landing_result?.status, error_m: st.landing_result?.horizontal_error_m, disarm: st.disarm_confirmed,
    photos: (st.coverage_keys_photographed || []).length, inspections: imports.map((i: any) => i.inspection_id) };
  console.log("RESULT", JSON.stringify(record));
  fs.mkdirSync(evidenceDir, { recursive: true });
  fs.appendFileSync(path.join(evidenceDir, "vols.jsonl"), JSON.stringify(record) + "\n");
  expect(st.landing_result?.status).toBe("landed_on_H");
  expect(st.disarm_confirmed).toBe(true);
  expect(runs.length).toBe(1);

  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${missionId}"]`).click().catch(() => undefined);
  const card = page.locator(".saada-photo-card").first();
  await expect(card).toBeVisible({ timeout: 60_000 });
  await card.click();
  await expect(page.getByRole("dialog", { name: "Détail de la capture" }).locator("img")).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: path.join(evidenceDir, `photo-${missionId.slice(0, 8)}.png`) });
  await page.keyboard.press("Escape");

  const inspectionId = imports[0]?.inspection_id;
  expect(inspectionId).toBeTruthy();
  await page.goto(`/app/inspections/${inspectionId}`);
  const labels = page.getByTestId("photo-apartment");
  await expect(labels.first()).toBeVisible({ timeout: 30_000 });
  await labels.first().scrollIntoViewIfNeeded();
  await page.screenshot({ path: path.join(evidenceDir, `inspection-${inspectionId}-photos.png`), fullPage: true });
  console.log("PHOTO_LABELS", JSON.stringify(await labels.allInnerTexts()));
});
