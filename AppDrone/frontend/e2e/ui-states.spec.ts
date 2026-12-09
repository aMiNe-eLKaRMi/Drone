import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs";
import { login } from "./saada-helpers";
// Light test mission (28 photos) so the intercepted detail response is fast.
// Telemetry is mocked below; any mission of the target stack will do. The old
// pinned id existed only in the local production database (30 Nov 2026).
let missionId = process.env.UI_MISSION_ID || "";

const evidenceDir = "test-results/evidence/audit_20261128";
fs.mkdirSync(evidenceDir, { recursive: true });

async function canvasShot(page: Page) {
  return page.locator(".saada-view-canvas canvas").screenshot();
}

test("modèle 3D : chargement, rotation, zoom, vue initiale", async ({ page }) => {
  test.setTimeout(240_000);
  await login(page);
  await page.goto("/app/saada");
  const canvas = page.locator(".saada-view-canvas canvas");
  await expect(canvas).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/Chargement du modèle 3D/)).toHaveCount(0, { timeout: 120_000 });
  const initial = await canvasShot(page);
  const box = (await canvas.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down(); await page.mouse.move(box.x + box.width / 2 + 160, box.y + box.height / 2 + 40, { steps: 8 }); await page.mouse.up();
  await page.waitForTimeout(800);
  const rotated = await canvasShot(page);
  expect(Buffer.compare(initial, rotated)).not.toBe(0);
  await page.mouse.wheel(0, -600); await page.waitForTimeout(800);
  const zoomed = await canvasShot(page);
  expect(Buffer.compare(rotated, zoomed)).not.toBe(0);
  await page.getByRole("button", { name: "Vue initiale" }).click(); await page.waitForTimeout(1200);
  await page.screenshot({ path: `${evidenceDir}/3d-vue-initiale.png` });
});

// Telemetry states are rendered from the mission snapshot; intercept only
// that response in the browser (no flight, no server change).
for (const [label, flight, active, expected] of [
  ["absente", null, true, "En attente de télémétrie"],
  ["périmée", { position_world: [1, 2, 3], armed: true }, true, "Dernière position connue à"],
  ["fraîche", { position_world: [1, 2, 3], armed: true }, true, "Drone · position réelle"],
] as const) {
  test(`télémétrie ${label}`, async ({ page }) => {
    test.setTimeout(120_000);
    await login(page);
    if (!missionId) {
      const token = await page.evaluate(() => sessionStorage.getItem("residia.session") || "");
      const history = await (await page.request.get("/api/saada/missions", { headers: { Authorization: `Bearer ${token}` } })).json();
      missionId = history.find((h: any) => ["finished", "failed"].includes(h.status))?.mission_id || "";
      expect(missionId, "une mission terminée doit exister dans l’historique").toBeTruthy();
    }
    await page.route(`**/api/saada/missions/${missionId}`, async route => {
      const response = await route.fetch();
      const body = await response.json();
      body.status = active ? "running" : body.status;
      body.executor = { ...(body.executor || {}), state: "running", runs: [], flight: flight ? { ...flight, updated_at: Date.now() / 1000, position_received_at: Date.now() / 1000 - (label === "périmée" ? 120 : 0.5) } : null };
      await route.fulfill({ response, json: body });
    });
    await page.goto("/app/inspections");
    // Only the 5 most recent missions are listed until the history is expanded.
    const more = page.getByRole("button", { name: /Afficher tout l’historique/ });
    if (await page.locator(`[data-mission-id="${missionId}"]`).count() === 0 && await more.count()) await more.click();
    await page.locator(`[data-mission-id="${missionId}"]`).click();
    await expect(page.getByText(expected).first()).toBeVisible({ timeout: 20_000 });
    await page.screenshot({ path: `${evidenceDir}/telemetrie-${label}.png` });
    await page.unrouteAll({ behavior: "ignoreErrors" });
  });
}

test("petit écran : menu mobile, navigation, aucun débordement horizontal", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 740 });
  await login(page);
  for (const path of ["/app", "/app/inspections", "/app/anomalies", "/app/clients", "/app/saada"]) {
    await page.goto(path); await page.waitForTimeout(1500);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    console.log("OVERFLOW", path, overflow);
    expect(overflow, `débordement horizontal sur ${path}`).toBeLessThanOrEqual(1);
  }
  await page.locator(".mobile-menu").click();
  await page.getByRole("link", { name: "Rapports" }).click();
  await expect(page.getByRole("heading", { name: "Rapports", exact: true })).toBeVisible();
  await page.screenshot({ path: `${evidenceDir}/mobile-rapports.png` });
});

test("clavier : connexion et navigation sans souris", async ({ page }) => {
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").focus();
  await page.keyboard.type("admin@residia.demo");
  await page.keyboard.press("Tab");
  const { credential } = await import("./saada-helpers");
  await page.keyboard.type(credential("DEMO_PASSWORD"));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();
  let reached = "";
  for (let i = 0; i < 40 && !reached; i++) {
    await page.keyboard.press("Tab");
    const t = await page.evaluate(() => (document.activeElement as HTMLElement | null)?.innerText || "");
    if (/Inspections terrain/.test(t)) reached = t;
  }
  expect(reached).toMatch(/Inspections terrain/);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/app\/inspections-terrain/);
});

test("service indisponible : erreur visible, pas d'écran blanc", async ({ page }) => {
  await login(page);
  await page.route(/\/api\/(hub\/)?reports/, route => route.abort("connectionrefused"));
  await page.goto("/app/reports");
  await page.waitForTimeout(3000);
  const text = (await page.locator("body").innerText()).replace(/\s+/g, " ");
  console.log("ERROR_UI", text.slice(0, 300));
  expect(text.length).toBeGreaterThan(50);
  await expect(page.getByRole("heading", { name: "Rapports", exact: true })).toBeVisible();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.screenshot({ path: `${evidenceDir}/api-indisponible.png` });
});
