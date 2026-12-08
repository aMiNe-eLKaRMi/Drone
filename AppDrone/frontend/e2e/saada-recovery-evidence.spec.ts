import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/b13_after_homepad_fix";
fs.mkdirSync(evidence, { recursive: true });

test("Saada : recovery_required sans preuve terminale reste verrouillé", async ({ page }) => {
  test.setTimeout(90_000);
  const password = process.env.E2E_ADMIN_PASSWORD;
  expect(password, "E2E_ADMIN_PASSWORD doit venir de l’environnement local").toBeTruthy();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });

  await page.goto("/app/inspections");
  await expect(page.locator(".saada-status-pill")).toHaveText("Vérification nécessaire", { timeout: 30_000 });
  await expect(page.getByText("Aucune preuve d’atterrissage final n’est disponible.", { exact: false })).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "09-b13-recovery-sans-atterrissage.png"), fullPage: true });

  page.once("dialog", dialog => dialog.accept());
  const responsePromise = page.waitForResponse(response =>
    response.request().method() === "POST" && /\/api\/saada\/missions\/[^/]+\/acknowledge-recovery$/.test(response.url()));
  await page.getByRole("button", { name: "Vérifier l’arrêt et libérer le simulateur" }).click();
  const response = await responsePromise;
  expect(response.status()).toBe(409);
  await expect(page.getByRole("alert").filter({ hasText: "vehicle_not_confirmed_disarmed" }).first()).toBeVisible();
  await expect(page.locator(".saada-status-pill")).toHaveText("Vérification nécessaire");
  await page.screenshot({ path: path.join(evidence, "10-b13-recovery-verrou-conserve.png"), fullPage: true });
  console.log(`RECOVERY_LOCK_HTTP=${response.status()}`);
});
