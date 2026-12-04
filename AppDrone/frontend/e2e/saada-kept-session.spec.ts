// ISS-48: stop a simulation session kept after an unconfirmed landing, through
// the interface. Run on the isolated stack with KEPT_MISSION_ID set to a
// mission in recovery whose PX4 session is still running.
import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { login } from "./saada-helpers";

const missionId = process.env.KEPT_MISSION_ID || "";
const dir = process.env.KEPT_EVIDENCE_DIR || "test-results/kept-session";

test("session conservée : état réel, arrêt contrôlé, atterrissage jamais confirmé", async ({ page }) => {
  test.skip(!missionId, "KEPT_MISSION_ID absent");
  test.setTimeout(6 * 60_000);
  fs.mkdirSync(dir, { recursive: true });
  await login(page);
  await page.goto("/app/inspections");
  await page.locator(`.saada-history-row[data-mission-id="${missionId}"]`).click();
  const panel = page.getByTestId("kept-session-panel");
  await expect(panel).toBeVisible({ timeout: 60_000 });
  await panel.getByTestId("kept-session-check").click();
  const state = panel.getByTestId("kept-session-state");
  await expect(state).toBeVisible({ timeout: 90_000 });
  await expect(state).toContainText("désarmé");
  await expect(state).toContainText("ON_GROUND");
  await expect(panel).toContainText("Atterrissage enregistré");
  await panel.screenshot({ path: path.join(dir, "01-etat-lu.png") });
  const stop = panel.getByTestId("kept-session-stop");
  await expect(stop).toBeEnabled();
  page.once("dialog", dialog => dialog.accept());
  await stop.click();
  await expect(panel).toContainText("Session arrêtée", { timeout: 200_000 });
  await expect(panel).toContainText("non confirmé");
  // The mission stays in recovery; the SITL-loss procedure is now checkable.
  await expect(page.locator(".saada-status-pill")).not.toHaveText(/Mission terminée/);
  await expect(page.locator("#sitl-loss-title")).toBeVisible();
  await page.screenshot({ path: path.join(dir, "02-apres-arret.png"), fullPage: true });
});
