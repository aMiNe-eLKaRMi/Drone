import { test, expect } from "@playwright/test";
import { login, missionId } from "./saada-helpers";

// Retiré lors de la refonte du 08/12/2026 : galerie de campagne remplacée par les galeries de l’inspection (§8) ; couvert par hub-workflow.spec.ts.
test.skip("galerie de campagne : pagination, chargement à la demande, ouverture d'une photo", async ({ page }) => {
  test.setTimeout(180_000);
  const failed: string[] = [];
  page.on("console", m => { if (/ERR_INSUFFICIENT_RESOURCES/.test(m.text())) failed.push(m.text()); });
  const frameRequests: string[] = [];
  page.on("request", r => { if (/\/frames\//.test(r.url())) frameRequests.push(r.url()); });
  await login(page);
  await page.goto("/app/inspections");
  // Only the 5 most recent missions are listed until the history is expanded.
  const allHistory = page.getByRole("button", { name: /Afficher tout l’historique/ });
  if (await page.locator(`[data-mission-id="${missionId}"]`).count() === 0 && await allHistory.count()) await allHistory.click();
  await page.locator(`[data-mission-id="${missionId}"]`).click();
  const cards = page.locator(".saada-photo-card");
  await expect(cards.first()).toBeVisible({ timeout: 60_000 });
  expect(await cards.count()).toBe(60);
  const more = page.getByRole("button", { name: /Afficher \d+ de plus/ });
  await expect(page.getByText(/60 \/ \d+ captures affichées/)).toBeVisible();
  await page.waitForTimeout(3000);
  const before = frameRequests.length;
  console.log("FRAME_REQUESTS_AFTER_LOAD", before);
  expect(before).toBeLessThanOrEqual(60);               // only visible thumbnails are fetched
  await more.click();
  await expect.poll(() => cards.count()).toBe(120);
  await cards.nth(100).scrollIntoViewIfNeeded();
  await expect(cards.nth(100).locator("img")).toBeVisible({ timeout: 30_000 });
  await cards.nth(100).click();
  const dialog = page.getByRole("dialog", { name: "Détail de la capture" });
  await expect(dialog.locator("img")).toBeVisible({ timeout: 30_000 });
  await page.keyboard.press("Escape");
  await page.screenshot({ path: "test-results/evidence/audit_20261128/galerie-pagination.png" });
  expect(failed).toEqual([]);
});
