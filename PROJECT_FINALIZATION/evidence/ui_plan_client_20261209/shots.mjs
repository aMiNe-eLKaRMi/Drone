// Usage: node shots.mjs <base_url> <out_dir> [--no-plan]   (credentials via DEMO_PASSWORD or PROD_ACCOUNTS file)
import { chromium } from "/home/amine/Project/Drone/AppDrone/frontend/node_modules/playwright/index.mjs";
import fs from "node:fs";
const [B, out, flag] = process.argv.slice(2);
const pw = process.env.PROD_ACCOUNTS
  ? fs.readFileSync(process.env.PROD_ACCOUNTS, "utf8").split("\n").map((l) => l.split("\t")).find((c) => c[0] === "admin@residia.demo")[2].trim()
  : process.env.DEMO_PASSWORD;
const SIZES = [[1920, 1080], [1440, 900], [1024, 768], [768, 1024], [390, 844]];
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
const errors = []; page.on("pageerror", (e) => errors.push(e.message));
const t = await (await page.request.post(`${B}/api/auth/login`, { data: { email: "admin@residia.demo", password: pw } })).json();
await page.goto(B + "/"); await page.evaluate((x) => sessionStorage.setItem("residia.session", x), t.access_token);
const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
// Client detail
for (const cid of (process.env.CLIENTS || "8").split(",")) {
await page.setViewportSize({ width: 1920, height: 1080 });
await page.goto(`${B}/app/clients/${cid}`); await page.getByText("Appartements associés").first().waitFor(); await page.waitForTimeout(1500);
for (const [w, h] of SIZES) {
  await page.setViewportSize({ width: w, height: h }); await page.waitForTimeout(400);
  const sec = page.locator("section", { has: page.getByRole("heading", { name: "Appartements associés" }) }).first();
  await sec.scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${out}/client${cid}_${w}x${h}.png`, fullPage: true });
  console.log("client", cid, w, "overflow", await overflow());
}
}
if (flag !== "--no-plan") {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.goto(`${B}/app/inspections`);
  await page.getByRole("radio", { name: /Appartements/ }).click();
  const list = page.locator(".saada-apartment-list label");
  await list.first().waitFor();
  await list.nth(0).locator("input").check(); await list.nth(1).locator("input").check();
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  const summary = page.locator(".saada-plan-summary"); await summary.waitFor({ timeout: 180000 }); await page.waitForTimeout(800);
  for (const [w, h] of SIZES) {
    await page.setViewportSize({ width: w, height: h }); await page.waitForTimeout(400);
    await summary.scrollIntoViewIfNeeded();
    await summary.screenshot({ path: `${out}/plan_resume_${w}x${h}.png` });
    await page.screenshot({ path: `${out}/plan_page_${w}x${h}.png` });
    console.log("plan", w, "overflow", await overflow());
  }
}
console.log("errors", errors);
await browser.close();
