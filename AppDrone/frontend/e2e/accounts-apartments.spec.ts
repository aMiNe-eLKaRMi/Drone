import { test, expect, type Page } from "@playwright/test";
import { login as sharedLogin, credential } from "./saada-helpers";

async function loginAs(page: Page, email: string) {
  await sharedLogin(page, email); // session reused after the first form login (RI-08)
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
  // Refonte du 08/12/2026 : fiche client → « Appartements associés » et éditeur de sélection.
  const panel = page.locator("section", { has: page.getByRole("heading", { name: "Appartements associés", exact: true }) });
  await expect(panel).toBeVisible();
  const pick = async (apartment: string, on: boolean) => {
    await panel.getByRole("button", { name: /Modifier les appartements associés/ }).click();
    const editor = page.getByRole("dialog", { name: "Modifier les appartements associés" });
    await editor.getByPlaceholder("Ex. : A01, H, B08…").fill(apartment);
    const box = editor.locator(".hx-pick-list input[type=checkbox]");
    await expect(box).toHaveCount(1);
    if ((await box.isChecked()) !== on) await box.click();
    const saved = page.waitForResponse(r => r.request().method() === "POST" && /\/api\/hub\/clients\/\d+\/apartments$/.test(new URL(r.url()).pathname));
    await editor.getByRole("button", { name: "Enregistrer les associations" }).click();
    expect((await saved).status()).toBe(200);
    await expect(editor).toHaveCount(0);
  };
  await pick("SAADA-PREVIEW-42-B02-E01-A02", true);
  await pick("SAADA-PREVIEW-42-B05-E03-A04", true);
  // Business codes on the cards (same tokens as the photo names: BB_A06…).
  await expect(panel.getByRole("heading", { name: /Bâtiment B · Appartement A06/ })).toBeVisible();
  await expect(panel.getByRole("heading", { name: /Bâtiment E · Appartement A16/ })).toBeVisible();

  const client = await browser.newPage();
  await loginAs(client, "omar@residia.demo");
  const token = await client.evaluate(() => sessionStorage.getItem("residia.session") || "");
  const tree = await (await client.request.get("/api/saada/tree", { headers: { Authorization: `Bearer ${token}` } })).json();
  const refs = tree.buildings.flatMap((b: any) => b.apartments.map((a: any) => a.reference)).sort();
  expect(refs).toEqual(["SAADA-PREVIEW-42-B02-E01-A02", "SAADA-PREVIEW-42-B05-E03-A04"]);
  // Inspections/missions Saada restent réservées à l'administrateur.
  expect((await client.request.get("/api/saada/missions", { headers: { Authorization: `Bearer ${token}` } })).status()).toBe(403);

  await pick("SAADA-PREVIEW-42-B05-E03-A04", false);
  const after = await (await client.request.get("/api/saada/tree", { headers: { Authorization: `Bearer ${token}` } })).json();
  expect(after.buildings.flatMap((b: any) => b.apartments.map((a: any) => a.reference))).toEqual(["SAADA-PREVIEW-42-B02-E01-A02"]);
  await pick("SAADA-PREVIEW-42-B02-E01-A02", false);
  await client.close();
});
