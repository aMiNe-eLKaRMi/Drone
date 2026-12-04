// ISS-34 — regression test for the Saada 3D model.
// It must FAIL when the model does not really render: CSP violation, WASM
// decoder blocked, textures refused, load error message, blank canvas, or
// missing building labels. An HTTP 200 on the GLB is not enough.
import { test, expect, type Page, type Locator } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { login } from "./saada-helpers";
import { colourStats, differentPixels } from "./png";

const evidence = process.env.SAADA_3D_EVIDENCE_DIR || "test-results/saada-3d-model";
const EXPECTED_BUILDINGS = 16;
const viewports = [
  { name: "ordinateur-1920", width: 1920, height: 1080 },
  { name: "portable-1366", width: 1366, height: 768 },
  { name: "tablette-768", width: 768, height: 1024 },
  { name: "mobile-390", width: 390, height: 844 },
];

function watchErrors(page: Page) {
  const blocking: string[] = [];
  page.on("pageerror", (error) => blocking.push(`pageerror: ${error.message}`));
  page.on("console", (message) => {
    const text = message.text();
    if (/Content Security Policy|Couldn't load texture|Saada 3D model load failed|WebGL context lost/i.test(text))
      blocking.push(`console.${message.type()}: ${text}`);
  });
  page.on("response", (response) => {
    if (/\.(glb|gltf|wasm|webp|png|jpg|js|css)(\?|$)/.test(response.url()) && response.status() >= 400)
      blocking.push(`HTTP ${response.status()} ${response.url()}`);
  });
  page.on("requestfailed", (request) => {
    if (!/\/api\/.*(stream|events)/.test(request.url()))
      blocking.push(`requestfailed: ${request.url()} ${request.failure()?.errorText}`);
  });
  return blocking;
}

async function expectRenderedModel(host: Locator, blocking: string[]) {
  await expect(host, "le modèle 3D doit finir de charger").toHaveAttribute("data-model-state", /^(loaded|error)$/, { timeout: 90_000 });
  expect(blocking, "aucune erreur bloquante (CSP, WASM, textures, HTTP)").toEqual([]);
  await expect(host).toHaveAttribute("data-model-state", "loaded");
  await expect(host.getByText("Le modèle 3D n’a pas pu être chargé.")).toHaveCount(0);
  await expect(host.locator(".saada-model-loading")).toHaveCount(0);
  expect(Number(await host.getAttribute("data-meshes")), "maillages du GLB dans la scène").toBeGreaterThan(50);
  expect(Number(await host.getAttribute("data-textured-materials")), "matériaux texturés réellement décodés").toBeGreaterThan(10);
  await expect(host, "une étiquette par bâtiment A…P").toHaveAttribute("data-building-labels", String(EXPECTED_BUILDINGS));
  expect(Number(await host.getAttribute("data-frames-rendered"))).toBeGreaterThan(0);
  const canvas = host.locator("canvas");
  await expect(canvas).toBeVisible();
  const stats = colourStats(await canvas.screenshot());
  // Calibrated on 30 Nov 2026 at 1920/1366/768/390 px wide. Model blocked by
  // the CSP (grid + H only): 94–101 colours, modelShare 0.004–0.011.
  // Rendered residence: 205–223 colours, modelShare 0.12–0.34.
  expect(stats.modelShare, "part de l’image occupée par la résidence (sol, façades, fenêtres)").toBeGreaterThan(0.05);
  expect(stats.colours, "diversité des couleurs (textures)").toBeGreaterThan(150);
  return stats;
}

test.describe.configure({ mode: "serial" });

test("Saada 3D : la résidence se charge et se rend réellement (inventaire, 4 résolutions)", async ({ page }) => {
  test.setTimeout(300_000);
  fs.mkdirSync(evidence, { recursive: true });
  const blocking = watchErrors(page);
  await login(page);
  await page.goto("/app/saada");
  const host = page.locator(".saada-view-canvas");
  const first = await expectRenderedModel(host, blocking);
  const metrics: Record<string, unknown> = { first };
  await page.screenshot({ path: path.join(evidence, "inventaire-initial.png"), fullPage: true });

  const canvas = host.locator("canvas");
  const shot = () => canvas.screenshot();
  // Rotation (buttons and mouse), zoom (buttons and wheel), keyboard pan, reset.
  let before = await shot();
  await page.getByRole("button", { name: "Tourner à droite" }).click();
  await page.waitForTimeout(400);
  metrics.rotateButton = differentPixels(before, await shot());
  expect(metrics.rotateButton, "le bouton de rotation doit changer la vue").toBeGreaterThan(0.02);

  before = await shot();
  const box = (await canvas.boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.45, box.y + box.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.65, box.y + box.height * 0.55, { steps: 6 });
  await page.mouse.up();
  await page.waitForTimeout(500);
  metrics.rotateMouse = differentPixels(before, await shot());
  expect(metrics.rotateMouse, "le glisser souris doit tourner la vue").toBeGreaterThan(0.02);

  before = await shot();
  await page.getByRole("button", { name: "Zoomer", exact: true }).click();
  await page.getByRole("button", { name: "Zoomer", exact: true }).click();
  await page.waitForTimeout(400);
  metrics.zoomButton = differentPixels(before, await shot());
  expect(metrics.zoomButton).toBeGreaterThan(0.02);
  const zoomed = colourStats(await shot());
  expect(zoomed.modelShare, "après zoom, la résidence occupe davantage l’image").toBeGreaterThan(first.modelShare);

  before = await shot();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  for (let i = 0; i < 3; i++) await page.mouse.wheel(0, 520);
  await page.waitForTimeout(500);
  metrics.zoomWheel = differentPixels(before, await shot());
  expect(metrics.zoomWheel).toBeGreaterThan(0.02);

  before = await shot();
  await host.focus();
  for (let i = 0; i < 4; i++) await page.keyboard.press("ArrowLeft");
  await page.waitForTimeout(500);
  metrics.keyboardPan = differentPixels(before, await shot());
  expect(metrics.keyboardPan, "les flèches doivent déplacer la caméra").toBeGreaterThan(0.02);
  await page.screenshot({ path: path.join(evidence, "inventaire-apres-interactions.png"), fullPage: true });

  await page.getByRole("button", { name: "Vue initiale" }).click();
  await page.waitForTimeout(600);
  await page.screenshot({ path: path.join(evidence, "inventaire-vue-initiale.png"), fullPage: true });

  for (const viewport of viewports) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.reload();
    const stats = await expectRenderedModel(host, blocking);
    const canvasBox = (await canvas.boundingBox())!;
    expect(canvasBox.width, `${viewport.name} : largeur utile de la vue`).toBeGreaterThan(Math.min(300, viewport.width - 60));
    expect(canvasBox.x + canvasBox.width, `${viewport.name} : la vue ne déborde pas`).toBeLessThanOrEqual(viewport.width + 1);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, `${viewport.name} : pas de défilement horizontal`).toBeLessThanOrEqual(1);
    metrics[viewport.name] = stats;
    await canvas.scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(evidence, `inventaire-${viewport.name}.png`) });
  }
  fs.writeFileSync(path.join(evidence, "metrics-inventaire.json"), JSON.stringify(metrics, null, 2));
});

