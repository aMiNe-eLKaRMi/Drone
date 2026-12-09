import { test, expect, type Page } from "@playwright/test";
import { login } from "./saada-helpers";

const OUT = process.env.EVIDENCE_DIR || "test-results";
const total = async (page: Page) => Number((await page.locator(".pagination > span").innerText()).match(/sur (\d+)/)![1]);

test("inspections terrain : pagination par 12, réinitialisée par les filtres", async ({ page }) => {
  await login(page);
  await page.goto("/app/inspections-terrain");
  const cards = page.locator(".hx-inspection-card");
  await expect(cards.first()).toBeVisible();
  const n = Number((await page.getByRole("search").getByText(/\d+ inspections?$/).innerText()).match(/\d+/)![0]);
  test.skip(n <= 12, "moins de 13 inspections disponibles");
  await expect(cards).toHaveCount(12);
  expect(await total(page)).toBe(n);
  const first = await cards.first().getAttribute("href");
  const pages = Math.ceil(n / 12);
  await expect(page.getByText(`Page 1 sur ${pages}`)).toBeVisible();
  await page.screenshot({ path: `${OUT}/pagination_terrain_p1.png`, fullPage: true });
  await page.getByRole("button", { name: "Page suivante" }).click();
  await expect(page.getByText(`Page 2 sur ${pages}`)).toBeVisible();
  await expect(cards.first()).not.toHaveAttribute("href", first!);
  for (let p = 2; p < pages; p++) await page.getByRole("button", { name: "Page suivante" }).click();
  await expect(cards).toHaveCount(n - (pages - 1) * 12);
  await expect(page.getByRole("button", { name: "Page suivante" })).toBeDisabled();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator(".pagination").scrollIntoViewIfNeeded();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  await page.screenshot({ path: `${OUT}/pagination_terrain_390.png` });
  await page.setViewportSize({ width: 1440, height: 900 });
  const status = page.getByRole("search").getByLabel("Statut", { exact: true });
  await status.selectOption({ index: 1 });
  await expect(page.getByText("Mise à jour…")).toHaveCount(0);
  const filtered = Number((await page.getByRole("search").getByText(/\d+ inspections?$/).innerText()).match(/\d+/)![0]);
  await expect(cards).toHaveCount(Math.min(12, filtered));
  if (filtered > 12) await expect(page.getByText(/^Page 1 sur/)).toBeVisible();
  else await expect(page.locator(".pagination")).toHaveCount(0);
});

test("rapports : pagination par 10, réinitialisée par les onglets", async ({ page }) => {
  await login(page);
  await page.goto("/app/reports");
  const cards = page.locator("li.hx-report-card");
  await expect(cards.first()).toBeVisible();
  const n = Number(await page.getByRole("tab", { name: /Tous/ }).locator(".hx-count, span").last().innerText());
  test.skip(n <= 10, "moins de 11 rapports disponibles");
  await expect(cards).toHaveCount(10);
  expect(await total(page)).toBe(n);
  await page.screenshot({ path: `${OUT}/pagination_rapports_p1.png`, fullPage: true });
  const pages = Math.ceil(n / 10);
  for (let p = 1; p < pages; p++) await page.getByRole("button", { name: "Page suivante" }).click();
  await expect(page.getByText(`Page ${pages} sur ${pages}`)).toBeVisible();
  await expect(cards).toHaveCount(n - (pages - 1) * 10);
  await page.getByRole("tab", { name: /Publiés/ }).click();
  const published = Number(await page.getByRole("tab", { name: /Publiés/ }).locator("span").last().innerText());
  await expect(cards).toHaveCount(Math.min(10, published));
  if (published > 10) await expect(page.getByText(/^Page 1 sur/)).toBeVisible();
});
