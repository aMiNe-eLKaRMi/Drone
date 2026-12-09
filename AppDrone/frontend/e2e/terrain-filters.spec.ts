import { test, expect } from "@playwright/test";
import { login } from "./saada-helpers";

const OUT = process.env.EVIDENCE_DIR || "test-results";

test("inspections terrain : 4 filtres dynamiques sur toute la largeur", async ({ page }) => {
  await login(page);
  for (const width of [1440, 900, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/app/inspections-terrain");
    const bar = page.getByRole("search");
    await expect(bar.locator(".hx-filter")).toHaveCount(4);
    await expect(bar.locator(".hx-filter > span")).toHaveText(["Bâtiment", "Appartement", "Statut", "Type de défaut"]);
    for (const gone of ["Façade", "Étage", "Inspection"]) await expect(bar.getByLabel(gone, { exact: true })).toHaveCount(0);
    await expect(bar.getByLabel("Rechercher une inspection")).toBeVisible();
    await expect(bar.getByText(/\d+ inspections?$/)).toBeVisible();
    await expect(bar.getByRole("button", { name: /Réinitialiser les filtres/ })).toBeVisible();
    const geo = await bar.locator(".hx-filter").evaluateAll((els) => els.map((e) => { const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width }; }));
    const grid = await bar.locator(".hx-filter-grid").boundingBox();
    const perRow = width >= 1001 ? 4 : width > 520 ? 2 : 1;
    expect(new Set(geo.map((g) => Math.round(g.y))).size).toBe(4 / perRow);
    for (const g of geo) expect(Math.abs(g.w - geo[0].w)).toBeLessThan(2);
    const rowWidth = geo.slice(0, perRow).reduce((a, g) => a + g.w, 0) + (perRow - 1) * (geo[1] && perRow > 1 ? geo[1].x - geo[0].x - geo[0].w : 0);
    expect(Math.abs(rowWidth - grid!.width)).toBeLessThan(3);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    await page.screenshot({ path: `${OUT}/terrain_filtres_${width}.png` });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  // Dynamic options: every value comes from the API facets, with its inspection count.
  const token = await page.evaluate(() => sessionStorage.getItem("residia.session"));
  const facets = (await (await page.request.get("/api/hub/inspections", { headers: { Authorization: `Bearer ${token}` } })).json()).facets;
  const bar = page.getByRole("search");
  for (const [label, key] of [["Bâtiment", "building"], ["Appartement", "apartment"], ["Statut", "status"], ["Type de défaut", "defect"]]) {
    const values = await bar.getByLabel(label, { exact: true }).locator("option").evaluateAll((o) => o.map((x) => (x as HTMLOptionElement).value).filter(Boolean));
    expect(values.sort()).toEqual(facets[key].map((o: { value: unknown }) => String(o.value)).sort());
  }
  const counter = bar.getByText(/\d+ inspections?$/);
  const before = await counter.innerText();
  const building = await bar.getByLabel("Bâtiment", { exact: true }).locator("option").nth(1).getAttribute("value");
  await bar.getByLabel("Bâtiment", { exact: true }).selectOption(building!);
  await expect(page).toHaveURL(new RegExp(`building=${building}`));
  await expect(page.getByText("Mise à jour…")).toHaveCount(0);
  const narrowed = await (await page.request.get(`/api/hub/inspections?building=${building}`, { headers: { Authorization: `Bearer ${token}` } })).json();
  await expect(counter).toHaveText(`${narrowed.items.length} inspection${narrowed.items.length > 1 ? "s" : ""}`);
  const apts = await bar.getByLabel("Appartement", { exact: true }).locator("option").evaluateAll((o) => o.map((x) => (x as HTMLOptionElement).value).filter(Boolean));
  expect(apts.sort()).toEqual(narrowed.facets.apartment.map((o: { value: unknown }) => String(o.value)).sort());
  await page.screenshot({ path: `${OUT}/terrain_filtre_batiment.png` });
  await bar.getByRole("button", { name: /Réinitialiser les filtres/ }).click();
  await expect(counter).toHaveText(before);
  await expect(page).not.toHaveURL(/building=/);
});
