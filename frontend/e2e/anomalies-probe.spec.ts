import { test, expect } from "@playwright/test";
import { login } from "./saada-helpers";
test("anomalies : résultats, attribution, photo", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", e => errors.push("JS " + e.message.slice(0, 120)));
  page.on("console", m => { if (m.type() === "error") errors.push("CONSOLE " + m.text().slice(0, 120)); });
  await login(page);
  await page.goto("/app/anomalies");
  await page.waitForTimeout(6000);
  const body = (await page.locator("main").allInnerTexts()).join(" ");
  console.log("COUNTS", JSON.stringify({ aConfirmer: (body.match(/Appartement à confirmer/g) || []).length, partieCommune: (body.match(/Partie commune/g) || []).length,
    appartement: (body.match(/Appartement SAADA/g) || []).length, imgs: await page.locator("img.saada-anomaly-photo").count() }));
  console.log("HEAD", body.replace(/\s+/g, " ").slice(0, 700));
  await page.screenshot({ path: "../docs/validation/saada_app_audit_20261128/05-anomalies.png" });
  const firstCard = page.locator("article, .anomaly-card, button").filter({ has: page.locator("img.saada-anomaly-photo") }).first();
  if (await firstCard.count()) { await firstCard.click().catch(() => undefined); await page.waitForTimeout(2000);
    await page.screenshot({ path: "../docs/validation/saada_app_audit_20261128/06-anomalie-detail.png" }); }
  console.log("ERRORS", errors.length, JSON.stringify([...new Set(errors)].slice(0, 5)));
});
