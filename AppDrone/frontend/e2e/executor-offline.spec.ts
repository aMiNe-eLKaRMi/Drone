import { test, expect } from "@playwright/test";
import fs from "node:fs";
import { login } from "./saada-helpers";
test("exécuteur indisponible : état affiché et actions désactivées", async ({ page }) => {
  await login(page);
  await page.goto("/app/inspections");
  await expect(page.getByText("L’exécuteur WSL est hors ligne. L’inspection ne peut pas être lancée.")).toBeVisible({ timeout: 20_000 });
  await page.getByRole("radio", { name: /Bâtiments/ }).click();
  await page.locator(".saada-target-list label").filter({ has: page.locator("strong", { hasText: /^Bâtiment A$/ }) }).locator("input").check();
  await expect(page.getByRole("button", { name: "Calculer le plan", exact: true })).toBeDisabled();
  fs.mkdirSync("test-results/evidence/saada_app_audit_20261128", { recursive: true });
  await page.screenshot({ path: "test-results/evidence/dernieres_simulations_20261129/executeur-hors-ligne.png" });
});
