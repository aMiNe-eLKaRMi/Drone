// ISS-38: close a locked mission WITHOUT any new flight, through the UI.
// CLOSE_MISSION_ID is required. The test checks that the mission ends in
// failure (never « terminée »), that the landing on H is not claimed and that
// the executor is released. Screenshots before/after are kept as evidence.
import { test, expect } from "@playwright/test";
import fs from "node:fs";
import { login } from "./saada-helpers";

const id = process.env.CLOSE_MISSION_ID || "";
const dir = process.env.CLOSE_EVIDENCE_DIR || "test-results/close-without-flight";

test("mission verrouillée : clôture sans nouveau vol, échec conservé, exécuteur libéré", async ({ page }) => {
  test.skip(!id, "CLOSE_MISSION_ID non fourni");
  test.setTimeout(180_000);
  fs.mkdirSync(dir, { recursive: true });
  await login(page);
  await page.goto("/app/inspections");
  await page.locator(`.saada-history-row[data-mission-id="${id}"]`).click();
  await expect(page.locator(".saada-status-pill")).toHaveText(/Vérification nécessaire/, { timeout: 30_000 });
  await expect(page.getByTestId("close-sitl-mission")).toBeVisible();
  await page.screenshot({ path: `${dir}/01-verrouillee.png`, fullPage: true });
  page.once("dialog", (d) => d.accept());
  await page.getByTestId("close-sitl-mission").click();
  await expect(page.getByText("Mission clôturée sans nouveau vol. Atterrissage non confirmé.")).toBeVisible({ timeout: 30_000 });
  const token = await page.evaluate(() => sessionStorage.getItem("residia.session") || "");
  const auth = { Authorization: `Bearer ${token}` };
  const mission = await (await page.request.get(`/api/saada/missions/${id}`, { headers: auth })).json();
  expect(mission.status).toBe("failed");
  expect(mission.executor?.state).toBe("failed");
  for (const run of mission.executor?.runs || [])
    expect(run.run_status?.landing_result?.status, `${run.run_id} : aucun atterrissage au H revendiqué`).not.toBe("landed_on_H");
  const executor = await (await page.request.get("/api/saada/executor", { headers: auth })).json();
  expect(executor.online).toBe(true);
  expect(executor.active, "exécuteur libéré").toBeFalsy();
  await page.reload();
  await page.locator(`.saada-history-row[data-mission-id="${id}"]`).click();
  await expect(page.locator(".saada-status-pill")).not.toHaveText(/Mission terminée/);
  await page.screenshot({ path: `${dir}/02-cloturee.png`, fullPage: true });
});
