import { test, expect } from "@playwright/test";
import type { Page } from "@playwright/test";
import { login, sessionToken } from "./saada-helpers";

// Refonte du 08/12/2026 : inspections métier, validation, espaces client et
// technicien. Lecture seule sur la pile isolée (aucune simulation, aucune
// décision modifiée) : le scénario complet est rejoué par le script de recette.

async function api(page: Page, path: string) {
  const token = await sessionToken(page);
  return page.request.get("/api" + path, { headers: { Authorization: `Bearer ${token}` } });
}
const navItems = (page: Page) => page.locator(".sidebar nav .nav-item span:first-of-type").allInnerTexts();

test("admin : inspections terrain, filtres interdépendants et réinitialisation", async ({ page }) => {
  await login(page, "admin@residia.demo");
  await page.goto("/app/inspections-terrain");
  await expect(page.getByRole("heading", { name: "Inspections terrain", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Planifier une inspection/ })).toHaveCount(0);
  const nav = await navItems(page);
  expect(nav.join("|")).not.toMatch(/Analyse|Anomalies|Zones/);
  const count = page.locator(".hx-filterbar-foot > span").first();
  await expect(count).toContainText("inspection");
  const before = await count.innerText();
  const building = page.getByLabel("Bâtiment");
  const value = await building.locator("option").nth(1).getAttribute("value");
  await building.selectOption(value!);
  await expect(page).toHaveURL(/building=/);
  await expect(count).not.toHaveText(before);
  // Dependent filter: every apartment offered belongs to the chosen building.
  // Option text: "Bâtiment <code>[ · <résidence>] (<n>)".
  const code = (await building.locator("option:checked").innerText()).replace("Bâtiment ", "").replace(/\s*\(\d+\)\s*$/, "").trim();
  // Wait until the facets of the filtered request are rendered.
  await expect.poll(async () => {
    const labels = (await page.getByLabel("Appartement").locator("option").allInnerTexts()).filter((l) => !/^Tous|^Aucune/.test(l));
    return labels.every((l) => l.startsWith(code + " ·"));
  }, { timeout: 10_000 }).toBe(true);
  await page.getByRole("button", { name: /Réinitialiser les filtres/ }).click();
  await expect(page).not.toHaveURL(/building=/);
  await expect(count).toHaveText(before);
});

test("admin : détail d’une inspection, galeries, visionneuse et aperçu PDF", async ({ page }) => {
  await login(page, "admin@residia.demo");
  const list = await (await api(page, "/hub/inspections")).json();
  const target = list.items.find((i: any) => i.drone && i.photo_count > 0 && i.photo_count < 200) || list.items[0];
  await page.goto(`/app/inspections/${target.id}`);
  await expect(page.getByRole("heading", { name: target.title })).toBeVisible();
  for (const title of ["Photographies avec anomalie présumée", "Photographies sans anomalie présumée", "À examiner"]) {
    await expect(page.getByRole("heading", { name: new RegExp(title) })).toBeVisible();
  }
  for (const gone of ["Observations", "Conclusion"]) await expect(page.getByRole("heading", { name: gone, exact: true })).toHaveCount(0);
  const first = page.locator(".hx-photo").first();
  const name = (await first.locator("strong").first().innerText()).trim();
  expect(name).toMatch(/^B[A-P]_(A\d{2}|F\d{2}_E\d{2})_I\d{3}\.jpg$/);
  await first.locator(".hx-photo-open").click();
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  await expect(page.getByText("Proposition du référentiel")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: /Générer le rapport PDF/ }).click();
  await expect(page.getByText(/Rapport provisoire|Aperçu/).first()).toBeVisible({ timeout: 20_000 });
});

test("client : menu restreint, biens, notifications", async ({ page }) => {
  await login(page, "yasmine@residia.demo");
  await page.goto("/app");
  await expect(page.getByRole("heading", { name: "Mes biens", exact: true })).toBeVisible();
  expect(await navItems(page)).toEqual(["Mes biens", "Inspections", "Interventions", "Notifications", "Mon profil"]);
  await page.goto("/app/notifications");
  await expect(page.getByRole("heading", { name: "Notifications", exact: true })).toBeVisible();
  for (const path of ["/app/clients", "/app/reports", "/app/audit"]) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/app$/);
  }
  expect((await api(page, "/hub/technician/stats")).status()).toBe(403);
});

test("technicien : menu, tableau de bord et diagramme cohérent", async ({ page }) => {
  await login(page, "amine@residia.demo");
  await page.goto("/app");
  expect(await navItems(page)).toEqual(["Tableau de bord", "Mes interventions", "Notifications", "Mon profil"]);
  const stats = await (await api(page, "/hub/technician/stats")).json();
  const rows = page.locator(".hx-legend tbody tr");
  await expect(rows).toHaveCount(5);
  const values = (await rows.locator("td:first-of-type").allInnerTexts()).map(Number);
  expect(values.reduce((a, b) => a + b, 0)).toBe(stats.total);
  await page.goto("/app/inspections");
  await expect(page).toHaveURL(/\/app$/);
  const list = await (await api(page, "/hub/interventions")).json();
  for (const iv of list) expect(iv.technicians.some((t: any) => /Amine/.test(t.name))).toBeTruthy();
});
