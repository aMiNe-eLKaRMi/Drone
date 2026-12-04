import { test, expect, type Page } from "@playwright/test";
import { credential } from "./saada-helpers";

async function loginAs(page: Page, email: string) {
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,/ })).toBeVisible();
}

async function apiLogin(page: Page, email: string) {
  const r = await page.request.post("/api/auth/login", {
    data: { email, password: credential("DEMO_PASSWORD") }, failOnStatusCode: false });
  return r.status();
}

test("utilisateurs : création, modification, désactivation refusée côté serveur, réactivation", async ({ page }) => {
  const stamp = Date.now();
  await loginAs(page, "admin@residia.demo");
  // Création d'un technicien depuis le formulaire visible.
  await page.goto("/app/technicians");
  await page.getByRole("button", { name: "Nouveau technicien", exact: true }).click();
  await page.getByLabel("Nom complet").fill(`Technicien Test ${stamp}`);
  await page.getByLabel("Adresse email").fill(`tech.${stamp}@residia-test.ma`);
  await page.getByLabel("Téléphone").fill("+212 600 000 999");
  await page.getByLabel("Spécialité").fill("Façades");
  // Wait for the server's answer: navigating while the POST is in flight
  // reloaded the list before the row existed (intermittent, 29 Nov).
  const created = page.waitForResponse(r => r.request().method() === "POST" && /\/api\/users$/.test(new URL(r.url()).pathname));
  await page.getByRole("dialog").getByRole("button", { name: "Enregistrer", exact: true }).click();
  expect((await created).status()).toBeLessThan(300);
  const formError = page.getByRole("dialog").getByRole("alert");
  if (await formError.isVisible({ timeout: 2_000 }).catch(() => false)) console.log("FORM_ERROR", await formError.innerText());
  const done = page.getByRole("button", { name: "Terminer", exact: true });
  if (await done.isVisible({ timeout: 5_000 }).catch(() => false)) await done.click();
  await page.goto("/app/technicians");
  await expect(page.getByText(`Technicien Test ${stamp}`)).toBeVisible();

  // Désactivation d'un compte existant (Nora), refus de connexion, réactivation.
  expect(await apiLogin(page, "nora@residia.demo")).toBe(200);
  // Test runs add technicians (12 per page, newest first): search like a user.
  await page.goto("/app/technicians?q=Nora");
  await page.getByText("Nora Mansouri").first().click();
  await page.getByRole("button", { name: "Modifier", exact: true }).click();
  await page.getByRole("checkbox", { name: /Compte actif/ }).uncheck();
  await page.getByRole("dialog").getByRole("button", { name: "Enregistrer les modifications" }).click();
  await expect(page.getByText("Compte désactivé").first()).toBeVisible();
  expect(await apiLogin(page, "nora@residia.demo")).not.toBe(200);
  await page.getByRole("button", { name: "Modifier", exact: true }).click();
  await page.getByRole("checkbox", { name: /Compte actif/ }).check();
  await page.getByRole("dialog").getByRole("button", { name: "Enregistrer les modifications" }).click();
  await expect(page.getByText("Compte désactivé")).toHaveCount(0);
  expect(await apiLogin(page, "nora@residia.demo")).toBe(200);
});

test("client possédant plusieurs appartements Saada : association, accès et dissociation", async ({ page, browser }) => {
  await loginAs(page, "admin@residia.demo");
  // Test runs add clients (12 per page, newest first): search like a user.
  await page.goto("/app/clients?q=Omar");
  await page.getByText("Omar Alami").first().click();
  await expect(page.getByRole("heading", { name: "Appartements Saada associés" })).toBeVisible();
  const panel = page.locator(".saada-client-apartment-list");
  const pick = async (building: string, apartment: string, on: boolean) => {
    const group = panel.locator("details").filter({ has: page.locator(`summary[title="${building}"]`) });
    // The list shows short codes (B6); the technical reference stays in the title.
    const box = group.locator("label").filter({ has: page.locator(`span[title="${apartment}"]`) }).locator("input[type=checkbox]");
    if (!(await box.isVisible())) await group.locator("summary").click();
    await expect(box).toBeVisible();
    // Server-controlled checkbox: its state follows the API response.
    if ((await box.isChecked()) !== on) await box.click();
    const alert = page.getByRole("alert");
    await expect.poll(async () => (await alert.count()) ? `ERROR ${await alert.first().innerText()}` : String(await box.isChecked()),
      { timeout: 15_000 }).toBe(String(on));
  };
  await pick("SAADA-PREVIEW-42-B02", "SAADA-PREVIEW-42-B02-E01-A02", true);
  await pick("SAADA-PREVIEW-42-B05", "SAADA-PREVIEW-42-B05-E03-A04", true);
  // Short codes: building B, floor 1, 2nd apartment = B6; building E, floor 3, 4th = E16.
  await expect(panel.locator('span[title="SAADA-PREVIEW-42-B02-E01-A02"]')).toHaveText("B6");
  await expect(panel.locator('span[title="SAADA-PREVIEW-42-B05-E03-A04"]')).toHaveText("E16");

  const client = await browser.newPage();
  await loginAs(client, "omar@residia.demo");
  const token = await client.evaluate(() => sessionStorage.getItem("residia.session") || "");
  const tree = await (await client.request.get("/api/saada/tree", { headers: { Authorization: `Bearer ${token}` } })).json();
  const refs = tree.buildings.flatMap((b: any) => b.apartments.map((a: any) => a.reference)).sort();
  expect(refs).toEqual(["SAADA-PREVIEW-42-B02-E01-A02", "SAADA-PREVIEW-42-B05-E03-A04"]);
  // Inspections/missions Saada restent réservées à l'administrateur.
  expect((await client.request.get("/api/saada/missions", { headers: { Authorization: `Bearer ${token}` } })).status()).toBe(403);

  await pick("SAADA-PREVIEW-42-B05", "SAADA-PREVIEW-42-B05-E03-A04", false);
  const after = await (await client.request.get("/api/saada/tree", { headers: { Authorization: `Bearer ${token}` } })).json();
  expect(after.buildings.flatMap((b: any) => b.apartments.map((a: any) => a.reference))).toEqual(["SAADA-PREVIEW-42-B02-E01-A02"]);
  await pick("SAADA-PREVIEW-42-B02", "SAADA-PREVIEW-42-B02-E01-A02", false);
  await client.close();
});
