import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

test("Saada : le plan long répond sans 504 et ne lance pas le simulateur", async ({ page }) => {
  test.setTimeout(20 * 60 * 1000);
  const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_plan_async";
  fs.mkdirSync(evidence, { recursive: true });
  const password = process.env.E2E_ADMIN_PASSWORD;
  expect(password, "E2E_ADMIN_PASSWORD doit être fourni localement").toBeTruthy();
  let starts = 0;
  page.on("request", request => {
    if (request.method() === "POST" && /\/api\/saada\/missions\/[^/]+\/start$/.test(request.url())) starts += 1;
  });

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();
  await page.goto("/app/saada");
  await expect(page.getByText("Disponible", { exact: true })).toBeVisible();
  await page.getByRole("radio", { name: /Appartements/ }).click();
  await page.getByLabel("Bâtiment").selectOption({ label: "SAADA-PREVIEW-42-B01" });
  await page.locator(".saada-filters label").filter({ hasText: "Étage" }).locator("select").selectOption("0");
  const target = page.locator(".saada-apartment-list label").filter({ hasText: "SAADA-PREVIEW-42-B01-E00-A02" });
  await expect(target).toBeVisible();
  const checkbox = target.locator('input[type="checkbox"]');
  if (!(await checkbox.isChecked())) await checkbox.check();

  const submission = page.waitForResponse(response => response.request().method() === "POST" && response.url().endsWith("/api/saada/missions/plan"));
  await page.getByRole("button", { name: "Calculer le plan" }).click();
  const accepted = await (await submission).json();
  expect(accepted.status).toBe("planning");
  await expect(page.locator(".saada-plan-count").filter({ hasText: "points photo" }).locator("strong")).not.toHaveText("0", { timeout: 15 * 60 * 1000 });
  expect(starts, "le calcul du plan ne doit pas démarrer de vol").toBe(0);
  await page.screenshot({ path: path.join(evidence, "plan-saada-calcule-sans-vol.png"), fullPage: true });
});
