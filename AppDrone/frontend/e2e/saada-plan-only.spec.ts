import { test, expect } from "@playwright/test";
import path from "node:path";

const evidence = process.env.SAADA_EVIDENCE_DIR || "/tmp/saada-browser-evidence";

test("Saada : galerie archivée et calcul du plan ciblé sans lancement", async ({ page }) => {
  test.setTimeout(240_000);
  let startRequests = 0;
  page.on("request", (request) => {
    if (request.method() === "POST" && /\/saada\/missions\/[^/]+\/start$/.test(request.url())) {
      startRequests += 1;
    }
  });

  await page.goto("/connexion");
  const adminPassword = process.env.E2E_ADMIN_PASSWORD;
  expect(adminPassword, "E2E_ADMIN_PASSWORD must come from the local test environment").toBeTruthy();
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(adminPassword!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();

  await page.goto("/app/saada");
  await expect(page.getByText("Disponible", { exact: true })).toBeVisible();
  const history = page.locator(".saada-history-row");
  await expect(history.first()).toBeVisible();
  let galleryOpened = false;
  for (let i = 0; i < await history.count(); i += 1) {
    await history.nth(i).click();
    if (await page.locator(".saada-photo-card").count()) {
      galleryOpened = true;
      break;
    }
  }
  expect(galleryOpened).toBeTruthy();
  await page.locator(".saada-photo-card").first().click();
  await expect(page.getByRole("dialog", { name: "Détail de la capture" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Préparer le rapport", exact: true })).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "06-galerie-plan-sans-lancement.png"), fullPage: true });

  await page.goto("/app/saada");
  await page.getByRole("radio", { name: /Appartements/ }).click();
  await page.getByLabel("Bâtiment").selectOption({ label: "SAADA-PREVIEW-42-B01" });
  await page.locator(".saada-filters label").filter({ hasText: "Étage" }).locator("select").selectOption("0");
  const target = page.locator(".saada-apartment-list label").filter({ hasText: "SAADA-PREVIEW-42-B01-E00-A02" });
  await expect(target).toBeVisible();
  const checkbox = target.locator("input[type=checkbox]");
  if (!(await checkbox.isChecked())) await checkbox.check();
  const planResponsePromise = page.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/api/saada/missions/plan"));
  await page.getByRole("button", { name: "Calculer le plan" }).click();
  const planResponse = await planResponsePromise;
  const planBody = await planResponse.json();
  console.log(`PLAN_DIAGNOSTIC status=${planResponse.status()} body=${JSON.stringify(planBody)}`);
  expect(startRequests, "plan preview must never launch a mission").toBe(0);
  expect(planResponse.status(), JSON.stringify(planBody)).toBe(200);
  await expect(page.getByText(/Essai court : 2 point/)).toBeVisible({ timeout: 180_000 });
  await expect(page.locator(".saada-plan-count").filter({ hasText: "points photo" }).locator("strong")).toHaveText("2");
  await expect(page.locator(".saada-plan-count").filter({ hasText: "segments de transit" }).locator("strong")).toHaveText("2");
  await expect(page.getByText("SAADA-PREVIEW-42-B01-E00-A02 · aucun point d’inspection sûr ne correspond aux métadonnées de cet appartement")).toHaveCount(0);
  await page.screenshot({ path: path.join(evidence, "07-plan-appartement-sans-lancement.png"), fullPage: true });
  expect(startRequests).toBe(0);
});
