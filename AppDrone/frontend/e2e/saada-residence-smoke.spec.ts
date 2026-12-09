import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidence = process.env.SAADA_EVIDENCE_DIR || "/tmp/saada-residence-smoke";
fs.mkdirSync(evidence, { recursive: true });

async function missionSnapshot(page: import("@playwright/test").Page, missionId: string) {
  return page.evaluate(async (id) => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { httpStatus: response.status, body: await response.json() };
  }, missionId);
}

test("Saada : lancement navigateur sur toute la résidence en mode test explicite", async ({ page }) => {
  test.setTimeout(45 * 60 * 1000);
  const password = process.env.E2E_ADMIN_PASSWORD;
  expect(password, "E2E_ADMIN_PASSWORD must be supplied from the local .env").toBeTruthy();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });

  await page.goto("/app/inspections");
  const recoveryButton = page.getByRole("button", { name: "Vérifier l’arrêt et libérer le simulateur" });
  if (await recoveryButton.isVisible().catch(() => false)) {
    page.once("dialog", (dialog) => dialog.accept());
    await recoveryButton.click();
    await expect(recoveryButton).toBeHidden({ timeout: 30_000 });
  }

  await page.getByRole("radio", { name: /Toute la résidence/ }).click();
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  const launch = page.getByRole("button", { name: "Lancer l’inspection", exact: true });
  await expect(launch).toBeVisible({ timeout: 15 * 60_000 });
  await expect(page.locator(".saada-launchbar")).toContainText("Résidence entière");
  await expect(page.locator(".saada-plan-summary")).toContainText("Essai court : 1 point(s)");
  if (await launch.isDisabled()) {
    const openActiveMission = page.getByRole("button", { name: "Ouvrir la mission active" });
    if (await openActiveMission.isVisible().catch(() => false)) {
      await openActiveMission.click();
      const recovery = page.getByRole("button", { name: "Vérifier l’arrêt et libérer le simulateur" });
      await expect(recovery).toBeVisible({ timeout: 15_000 });
      page.once("dialog", (dialog) => dialog.accept());
      await recovery.click();
      await expect(recovery).toBeHidden({ timeout: 30_000 });
      await expect(launch).toBeEnabled({ timeout: 30_000 });
    }
  }
  await expect(launch).toBeEnabled();
  await page.screenshot({ path: path.join(evidence, "01-residence-plan.png"), fullPage: true });

  const startResponse = page.waitForResponse((r) => r.request().method() === "POST" && /\/api\/saada\/missions\/[^/]+\/start$/.test(r.url()));
  await launch.click();
  const startedResponse = await startResponse;
  expect([200, 202]).toContain(startedResponse.status());
  const started = await startedResponse.json();
  const missionId = started.mission_id as string;
  console.log(`RESIDENCE_SMOKE_MISSION_ID=${missionId}`);
  await page.screenshot({ path: path.join(evidence, "02-residence-flight.png"), fullPage: true });

  await expect.poll(async () => {
    try {
      const { httpStatus, body } = await missionSnapshot(page, missionId);
      if (httpStatus !== 200) return `http:${httpStatus}`;
      if (["finished", "failed", "recovery_required"].includes(body.status)) return body.status;
      const flight = body.executor?.flight;
      return flight?.phase ? `active:${flight.phase}` : body.status || "waiting";
    } catch { return "waiting"; }
  }, { timeout: 40 * 60_000, intervals: [3000, 5000, 10000] }).toMatch(/finished|failed|recovery_required/);

  const { httpStatus, body: final } = await missionSnapshot(page, missionId);
  expect(httpStatus).toBe(200);
  console.log(`RESIDENCE_SMOKE_FINAL=${JSON.stringify({ mission_id: missionId, scope: final.scope, status: final.status, executor: final.executor })}`);
  expect(final.scope).toBe("residence");
  const runs = final.executor?.runs || [];
  const photos = runs.reduce((n: number, run: any) => n + (run.frames?.length || 0), 0);
  const landing = runs.at(-1)?.run_status?.landing_result || runs.at(-1)?.mission_summary?.landing_result;
  expect(photos).toBeGreaterThanOrEqual(1);
  expect(landing?.status).toBe("landed_on_H");
  expect(landing?.horizontal_error_m).toBeLessThan(0.5);

  await page.goto("/app/inspections");
  await page.screenshot({ path: path.join(evidence, "03-residence-results.png"), fullPage: true });
});
