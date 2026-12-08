import { test } from "@playwright/test";
import path from "node:path";
import { login, missionId, missionSnapshot } from "./saada-helpers";

const evidenceDir = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_campaign_20261127_soir";

test("reconnaissance état mission Saada", async ({ page }) => {
  await login(page);
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${missionId}"]`).click();
  await page.waitForTimeout(4000);
  const snap = await missionSnapshot(page);
  console.log("STATE", snap.status, snap.body.status, snap.body.executor?.state, JSON.stringify(snap.body.executor?.diagnostic || {}));
  const buttons = await page.getByRole("button").allInnerTexts();
  console.log("BUTTONS", JSON.stringify(buttons.filter(b => b.trim())));
  const retry = page.getByRole("button", { name: "Réessayer après échec de démarrage" });
  if (await retry.isVisible().catch(() => false)) await retry.scrollIntoViewIfNeeded();
  await page.screenshot({ path: path.join(evidenceDir, "00-etat-initial-inspections.png") });
  const section = retry.locator("xpath=ancestor::section[1]");
  if (await section.count()) console.log("PANEL", (await section.innerText()).slice(0, 1500));
});
