import { test, expect } from "@playwright/test";
import path from "node:path";

const evidence = process.env.SAADA_EVIDENCE_DIR || "/tmp/saada-browser-evidence";

test("Saada : résultats importés du vol arrêté et atterrissage affichés sans relancer", async ({ page }) => {
  const missionId = process.env.SAADA_EXISTING_MISSION_ID;
  const adminPassword = process.env.E2E_ADMIN_PASSWORD;
  expect(missionId, "SAADA_EXISTING_MISSION_ID is required; this test never starts a mission").toBeTruthy();
  expect(adminPassword, "E2E_ADMIN_PASSWORD must come from the local test environment").toBeTruthy();
  let startRequests = 0;
  page.on("request", (request) => {
    if (request.method() === "POST" && /\/saada\/missions\/[^/]+\/start$/.test(request.url())) startRequests += 1;
  });

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(adminPassword!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();

  const historyResponsePromise = page.waitForResponse((response) =>
    response.url().endsWith("/api/saada/missions") && response.request().method() === "GET");
  await page.goto("/app/saada");
  const history = await (await historyResponsePromise).json();
  const index = history.findIndex((entry: any) => entry.mission_id === missionId);
  expect(index, `mission ${missionId} must be present in history`).toBeGreaterThanOrEqual(0);

  const missionResponsePromise = page.waitForResponse((response) =>
    response.url().endsWith(`/api/saada/missions/${missionId}`) && response.request().method() === "GET");
  await page.locator(".saada-history-row").nth(index).click();
  const mission = await (await missionResponsePromise).json();
  const run = mission.executor?.runs?.[0];
  expect(mission.status).toBe("finished");
  expect(mission.executor?.runs).toHaveLength(1);
  expect(run?.run_id).toBe("full_inspection_20261113_125557_7813");
  expect(run?.run_status?.export).toBe("succeeded");
  expect(run?.mission_summary?.stop_reason).toBe("operator_requested_return_to_H");
  expect(run?.mission_summary?.inspection_completed).toBe(false);
  expect(run?.mission_summary?.frames_captured).toBe(1);
  expect(run?.mission_summary?.landing_result?.status).toBe("landed_on_H");
  expect(run?.mission_summary?.landing_result?.horizontal_error_m).toBeLessThan(0.5);
  expect(run?.frames).toHaveLength(1);

  await expect(page.getByText("Inspection interrompue", { exact: true })).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText("Atterrissage de repli au H confirmé", { exact: true })).toBeVisible();
  await expect(page.getByText(/Repli au H · 0\.01 m du centre/)).toBeVisible();
  await expect(page.locator(".saada-photo-card")).toHaveCount(1);
  await page.locator(".saada-photo-card").first().click();
  await expect(page.getByRole("dialog", { name: "Détail de la capture" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Préparer le rapport", exact: true })).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "08-vol-arret-resultat.png"), fullPage: true });
  expect(startRequests).toBe(0);
});
