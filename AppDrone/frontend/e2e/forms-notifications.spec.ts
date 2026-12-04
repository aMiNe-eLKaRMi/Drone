import { test, expect, type Page } from "@playwright/test";
import { credential } from "./saada-helpers";

async function loginAs(page: Page, email: string) {
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,/ })).toBeVisible();
}

test("formulaire : données invalides refusées et double clic sans doublon", async ({ page }) => {
  await loginAs(page, "admin@residia.demo");
  await page.goto("/app/residences");
  const token = await page.evaluate(() => sessionStorage.getItem("residia.session") || "");
  const count = async () => { const b = await (await page.request.get("/api/residences", { headers: { Authorization: `Bearer ${token}` } })).json();
    return Array.isArray(b) ? b.length : (b.total ?? b.items?.length ?? 0); };
  const before = await count();
  await page.getByRole("button", { name: "Nouvelle résidence", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(dialog).toBeVisible();                       // empty form not submitted
  const name = `Résidence double clic ${Date.now()}`;
  await dialog.getByLabel("Nom de la résidence").fill(name);
  await dialog.getByLabel("Adresse complète").fill("1 rue du Test, Casablanca");
  await dialog.getByRole("button", { name: "Enregistrer", exact: true }).dblclick();
  await expect(dialog).toBeHidden({ timeout: 15_000 });
  await expect.poll(count).toBe(before + 1);                // exactly one record
  // Residences are listed by name, 12 per page: with accumulated test data the
  // new one may sit on page 2. Search it as a user would (30 Nov 2026).
  await page.goto(`/app/residences?q=${encodeURIComponent(name)}`);
  await expect(page.getByText(name)).toHaveCount(1);
});

test("notifications : liste et marquage comme lues", async ({ page }) => {
  await loginAs(page, "yasmine@residia.demo");
  const token = await page.evaluate(() => sessionStorage.getItem("residia.session") || "");
  const unread = async () => (await (await page.request.get("/api/notifications/unread-count", { headers: { Authorization: `Bearer ${token}` } })).json()).count;
  await page.goto("/app/notifications");
  await expect(page.getByRole("heading", { name: "Notifications", exact: true })).toBeVisible();
  console.log("UNREAD_BEFORE", await unread());
  const all = page.getByRole("button", { name: /Tout marquer comme lu/ });
  if (await all.isVisible().catch(() => false)) {
    await all.click();
    await expect.poll(unread).toBe(0);
  }
  console.log("UNREAD_AFTER", await unread());
});