test("Saada 3D : page Inspections, mission ouverte, sélection mise en évidence et drone", async ({ page }) => {
  test.setTimeout(240_000);
  fs.mkdirSync(evidence, { recursive: true });
  const blocking = watchErrors(page);
  await login(page);
  const historyResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/saada/missions") && response.request().method() === "GET");
  await page.goto("/app/inspections");
  const history: any[] = await (await historyResponse).json();
  const index = history.findIndex((entry) => entry.scope !== "residence" && entry.target_references?.length);
  expect(index, "l’historique doit contenir une mission ciblée (bâtiments ou logements)").toBeGreaterThanOrEqual(0);
  const target = history[index];
  await page.locator(`.saada-history-row[data-mission-id="${target.mission_id}"]`).click();
  const host = page.locator(".saada-view-canvas");
  await host.scrollIntoViewIfNeeded();
  await expectRenderedModel(host, blocking);
  const expectedHighlights = new Set(target.target_references.map((r: string) => r.replace(/-(E\d{2}|FAC\d+|TOIT).*$/, ""))).size;
  await expect(host, "les bâtiments ciblés sont mis en évidence").toHaveAttribute("data-highlighted-buildings", String(expectedHighlights));
  await expect(page.locator(".saada-viewer-legend")).toContainText(`▶ = sélection (${expectedHighlights})`);
  // Drone marker and legend must agree: a known position is drawn, an unknown one is not.
  const legend = await page.locator(".saada-viewer-legend").innerText();
  const droneKnown = /Drone · (position réelle|dernière position connue)/.test(legend);
  expect(await host.getAttribute("data-drone-visible") === "true", "marqueur du drone cohérent avec la légende").toBe(droneKnown);
  await page.screenshot({ path: path.join(evidence, "inspections-mission-ciblee.png"), fullPage: true });

  await page.reload();
  await page.locator(`.saada-history-row[data-mission-id="${target.mission_id}"]`).click();
  await host.scrollIntoViewIfNeeded();
  await expectRenderedModel(host, blocking);
  await page.screenshot({ path: path.join(evidence, "inspections-apres-actualisation.png"), fullPage: true });
  fs.writeFileSync(path.join(evidence, "inspections-mission.json"), JSON.stringify({ mission_id: target.mission_id, scope: target.scope, expectedHighlights, droneKnown }, null, 2));
});
