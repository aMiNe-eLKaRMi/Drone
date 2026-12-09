import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/gps_chain_20261117";
const apartment = "SAADA-PREVIEW-42-B13-E00-A01";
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

test("Saada GPS chain: une capture depuis l’interface et retour au H", async ({ page }) => {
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
  const recoveryButton = page.getByRole("button", { name: "Vérifier l’arrêt et libérer le simulateur" });
  await expect(page.getByRole("heading", { name: "Mission en cours" })).toBeVisible();
  await page.waitForFunction(() => Boolean(document.querySelector(".saada-mission-overview, .saada-recovery-review, .saada-empty strong")));
  if (await recoveryButton.isVisible().catch(() => false)) {
    page.once("dialog", (dialog) => dialog.accept());
    await recoveryButton.click();
    await expect(recoveryButton).toBeHidden({ timeout: 30_000 });
  }

  await page.getByRole("radio", { name: "Appartements" }).click();
  await page.getByRole("textbox", { name: "Rechercher", exact: true }).fill(apartment);
  await page.getByRole("checkbox", { name: new RegExp(apartment) }).check();
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  await expect(page.locator(".saada-plan-summary")).toBeVisible({ timeout: 15 * 60_000 });
  await expect(page.locator(".saada-plan-count").first().locator("strong")).toHaveText("1");
  await expect(page.getByText(apartment, { exact: true })).toBeVisible();
  const launch = page.getByRole("button", { name: "Lancer l’inspection", exact: true });
  await expect(launch).toBeEnabled({ timeout: 30_000 });
  await page.screenshot({ path: path.join(evidence, "02-plan-un-point.png"), fullPage: true });

  const startResponse = page.waitForResponse((r) => r.request().method() === "POST" && /\/api\/saada\/missions\/[^/]+\/start$/.test(r.url()));
  await launch.click();
  const startedResponse = await startResponse;
  expect([200, 202]).toContain(startedResponse.status());
  const started = await startedResponse.json();
  const missionId = started.mission_id as string;
  console.log(`GPS_CHAIN_MISSION_ID=${missionId}`);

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
    if (["finished", "failed", "recovery_required"].includes(body.status)) {
      terminal = body;
      break;
    }
    await page.waitForTimeout(2000);
  }
  expect(terminal, "La mission doit parvenir à un état terminal").toBeTruthy();
  console.log(`GPS_CHAIN_FINAL=${JSON.stringify({ mission_id: missionId, status: terminal.status,
    executor: terminal.executor, error: terminal.error })}`);
  expect(flightScreenshot, "Le suivi doit montrer une phase réellement armée").toBeTruthy();

  await page.goto("/app/inspections");
  await expect(page.getByText(/Captures et détections/)).toBeVisible();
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
