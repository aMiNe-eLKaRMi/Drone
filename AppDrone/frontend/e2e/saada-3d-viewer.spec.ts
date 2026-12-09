import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/saada_3d_viewer_20261113";
const missionId = process.env.SAADA_EXISTING_MISSION_ID || "7515bcec-a99b-4703-ac98-e1f17f720c8d";

test("Saada : modèle 3D, marqueurs et caméra indépendante sur grand et petit écran", async ({ page }) => {
  test.setTimeout(120_000);
  fs.mkdirSync(evidence, { recursive: true });
  const password = process.env.E2E_ADMIN_PASSWORD;
  expect(password, "E2E_ADMIN_PASSWORD doit être fourni localement").toBeTruthy();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();
  const historyResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/saada/missions") && response.request().method() === "GET");
  await page.goto("/app/saada");
  const historyData = await (await historyResponse).json();
  const historyIndex = historyData.findIndex((entry: any) => entry.mission_id === missionId);
  expect(historyIndex, `mission ${missionId} doit exister dans l’historique de test`).toBeGreaterThanOrEqual(0);

  const history = page.locator(".saada-history-row");
  const modelResponse = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname.endsWith("/assets/residence_saada_colored_web.glb") &&
      url.searchParams.get("v") === "20261114-parapet-enduit-flat-v2";
  });
  const missionResponse = page.waitForResponse((response) =>
    response.url().endsWith(`/api/saada/missions/${missionId}`) && response.request().method() === "GET");
  await history.nth(historyIndex).click();
  await missionResponse;

  const canvas = page.locator(".saada-view-canvas canvas");
  await expect(canvas).toBeVisible({ timeout: 60_000 });
  const model = await modelResponse;
  expect(model.status()).toBe(200);
  const bytes = fs.readFileSync(path.resolve(process.cwd(), "public/assets/residence_saada_colored_web.glb"));
  const jsonLength = bytes.readUInt32LE(12);
  const gltf = JSON.parse(bytes.subarray(20, 20 + jsonLength).toString("utf8").replace(/\0+$/, ""));
  expect(gltf.textures?.length, "le GLB doit conserver les textures couleur").toBeGreaterThan(0);
  expect(gltf.extensionsUsed).toContain("EXT_texture_webp");
  const parapetMaterials = (gltf.materials || []).filter((material: any) =>
    material.name?.includes("_parapet_flat"));
  expect(parapetMaterials.length, "les matériaux d’enduit du parapet doivent utiliser la correction web").toBeGreaterThan(0);
  expect(parapetMaterials.every((material: any) => !material.pbrMetallicRoughness?.baseColorTexture),
    "le matériau parapet ne doit plus échantillonner la zone noire de l’atlas").toBe(true);
  await expect(page.locator(".saada-model-loading")).toHaveCount(0);
  await expect(page.getByText("H · point de départ")).toBeVisible();
  await expect(page.locator(".saada-position-state")).toHaveText(/^Aucune mission en cours(?: · dernière position connue à .+)?$/);
  await expect(page.getByText("Vue initiale")).toBeVisible();
  await page.waitForTimeout(2500);
  await page.screenshot({ path: path.join(evidence, "saada-vue-3d-ordinateur.png"), fullPage: true });

  await page.reload();
  await expect(page.locator(".saada-view-canvas canvas")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("H · point de départ")).toBeVisible();
  await expect(page.locator(".saada-position-state")).toHaveText(/^Aucune mission en cours(?: · dernière position connue à .+)?$/);
  if (process.env.SAADA_EXPECT_NO_ACTIVE_MISSION === "1") {
    await expect(page.locator(".saada-position-state")).toHaveText("Aucune mission en cours");
    await expect(page.getByRole("button", { name: "Arrêter et revenir au H" })).toHaveCount(0);
    await expect(page.getByText("Vol non lancé", { exact: true })).toBeVisible();
  }
  await page.screenshot({ path: path.join(evidence, "saada-vue-3d-apres-actualisation.png"), fullPage: true });
  const refreshedMission = page.locator(".saada-tech");
  await expect(refreshedMission).toContainText(missionId);

  const box = await canvas.boundingBox();
  expect(box).toBeTruthy();
  const beforeRotate = await canvas.screenshot();
  await page.mouse.move(box!.x + box!.width * 0.48, box!.y + box!.height * 0.48);
  await page.mouse.down();
  await page.mouse.move(box!.x + box!.width * 0.65, box!.y + box!.height * 0.55, { steps: 5 });
  await page.mouse.up();
  await page.waitForTimeout(350);
  const afterRotate = await canvas.screenshot();
  expect(afterRotate.equals(beforeRotate), "la caméra doit répondre au glisser souris").toBe(false);

  await page.mouse.move(box!.x + box!.width / 2, box!.y + box!.height / 2);
  for (let i = 0; i < 7; i++) await page.mouse.wheel(0, -520);
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(evidence, "saada-vue-3d-zoom-rapproche.png"), fullPage: true });
  await page.getByRole("button", { name: "Vue initiale" }).click();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(canvas).toBeVisible();
  const mobileBox = await canvas.boundingBox();
  expect(mobileBox?.width).toBeGreaterThan(250);
  await page.screenshot({ path: path.join(evidence, "saada-vue-3d-mobile.png"), fullPage: true });
});
