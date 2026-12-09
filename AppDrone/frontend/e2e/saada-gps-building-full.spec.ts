import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidence = process.env.SAADA_EVIDENCE_DIR || "test-results/evidence/gps_chain_20261117";
const building = "SAADA-PREVIEW-42-B13";
fs.mkdirSync(evidence, { recursive: true });

async function snapshot(page: import("@playwright/test").Page, missionId: string) {
  return page.evaluate(async (id) => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { status: response.status, body: await response.json() };
  }, missionId);
}

test("Saada : inspecter toutes les façades accessibles d’un bâtiment", async ({ page }) => {
  test.setTimeout(150 * 60 * 1000);
  const password = process.env.E2E_ADMIN_PASSWORD;
  expect(password, "E2E_ADMIN_PASSWORD doit venir de l’environnement local").toBeTruthy();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });

  await page.goto("/app/inspections");
  await expect(page.getByText("Disponible", { exact: true })).toBeVisible({ timeout: 60_000 });
  const recoveryButton = page.getByRole("button", { name: "Vérifier l’arrêt et libérer le simulateur" });
  if (await recoveryButton.isVisible().catch(() => false)) {
    page.once("dialog", (dialog) => dialog.accept());
    await recoveryButton.click();
    await expect(recoveryButton).toBeHidden({ timeout: 30_000 });
  }

  await page.getByRole("radio", { name: /Bâtiments/ }).click();
  await page.locator(".saada-target").filter({ hasText: building }).locator("input").check();
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  const launch = page.getByRole("button", { name: "Lancer l’inspection", exact: true });
  await expect(launch).toBeEnabled({ timeout: 15 * 60_000 });
  await expect(page.locator(".saada-launchbar")).toContainText("1 bâtiment(s) sélectionné(s)");
  const points = Number(await page.locator(".saada-plan-count").first().locator("strong").innerText());
  const planText = await page.locator(".saada-plan-summary").innerText();
  expect(points).toBeGreaterThan(1);
  expect(planText).not.toContain("Essai court");
  console.log(`BUILDING_PLAN=${JSON.stringify({ building, points, summary: planText })}`);
  await page.screenshot({ path: path.join(evidence, "06-batiment-plan-complet.png"), fullPage: true });

  const startResponse = page.waitForResponse((r) => r.request().method() === "POST" && /\/api\/saada\/missions\/[^/]+\/start$/.test(r.url()));
  await launch.click();
  const response = await startResponse;
  expect([200, 202]).toContain(response.status());
  const missionId = (await response.json()).mission_id as string;
  console.log(`BUILDING_MISSION_ID=${missionId}`);

  let flightScreenshot = false;
  let final: any = null;
  const deadline = Date.now() + 140 * 60_000;
  while (Date.now() < deadline) {
    const current = await snapshot(page, missionId);
    expect(current.status).toBe(200);
    const body = current.body;
    const flight = body.executor?.flight || body.executor?.runs?.at(-1)?.flight;
    if (!flightScreenshot && flight?.armed === true && flight?.phase) {
      await page.screenshot({ path: path.join(evidence, "07-batiment-vol-actif.png"), fullPage: true });
      flightScreenshot = true;
    }
    if (["finished", "failed", "recovery_required"].includes(body.status)) { final = body; break; }
    await page.waitForTimeout(3000);
  }
  expect(final, "La mission bâtiment doit atteindre un état terminal").toBeTruthy();
  expect(final.status, `La mission bâtiment doit réussir et reprendre ses sorties: ${JSON.stringify(final.executor?.runs?.at(-1)?.mission_summary?.navigation_failure_reason || final.error || "sans détail")}`).toBe("finished");
  const runs = final.executor?.runs || [];
  const summaries = runs.map((run: any) => run.mission_summary || {});
  const compact = summaries.map((summary: any) => ({
    run_id: summary.run_id,
    planned: summary.inspection_waypoints_generated,
    photographed: summary.inspection_waypoints_completed,
    facades_planned: summary.facades_planned,
    facades_covered: summary.exterior_coverage?.photographed,
    landing: summary.landing_result,
  }));
  console.log(`BUILDING_RESULT=${JSON.stringify({ mission_id: missionId, status: final.status, points, runs: compact })}`);
  await page.goto("/app/inspections");
  await page.screenshot({ path: path.join(evidence, "08-batiment-resultats.png"), fullPage: true });
  expect(final.scope).toBe("buildings");
});
