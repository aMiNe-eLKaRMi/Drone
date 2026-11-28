import { test } from "@playwright/test";
import { login, missionId } from "./saada-helpers";
test("probe outside-H panel", async ({ page }) => {
  page.on("request", r => { if (r.url().includes("/api/saada/")) console.log("REQ", r.method(), r.url().split("/api")[1]); });
  page.on("response", r => { if (r.url().includes("/api/saada/")) console.log("RESP", r.status(), r.url().split("/api")[1]); });
  page.on("console", m => { if (m.type() === "error") console.log("CONSOLE", m.text().slice(0, 200)); });
  page.on("pageerror", e => console.log("PAGEERROR", e.message.slice(0, 300)));
  await login(page);
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${missionId}"]`).click();
  await page.waitForTimeout(8000);
  console.log("STATUSTEXT", (await page.locator(".saada-recovery-review").allInnerTexts()).join(" | ").slice(0, 600));
  console.log("PANEL", await page.locator('section[aria-labelledby="outside-h-restart-title"]').count());
  for (const t of await page.getByRole("alert").allInnerTexts()) console.log("ALERT", t.slice(0, 300));
  console.log("BTN", JSON.stringify((await page.getByRole("button").allInnerTexts()).filter(b => /Repren|Réessay|Vérifier/.test(b))));
});
