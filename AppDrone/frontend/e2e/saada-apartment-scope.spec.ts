import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { login, simulatorRoot } from "./saada-helpers";

// Apartment selection plans only the selected units' own facade cells.
// Everything is driven from the browser like an operator; each plan shown in
// the UI is then checked against the executor's own plan.json (no flight).
const evidenceDir = "../docs/validation/appartement_cible_20261129";
fs.mkdirSync(evidenceDir, { recursive: true });
const REF = "SAADA-PREVIEW-42-";

async function planFor(page: Page, building: string | null, codes: string[], shot: string, buildingRefs: string[] = []) {
  await page.goto("/app/inspections");
  if (building) {
    await page.getByRole("radio", { name: /Appartements/ }).click();
    await page.locator(".saada-filters").getByLabel("Bâtiment").selectOption({ label: `Bâtiment ${building}` });
    for (const code of codes) {
      const row = page.locator(".saada-apartment-list label").filter({ has: page.locator("strong", { hasText: new RegExp(`^${code}$`) }) });
      await expect(row).toHaveCount(1);
      await row.locator("input").check();
    }
    const notice = page.getByTestId("apartment-scope-notice");
    await expect(notice).toContainText("Seules les surfaces extérieures de chaque logement choisi");
    await expect(notice).not.toContainText("toutes les vues de façade");
  } else {
    await page.getByRole("radio", { name: /Bâtiments/ }).click();
    for (const label of buildingRefs)
      await page.locator(".saada-target-list label").filter({ has: page.locator("strong", { hasText: new RegExp(`^${label}$`) }) }).locator("input").check();
  }
  const planned = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/api/saada/missions/plan"));
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  const missionId = (await (await planned).json()).mission_id as string;
  await expect(page.getByRole("button", { name: "Lancer l’inspection" })).toBeVisible({ timeout: 10 * 60_000 });
  const summary = page.locator(".saada-plan-summary");
  await summary.scrollIntoViewIfNeeded();
  await page.screenshot({ path: path.join(evidenceDir, shot), fullPage: false });
  const plan = JSON.parse(fs.readFileSync(path.join(simulatorRoot, "rosbags/app_missions", missionId, "plan.json"), "utf8"));
  const shown = Number(await summary.locator(".saada-plan-count strong").first().innerText());
  expect(shown).toBe(plan.waypoints.length);
  return { missionId, plan, summary };
}

const key = (w: any) => JSON.stringify([w.building_id, w.facade_id, w.floor_ref, Math.round(w.sample * 1e8)]);

test("deux logements du même étage, séparément puis ensemble, et rez-de-chaussée", async ({ page }) => {
  test.setTimeout(40 * 60_000);
  await login(page);
  const tree = await (await page.request.get("/api/saada/tree", { headers: { Authorization: `Bearer ${await page.evaluate(() => sessionStorage.getItem("residia.session"))}` } })).json();
  const c = tree.buildings.find((b: any) => b.code === "C");
  const ref = (code: string) => c.apartments.find((a: any) => a.code === code).reference;
  const results: Record<string, any> = {};
  for (const [name, codes] of [["C5", ["C5"]], ["C6", ["C6"]], ["C5+C6", ["C5", "C6"]], ["C1", ["C1"]]] as const) {
    const { missionId, plan, summary } = await planFor(page, "C", [...codes], `plan-${name}.png`);
    const scope = page.getByTestId("apartment-plan-scope");
    for (const code of codes) await expect(scope).toContainText(code);
    const refs = codes.map(ref);
    for (const w of plan.waypoints) {
      expect(refs).toContain(w.target_apartment_ref);
      expect(w.selected_apartment_refs).toEqual([w.target_apartment_ref]);
    }
    const keys = plan.waypoints.map(key);
    expect(new Set(keys).size).toBe(keys.length);   // no duplicate view
    results[name] = { missionId, keys, facades: [...new Set(plan.waypoints.map((w: any) => w.facade_id))],
      associations: plan.waypoints.map((w: any) => w.apartment_association), summary: (await summary.innerText()).replace(/\s+/g, " ").slice(0, 500) };
    console.log("PLAN", name, JSON.stringify({ missionId, points: keys.length, facades: results[name].facades, associations: results[name].associations }));
  }
  const c5 = new Set(results["C5"].keys), c6 = new Set(results["C6"].keys);
  expect([...c5].filter(k => c6.has(k))).toEqual([]);                    // disjoint surfaces
  expect(new Set(results["C5+C6"].keys)).toEqual(new Set([...c5, ...c6]));   // union, no extra floor view
  expect(results["C5"].facades.length).toBe(2);                           // corner unit: two facades
  expect(results["C6"].facades.length).toBe(2);
  expect(results["C1"].associations.every((a: string) => a === "to_confirm")).toBe(true);
  await expect(page.getByTestId("apartment-plan-scope")).toContainText("attribution à confirmer");
  fs.writeFileSync(path.join(evidenceDir, "plans_navigateur.json"), JSON.stringify(results, null, 2));
});

test("sélection bâtiment : couverture complète inchangée", async ({ page }) => {
  test.setTimeout(20 * 60_000);
  await login(page);
  const { missionId, plan } = await planFor(page, null, [], "plan-batiment-C.png", ["Bâtiment C"]);
  expect(plan.waypoints.length).toBe(84);
  expect(plan.apartment_targets).toBeUndefined();
  await expect(page.getByTestId("apartment-plan-scope")).toHaveCount(0);
  console.log("PLAN B03", missionId, plan.waypoints.length);
});

test("sélection résidence : mêmes 1 628 vues que la campagne terminée", async ({ page }) => {
  test.setTimeout(40 * 60_000);
  await login(page);
  await page.goto("/app/inspections");
  await page.getByRole("radio", { name: /Toute la résidence/ }).click();
  const planned = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/api/saada/missions/plan"));
  await page.getByRole("button", { name: "Calculer le plan", exact: true }).click();
  const missionId = (await (await planned).json()).mission_id as string;
  await expect(page.getByRole("button", { name: "Lancer l’inspection" })).toBeVisible({ timeout: 30 * 60_000 });
  await page.screenshot({ path: path.join(evidenceDir, "plan-residence.png") });
  const plan = JSON.parse(fs.readFileSync(path.join(simulatorRoot, "rosbags/app_missions", missionId, "plan.json"), "utf8"));
  const campaign = JSON.parse(fs.readFileSync(path.join(simulatorRoot, "rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json"), "utf8"));
  const keys = new Set(plan.waypoints.map((w: any) => JSON.stringify([w.building_id, w.facade_id, w.floor_ref, Math.round(w.sample * 1e8) / 1e8])));
  const done = new Set((campaign.completed as string[]).map(k => { const [b, f, l, s] = JSON.parse(k); return JSON.stringify([b, f, l, Math.round(s * 1e8) / 1e8]); }));
  console.log("PLAN RESIDENCE", missionId, plan.waypoints.length, "campaign", done.size, "unavailable", (plan.unavailable_views || []).length);
  expect(plan.apartment_targets).toBeUndefined();
  expect(plan.waypoints.length + (plan.unavailable_views || []).length).toBe(1628);
  expect([...keys].filter(k => !done.has(k))).toEqual([]);
});
