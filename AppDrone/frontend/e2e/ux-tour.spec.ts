import { test, expect, type Page } from "@playwright/test";
import { login } from "./saada-helpers";

// Read-only tour that captures each role's main pages (desktop, tablet, phone)
// and checks the short building/apartment codes are what users see.
const OUT = process.env.UX_SHOTS || "test-results/evidence/audit_ux_20261128/apres";
const shot = (page: Page, name: string) => page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true });
const noTechnicalRefs = async (page: Page) => {
  await expect(page.locator("main"), "exactly one main landmark").toHaveCount(1);
  const text = await page.locator("main").innerText();
  expect(text, "technical Saada references must not be shown as names").not.toMatch(/preview_B\d{3}/);
};

for (const [role, email] of [["admin", "admin@residia.demo"], ["client", "yasmine@residia.demo"], ["technicien", "amine@residia.demo"]] as const) {
  test(`tour ${role}`, async ({ page }) => {
    test.setTimeout(240_000);
    await login(page, email);
    await shot(page, `${role}-01-accueil`);
    for (const [path, name] of [["/app/residences", "residences"], ["/app/buildings", "batiments"], ["/app/apartments", "appartements"],
                                 ["/app/inspections", "inspections"], ["/app/anomalies", "anomalies"], ["/app/saada", "saada"]] as const) {
      const response = await page.goto(path);
      expect(response?.status() ?? 200).toBeLessThan(500);
      await page.waitForLoadState("networkidle").catch(() => undefined);
      await expect(page.locator("main")).toBeVisible();
      await noTechnicalRefs(page);
      await shot(page, `${role}-${name}`);
    }
  });
}

test("admin Saada inventory uses Bâtiment A / A1 codes", async ({ page }) => {
  await login(page);
  await page.goto("/app/saada");
  const card = page.locator(".saada-building-card").first();
  await expect(card.locator("summary strong")).toHaveText("Bâtiment A", { timeout: 30_000 });
  await card.locator("summary").click();
  await expect(card.locator(".saada-apartment-code").first()).toHaveText("A1");
  await expect(card.locator(".saada-apartment-code").first()).toHaveAttribute("title", "SAADA-PREVIEW-42-B01-E00-A01");
});

for (const [label, size] of [["tablette", { width: 820, height: 1180 }], ["mobile", { width: 390, height: 844 }]] as const) {
  test(`responsive ${label}`, async ({ page }) => {
    await page.setViewportSize(size);
    await login(page);
    await shot(page, `responsive-${label}-accueil`);
    await page.goto("/app/saada");
    await page.waitForLoadState("networkidle").catch(() => undefined);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, "no horizontal page scroll").toBeLessThanOrEqual(1);
    await shot(page, `responsive-${label}-saada`);
  });
}

test("dashboard overview per role", async ({ browser }) => {
  for (const email of ["admin@residia.demo", "yasmine@residia.demo", "amine@residia.demo"]) {
    const context = await browser.newContext();
    const page = await context.newPage();
    await login(page, email);
    // Since the 08/12/2026 redesign, clients land on « Mes biens » and technicians on their dashboard.
    if (!email.startsWith("admin")) {
      if (email.startsWith("yasmine")) await expect(page.getByRole("heading", { name: "Mes biens", exact: true })).toBeVisible();
      else await expect(page.getByRole("img", { name: /Répartition de \d+ interventions par statut/ })).toBeVisible();
      await page.screenshot({ path: `${OUT}/tableau-de-bord-${email.split("@")[0]}.png`, fullPage: true });
      await context.close();
      continue;
    }
    const strip = page.getByRole("region", { name: "Vue d’ensemble" });
    await expect(strip.locator(".overview-item")).toHaveCount(7);
    const token = await page.evaluate(() => sessionStorage.getItem("residia.session"));
    expect(token).toBeTruthy();
    const api = await context.request.get("/api/dashboard", { headers: { Authorization: `Bearer ${token}` } });
    const portfolio = (await api.json()).portfolio;
    await expect(strip.locator(".overview-item", { hasText: "Appartements" }).locator("strong")).toHaveText(String(portfolio.apartments));
    await expect(strip.locator(".overview-item", { hasText: "Bâtiments" }).locator("strong")).toHaveText(String(portfolio.buildings));
    if (email.startsWith("admin")) {
      await expect(page.getByRole("heading", { name: "Inspections par drone" })).toBeVisible();
      for (const value of await page.locator(".action-cards a strong").allInnerTexts())
        expect(Number(value.trim())).toBeGreaterThan(0);
      expect(portfolio.missions_active).toBeDefined();
    } else {
      expect(portfolio.missions_active).toBeUndefined();
    }
    await page.screenshot({ path: `${OUT}/tableau-de-bord-${email.split("@")[0]}.png`, fullPage: true });
    await context.close();
  }
});

test("3D viewer: labelled buildings, zoom/rotate buttons, keyboard focus", async ({ page }) => {
  test.setTimeout(120_000);
  await login(page);
  await page.goto("/app/saada");
  const viewer = page.getByRole("region", { name: /Vue 3D/ }).or(page.locator(".saada-viewer"));
  await expect(page.locator(".saada-model-loading")).toHaveCount(0, { timeout: 60_000 });
  await expect(page.locator(".saada-legend-building")).toBeVisible();
  const canvas = page.locator(".saada-view-canvas canvas");
  const before = await canvas.screenshot();
  await page.getByRole("button", { name: "Zoomer", exact: true }).click();
  await page.getByRole("button", { name: "Zoomer", exact: true }).click();
  await page.getByRole("button", { name: "Tourner à droite" }).click();
  await page.waitForTimeout(600);
  const after = await canvas.screenshot();
  expect(Buffer.compare(before, after), "the view changed after zoom/rotate").not.toBe(0);
  await page.locator(".saada-view-canvas").focus();
  await expect(page.locator(".saada-view-canvas")).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await page.locator(".saada-viewer").first().screenshot({ path: `${OUT}/vue-3d-batiments.png` });
  await page.getByRole("button", { name: "Vue initiale" }).click();
  void viewer;
});
