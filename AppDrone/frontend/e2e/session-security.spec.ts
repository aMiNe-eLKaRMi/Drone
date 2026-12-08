import { test, expect } from "@playwright/test";
import { execSync } from "node:child_process";
import { credential } from "./saada-helpers";

// Isolated stack only (residia-e2e): these tests write to its database.
// SQL is passed on stdin to avoid shell quoting of literals.
const psql = (sql: string) => execSync(
  `docker exec -i residia-e2e-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'`, { input: sql }).toString().trim();

async function login(page: any, email: string, password = credential("DEMO_PASSWORD")) {
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
}

test("session expirée côté serveur : retour à la connexion", async ({ page }) => {
  await login(page, "mehdi@residia.demo");
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();
  psql("update auth_sessions set expires_at = now() - interval '1 minute' where user_id = (select id from users where email='mehdi@residia.demo')");
  await page.goto("/app/apartments");
  await expect(page.getByRole("heading", { name: "Bienvenue chez vous." })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("Votre session a expiré. Veuillez vous reconnecter.")).toBeVisible();
  console.log("EXPIRED_UI", (await page.locator("body").innerText()).replace(/\s+/g, " ").slice(0, 200));
});

test("déconnexion : l'ancien jeton est refusé par le serveur", async ({ page }) => {
  await login(page, "salma@residia.demo");
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();
  const token = await page.evaluate(() => sessionStorage.getItem("residia.session"));
  await page.getByRole("button", { name: "Se déconnecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Bienvenue chez vous." })).toBeVisible();
  const r = await page.request.get("/api/me", { headers: { Authorization: `Bearer ${token}` }, failOnStatusCode: false });
  expect(r.status()).toBe(401);
});

test("limitation des essais de connexion : message après 10 échecs", async ({ page }) => {
  const email = `inconnu.${Date.now()}@residia-test.ma`;
  let last = "";
  for (let i = 0; i < 11; i++) {
    await login(page, email, "mauvais-mot-de-passe");
    last = await page.getByRole("alert").first().innerText({ timeout: 10_000 }).catch(() => "");
  }
  console.log("RATE_LIMIT_UI", last);
  expect(last).toMatch(/Trop de tentatives/);
});
