import { test, expect } from "@playwright/test";
import path from "node:path";
import { login, sessionToken } from "./saada-helpers";
const evidenceDir = "test-results/evidence/saada_app_audit_20261128";
const missionId = process.env.STOP_MISSION_ID!;
test("vol actif : première photo, suivi 3D, arrêt visible et retour au H", async ({ page }) => {
  test.setTimeout(60 * 60_000);
  await login(page);
  const token = await sessionToken(page);
  const auth = { Authorization: `Bearer ${token}` };
  const snap = async () => (await page.request.get(`/api/saada/missions/${missionId}`, { headers: auth })).json();
  await page.goto("about:blank");
  await expect.poll(async () => { const s = await snap(); return (s.executor?.flight?.captured || 0) + (s.executor?.runs || []).reduce((n: number, r: any) => n + (r.frames?.length || 0), 0); },
    { timeout: 30 * 60_000, intervals: [15_000] }).toBeGreaterThan(0);
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${missionId}"]`).click().catch(() => undefined);
  await page.waitForTimeout(6_000);
  await page.screenshot({ path: path.join(evidenceDir, "02-vol-suivi-3d.png") });
  console.log("TELEMETRY", (await page.locator(".saada-viewer-status, [role=status]").allInnerTexts()).join(" | ").replace(/\s+/g, " ").slice(0, 400));
  page.once("dialog", dialog => { console.log("CONFIRM", dialog.message().slice(0, 120)); void dialog.accept(); });
  await page.getByRole("button", { name: "Arrêter et revenir au H" }).click();
  await expect(page.getByRole("button", { name: /Envoi de la demande|Arrêter et revenir au H/ })).toBeDisabled({ timeout: 15_000 });
  await page.goto("about:blank");
  await expect.poll(async () => { const s = await snap(); const st = (s.executor?.runs || []).slice(-1)[0]?.run_status; return st ? `${st.landing_result?.status}` : "pending"; },
    { timeout: 25 * 60_000, intervals: [15_000] }).toMatch(/landed_on_H|outside_H/);
  const s = await snap(); const st = (s.executor?.runs || []).slice(-1)[0].run_status;
  console.log("STOP_RESULT", JSON.stringify({ mission: s.status, run: st.mission, stop: st.stop_reason, landing: st.landing_result?.status, error_m: st.landing_result?.horizontal_error_m, disarm: st.disarm_confirmed, photos: (st.coverage_keys_photographed || []).length }));
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${missionId}"]`).click().catch(() => undefined);
  await page.waitForTimeout(4_000);
  await page.screenshot({ path: path.join(evidenceDir, "03-apres-arret.png") });
  expect(st.landing_result?.status).toBe("landed_on_H");
  expect(st.disarm_confirmed).toBe(true);
});
