import { test } from "@playwright/test";
import { credential } from "./saada-helpers";
test("titres des pages admin", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message.slice(0, 160)));
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await page.getByRole("heading", { name: /Bonjour,/ }).waitFor();
  for (const p of ["clients","technicians","residences","buildings","zones","reopens","email-deliveries","apartments","purchases","inspections","anomalies","tickets","interventions","reports","notifications","audit","profil","saada"]) {
    await page.goto(`/app/${p}`); await page.waitForTimeout(1500);
    const h1 = await page.locator("h1").allInnerTexts();
    const err = await page.locator(".error-state").count();
    console.log("PAGE", p, JSON.stringify(h1), "error_state=" + err, "pageerrors=" + errors.length);
  }
});
