// Lost PX4/Gazebo session (doc 15): confirm the SITL loss, then close the
// mission WITHOUT a new flight, through the UI. SITL_MISSION_ID is required.
// Landing must stay unconfirmed at every step; the executor must be released.
import { test, expect } from "@playwright/test";
import fs from "node:fs";
import { login } from "./saada-helpers";

const id = process.env.SITL_MISSION_ID || "";
const dir = process.env.SITL_EVIDENCE_DIR || "test-results/sitl-loss-close";

test("perte de session SITL : confirmation, clôture sans nouveau vol, atterrissage jamais revendiqué", async ({ page }) => {
  test.skip(!id, "SITL_MISSION_ID non fourni");
  test.setTimeout(180_000);
  fs.mkdirSync(dir, { recursive: true });
  await login(page);
  await page.goto("/app/inspections");
  await page.locator(`.saada-history-row[data-mission-id="${id}"]`).click();
  const confirm = page.getByTestId("confirm-sitl-loss");
  await expect(confirm).toBeEnabled({ timeout: 60_000 });
  await page.screenshot({ path: `${dir}/01-controles-sitl.png`, fullPage: true });
  page.once("dialog", (d) => d.accept());
  await confirm.click();
  await expect(page.getByText("Interrompu — session de simulation perdue")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/Atterrissage : non confirmé/)).toBeVisible();
  await page.screenshot({ path: `${dir}/02-interrompu.png`, fullPage: true });
  page.once("dialog", (d) => d.accept());
  await page.getByTestId("close-sitl-mission").click();
  await expect(page.getByText("Mission clôturée sans nouveau vol. Atterrissage non confirmé.")).toBeVisible({ timeout: 30_000 });
  const token = await page.evaluate(() => sessionStorage.getItem("residia.session") || "");
  const auth = { Authorization: `Bearer ${token}` };
  const mission = await (await page.request.get(`/api/saada/missions/${id}`, { headers: auth })).json();
  expect(mission.status).toBe("failed");
  for (const run of mission.executor?.runs || [])
    expect(run.run_status?.landing_result?.status).not.toBe("landed_on_H");
  const executor = await (await page.request.get("/api/saada/executor", { headers: auth })).json();
  expect(executor.active, "exécuteur libéré").toBeFalsy();
  await page.reload();
  await page.locator(`.saada-history-row[data-mission-id="${id}"]`).click();
  await expect(page.locator(".saada-status-pill")).not.toHaveText(/Mission terminée/);
  await page.screenshot({ path: `${dir}/03-cloturee.png`, fullPage: true });
});
