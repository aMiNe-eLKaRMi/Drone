import { test } from "@playwright/test";
import { credential } from "./saada-helpers";
for (const email of ["yasmine@residia.demo", "amine@residia.demo"]) {
  test(`inspections page as ${email}`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", e => errors.push(e.message.slice(0, 120)));
    page.on("response", r => { if (r.status() >= 400 && r.url().includes("/api/")) errors.push(`${r.status()} ${r.url().split("/api")[1]}`); });
    await page.goto("/connexion");
    await page.getByLabel("Adresse email").fill(email);
    await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
    await page.getByRole("button", { name: "Se connecter", exact: true }).click();
    await page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ }).waitFor();
    await page.goto("/app/inspections"); await page.waitForTimeout(3000);
    console.log("ROLEPAGE", email, JSON.stringify(await page.locator("h1,h2").allInnerTexts()).slice(0, 300), "errors=", JSON.stringify(errors).slice(0, 300));
  });
}
