import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidence = process.env.SAADA_EVIDENCE_DIR || "/tmp/saada-full-validation";
fs.mkdirSync(evidence, { recursive: true });

async function missionSnapshot(page: import("@playwright/test").Page, missionId: string) {
  return page.evaluate(async (id) => {
    const token = sessionStorage.getItem("residia.session");
    const response = await fetch(`/api/saada/missions/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    return { httpStatus: response.status, body: await response.json() };
  }, missionId);
}

test("Saada : une mission bâtiment depuis le navigateur avec retour vérifié", async ({ page }) => {
  test.setTimeout(90 * 60 * 1000);
  const password = process.env.E2E_ADMIN_PASSWORD;
  expect(password, "E2E_ADMIN_PASSWORD must be supplied from the local environment").toBeTruthy();

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible({ timeout: 30_000 });

  await page.goto("/app/inspections");
  const recoveryButton = page.getByRole("button", { name: "Vérifier l’arrêt et libérer le simulateur" });
  if (await recoveryButton.isVisible().catch(() => false)) {
    page.once("dialog", (dialog) => dialog.accept());
    await recoveryButton.click();
    await expect(recoveryButton).toBeHidden({ timeout: 30_000 });
  }

  await page.goto("/app/saada");
  await expect(page.getByRole("heading", { name: /Résidence Saada/ })).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "01-saada-residence.png"), fullPage: true });
  await page.goto("/app/anomalies");
  await expect(page.locator(".page-header").getByText("Détections et anomalies", { exact: true })).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "02-saada-anomalies.png"), fullPage: true });

  await page.goto("/app/inspections");
  await expect(page.getByText("Disponible", { exact: true })).toBeVisible({ timeout: 60_000 });
  const targetReference=process.env.BUILDING_TARGET || "SAADA-PREVIEW-42-B01";
  await page.getByRole("radio", { name: /Bâtiments/ }).click();
  // The list shows labels (« Bâtiment A »), not source references (30 Nov 2026).
  const tree = await page.evaluate(async () => {
    const token = sessionStorage.getItem("residia.session");
    return (await fetch("/api/saada/tree", { headers: token ? { Authorization: `Bearer ${token}` } : {} })).json();
  });
  const building = tree.buildings.find((b: any) => b.reference === targetReference);
  expect(building, `bâtiment ${targetReference} dans l’inventaire`).toBeTruthy();
  await page.locator(".saada-target").filter({ has: page.locator("strong", { hasText: new RegExp(`^${building.label || building.reference}$`) }) })
    .locator("input[type=checkbox]").check();
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  await expect(page.getByRole("button", { name: "Lancer l’inspection", exact: true }))
    .toBeVisible({ timeout: 15 * 60_000 });
  await expect(page.locator(".saada-launchbar")).toContainText("1 bâtiment(s) sélectionné(s)");
  await expect(page.getByRole("button", { name: "Lancer l’inspection", exact: true })).toBeEnabled({ timeout: 30_000 });
  const planText = await page.locator(".saada-launchbar").innerText();
  console.log(`BUILDING_TARGET=${targetReference} PLAN=${planText}`);
  await page.screenshot({ path: path.join(evidence, "03-saada-building-plan.png"), fullPage: true });

  const startResponse = page.waitForResponse((r) => r.request().method() === "POST" && /\/api\/saada\/missions\/[^/]+\/start$/.test(r.url()));
  await page.getByRole("button", { name: "Lancer l’inspection", exact: true }).click();
  const startHttp = await startResponse;
  expect([200, 202]).toContain(startHttp.status());
  const started = await startHttp.json();
  const missionId = started.mission_id;
  console.log(`BUILDING_MISSION_ID=${missionId}`);
  await page.locator(".saada-tech summary").click();
  await page.screenshot({ path: path.join(evidence, "04-saada-building-flight.png"), fullPage: true });

  await expect.poll(async () => {
    try {
      const {httpStatus,body} = await missionSnapshot(page,missionId);
      if (httpStatus!==200) return `http:${httpStatus}`;
      const status = body.status;
      if (["finished", "failed", "recovery_required"].includes(status)) return status;
      const live = body.executor?.flight;
      if (live?.return_result?.status || live?.phase) return `active:${live.phase || live.status}`;
      return status || "waiting";
    } catch { return "waiting"; }
  }, { timeout: 85 * 60_000, intervals: [3000, 5000, 10000] }).toMatch(/finished|failed|recovery_required/);

  const {httpStatus,body:final}=await missionSnapshot(page,missionId);
  expect(httpStatus).toBe(200);
  console.log(`BUILDING_FINAL=${JSON.stringify({mission_id:missionId,status:final.status,plan:final.plan_summary,executor:final.executor})}`);
  await page.goto("/app/inspections");
  await page.screenshot({ path: path.join(evidence, "05-saada-building-results.png"), fullPage: true });
  expect(final.mission_id).toBe(missionId);
  // 30 Nov 2026: same strictness as the apartment chain (spec A). An HTTP
  // 200 or a terminal state is never enough: the mission must be finished
  // and EVERY sortie must end on the H (< 0.5 m), disarmed.
  expect(final.status, "mission bâtiment terminée").toBe("finished");
  const runs = final.executor?.runs || [];
  expect(runs.length, "au moins une sortie").toBeGreaterThan(0);
  console.log(`BUILDING_SORTIES=${runs.length}`);
  for (const run of runs) {
    const rs = run.run_status || {};
    expect(rs.landing_result?.status, `${run.run_id} atterrissage`).toBe("landed_on_H");
    expect(Number(rs.landing_result?.horizontal_error_m), `${run.run_id} écart au H`).toBeLessThan(0.5);
    expect(rs.disarm_confirmed, `${run.run_id} désarmement`).toBe(true);
  }
});
