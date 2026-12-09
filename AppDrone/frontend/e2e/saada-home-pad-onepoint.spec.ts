import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/flight_gates_fix_20261117";
const building = "SAADA-PREVIEW-42-B13";
fs.mkdirSync(evidence, { recursive: true });

async function snapshot(page: import("@playwright/test").Page, missionId: string) {
  return page.evaluate(async (id) => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, body: await response.json() };
  }, missionId);
}

test("Saada : un point depuis AppDrone, photo valide et retour au H", async ({ page }) => {
  test.setTimeout(30 * 60 * 1000);
  const password = process.env.E2E_ADMIN_PASSWORD;
  expect(password, "E2E_ADMIN_PASSWORD doit être fourni depuis l’environnement local").toBeTruthy();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });

  await page.goto("/app/saada");
  await expect(page.getByRole("heading", { name: /Résidence Saada/i })).toBeVisible({ timeout: 60_000 });
  await page.screenshot({ path: path.join(evidence, "01-residence.png"), fullPage: true });

  await page.goto("/app/inspections");
  await expect(page.getByText("Disponible", { exact: true })).toBeVisible({ timeout: 60_000 });
  await page.getByRole("radio", { name: /Bâtiments/ }).click();
  await page.locator(".saada-target").filter({ hasText: building }).locator("input").check();
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  await expect(page.locator(".saada-plan-summary")).toBeVisible({ timeout: 15 * 60_000 });
  await expect(page.locator(".saada-plan-count").first().locator("strong")).toHaveText("1");
  await expect(page.locator(".saada-plan-summary")).toContainText("Essai court");
  const launch = page.getByRole("button", { name: "Lancer l’inspection", exact: true });
  await expect(launch).toBeEnabled({ timeout: 30_000 });
  await page.screenshot({ path: path.join(evidence, "02-plan-un-point.png"), fullPage: true });

  const startResponse = page.waitForResponse((r) => r.request().method() === "POST" && /\/api\/saada\/missions\/[^/]+\/start$/.test(r.url()));
  await launch.click();
  const startedResponse = await startResponse;
  expect([200, 202]).toContain(startedResponse.status());
  const missionId = (await startedResponse.json()).mission_id as string;
  console.log(`HOME_PAD_MISSION_ID=${missionId}`);

  let terminal: any = null;
  let flightScreenshot = false;
  const deadline = Date.now() + 25 * 60_000;
  while (Date.now() < deadline) {
    const current = await snapshot(page, missionId);
    expect(current.status).toBe(200);
    const body = current.body;
    const flight = body.executor?.flight || body.executor?.runs?.at(-1)?.flight;
    if (!flightScreenshot && flight?.armed === true && flight?.phase) {
      await page.screenshot({ path: path.join(evidence, "03-vol-actif.png"), fullPage: true });
      flightScreenshot = true;
    }
    if (["finished", "failed", "recovery_required"].includes(body.status)) { terminal = body; break; }
    await page.waitForTimeout(2000);
  }
  expect(terminal, "La mission courte doit parvenir à un état terminal").toBeTruthy();
  expect(flightScreenshot, "Le suivi doit montrer le drone réellement armé").toBeTruthy();
  expect(terminal.status, JSON.stringify(terminal.error || terminal.executor)).toBe("finished");
  await page.goto("/app/inspections");
  const photo = page.locator(".saada-photo-card").first();
  await expect(photo).toBeVisible({ timeout: 5 * 60_000 });
  await photo.click();
  await expect(page.getByRole("dialog", { name: "Détail de la capture" })).toBeVisible();
  await expect(page.getByRole("dialog").locator("img")).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "04-photo-importee.png"), fullPage: true });
  await page.goto("/app/anomalies");
  await expect(page.getByRole("main").last()).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "05-anomalies.png"), fullPage: true });
});
