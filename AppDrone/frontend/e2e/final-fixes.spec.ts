import { test, expect } from "@playwright/test";
import type { Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { login, sessionToken } from "./saada-helpers";

// Corrections finales du 09/12/2026, sur la pile isolée 8081/8001 uniquement
// (aucune simulation). L'inspection 372 (INS-CF438240, 112 photos réelles
// de la pile de test) est validée de bout en bout par l'interface.
const EVIDENCE = process.env.EVIDENCE_DIR || "test-results/final-fixes";
mkdirSync(EVIDENCE, { recursive: true });
const INSPECTION = Number(process.env.FIX_INSPECTION || 372);
const shot = (page: Page, name: string, fullPage = false) => page.screenshot({ path: `${EVIDENCE}/${name}.png`, fullPage });

async function api(page: Page, path: string, method = "GET", data?: unknown) {
  const token = await sessionToken(page);
  const headers = { Authorization: `Bearer ${token}` };
  return method === "GET" ? page.request.get("/api" + path, { headers }) : page.request.post("/api" + path, { headers, data });
}
async function counts(page: Page) {
  return (await (await api(page, `/hub/inspections/${INSPECTION}`)).json()).counts as Record<string, number>;
}
const gallery = (page: Page, key: string) => page.locator(`section[data-gallery="${key}"]`);
const tools = (page: Page, key: string) => gallery(page, key).getByRole("group");

async function confirmDialog(page: Page) {
  const dialog = page.getByRole("dialog", { name: /validation groupée/ });
  await expect(dialog).toBeVisible();
  const text = await dialog.innerText();
  const changed = Number(/(\d+) photographie\(s\) seront modifiées/.exec(text)?.[1]);
  await dialog.getByRole("button", { name: /^Valider \d+ photographie/ }).click();
  await expect(dialog).toHaveCount(0);
  return changed;
}

test("Saada : espacements de l’inventaire et cartes ouvertes ; Inspections sans « Inspections réalisées »", async ({ page }) => {
  await login(page, "admin@residia.demo");
  for (const [w, h, pad] of [[1440, 900, 24], [390, 844, 16]] as const) {
    await page.setViewportSize({ width: w, height: h });
    await page.goto("/app/saada");
    const panel = page.locator(".saada-inventory-panel");
    await expect(panel.getByRole("heading", { name: "Bâtiments et appartements" })).toBeVisible();
    const style = await panel.evaluate((el) => getComputedStyle(el).padding);
    expect(style).toBe(`${pad}px`);
    const box = (await panel.boundingBox())!;
    const title = (await panel.locator(".saada-section-title").boundingBox())!;
    const grid = (await panel.locator(".saada-building-grid").boundingBox())!;
    expect(title.x - box.x).toBeGreaterThanOrEqual(pad);
    expect(title.y - box.y).toBeGreaterThanOrEqual(pad);
    expect(grid.y - (title.y + title.height)).toBeGreaterThanOrEqual(12);
    // Open two building cards: spacing kept, last card away from the bottom border.
    const cards = panel.locator(".saada-building-card");
    await cards.nth(0).locator("summary").click();
    await cards.nth(1).locator("summary").click();
    await expect(cards.nth(0)).toHaveAttribute("open", "");
    const gap = await panel.locator(".saada-building-grid").evaluate((el) => getComputedStyle(el).rowGap);
    expect(parseFloat(gap)).toBeGreaterThanOrEqual(12);
    const last = (await cards.last().boundingBox())!;
    const panelAfter = (await panel.boundingBox())!;
    expect(panelAfter.y + panelAfter.height - (last.y + last.height)).toBeGreaterThanOrEqual(pad - 1);
    await panel.scrollIntoViewIfNeeded();
    await panel.screenshot({ path: `${EVIDENCE}/saada_inventaire_${w}.png` });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/app/inspections");
  await expect(page.getByRole("heading", { name: /Lancer une inspection|Inspection/ }).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Inspections réalisées" })).toHaveCount(0);
  await expect(page.locator(".hx-card-grid, .hx-explorer")).toHaveCount(0);
  await shot(page, "inspections_sans_resultats", true);
  await page.goto("/app/inspections-terrain");
  await expect(page.locator(".hx-inspection-card, article").first()).toBeVisible();
  await expect(page.getByText(/\d+ inspections?/).first()).toBeVisible();
});

test("validation groupée, validation de l’inspection, rapport automatique et versions", async ({ page }) => {
  test.setTimeout(240_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "admin@residia.demo");
  await page.goto(`/app/inspections/${INSPECTION}`);
  const summary = page.getByTestId("validation-summary");
  await expect(summary).toBeVisible();
  const validateBtn = summary.getByRole("button", { name: /Valider l’inspection/ });
  const start = await counts(page);
  expect(start.validated).toBeLessThan(start.total);
  await expect(validateBtn).toBeDisabled();
  await expect(summary).toContainText(`${start.total - start.validated} photographie(s) restent à valider`);
  await shot(page, "detail_resume_avant");

  // 5-6. Individual selection, then all presumed anomalies.
  const defects = tools(page, "defect");
  await gallery(page, "defect").locator(".hx-photo input[type=checkbox]").first().check();
  await expect(defects).toContainText("1 sélectionnée");
  await defects.getByLabel(/Tout sélectionner/).check();
  const nDefect = (await gallery(page, "defect").locator(".hx-count").first().innerText()).trim();
  await expect(defects).toContainText(`${nDefect} sélectionnées`);
  await gallery(page, "defect").scrollIntoViewIfNeeded();
  await shot(page, "galerie_anomalies_selection");
  // 7. Grouped confirmation (types proposed for each photo are kept).
  await defects.getByRole("button", { name: /Confirmer la sélection/ }).click();
  await expect(page.getByRole("dialog")).toContainText("types proposés pour chaque photographie");
  await shot(page, "confirmation_groupee");
  await confirmDialog(page);
  await expect.poll(async () => (await counts(page)).confirmed_defects).toBeGreaterThanOrEqual(Number(nDefect) - 0);

  // 8-9. All normal photographs, including those on later pages (48 shown per page).
  const normals = tools(page, "no_defect");
  const nNormal = Number((await gallery(page, "no_defect").locator(".hx-count").first().innerText()).trim());
  await normals.getByLabel(/Tout sélectionner/).check();
  await expect(normals).toContainText(`${nNormal} sélectionnées`);
  expect(await gallery(page, "no_defect").locator(".hx-photo").count()).toBeLessThan(nNormal);
  await normals.getByRole("button", { name: /Désélectionner tout/ }).click();
  await expect(normals).toContainText("0 sélectionnée");
  await normals.getByRole("button", { name: /Confirmer toutes les photographies normales/ }).click();
  await confirmDialog(page);
  await expect.poll(async () => (await counts(page)).validated_no_defect).toBeGreaterThanOrEqual(nNormal);

  // Photos to examine: an explicit classification is mandatory.
  const review = tools(page, "to_review");
  const applyAll = review.getByRole("button", { name: /Appliquer à toutes/ });
  await expect(applyAll).toBeDisabled();
  await gallery(page, "to_review").locator(".hx-photo input[type=checkbox]").nth(0).check();
  await gallery(page, "to_review").locator(".hx-photo input[type=checkbox]").nth(1).check();
  await review.getByLabel("Classification à appliquer").selectOption("defect");
  await expect(review.getByRole("button", { name: /Confirmer la sélection/ })).toBeDisabled();
  await review.getByText("Fissure").click();
  await review.getByRole("button", { name: /Confirmer la sélection \(2\)/ }).click();
  await confirmDialog(page);
  await expect(page.locator(".hx-alert-error")).toHaveCount(0);
  await review.getByLabel("Classification à appliquer").selectOption("no_defect");
  await review.getByRole("button", { name: /Appliquer à toutes/ }).click();
  await confirmDialog(page);
  await expect.poll(async () => (await counts(page)).to_review).toBe(0);

  // 10. Normal → anomaly in the viewer; 11. anomaly → normal.
  const before = await counts(page);
  await gallery(page, "no_defect").locator(".hx-photo-open").first().click();
  let viewer = page.getByRole("dialog");
  const normalName = await viewer.getByRole("heading").first().innerText();
  await viewer.getByText("Fuite", { exact: true }).click();
  await viewer.getByRole("button", { name: /Déclarer une anomalie/ }).click();
  await expect(viewer.getByRole("heading").first()).not.toHaveText(normalName);
  await page.keyboard.press("Escape");
  await expect(gallery(page, "defect")).toContainText(normalName);
  await gallery(page, "defect").locator(".hx-photo-open").first().click();
  viewer = page.getByRole("dialog");
  const defectName = await viewer.getByRole("heading").first().innerText();
  await viewer.getByRole("button", { name: /Rejeter l’anomalie/ }).click();
  await expect(viewer.getByRole("heading").first()).not.toHaveText(defectName);
  await page.keyboard.press("Escape");
  await expect(gallery(page, "no_defect")).toContainText(defectName);
  // 12. Counters follow (UI and database).
  const after = await counts(page);
  expect(after.validated).toBe(after.total);
  expect(after.confirmed_defects).toBe(before.confirmed_defects);
  const confirmedAtValidation = async () => (await counts(page)).confirmed_defects;
  await expect(summary.locator("dd").first()).toHaveText(String(after.total));
  await expect(summary).toContainText("100 %");
  await shot(page, "detail_resume_complet");

  // 13-14. Validation enabled only now; a double click creates a single report.
  if (await validateBtn.isDisabled()) {
    // Replayed run: the decisions equal an earlier version exactly (already up to date).
    await expect(page.locator(".hx-hero")).toContainText(/Validée|Rapport publié/);
    await gallery(page, "no_defect").locator(".hx-photo-open").nth(1).click();
    viewer = page.getByRole("dialog");
    const extra = await viewer.getByRole("heading").first().innerText();
    await viewer.getByText("Décollement", { exact: true }).click();
    await viewer.getByRole("button", { name: /Déclarer une anomalie/ }).click();
    await expect(viewer.getByRole("heading").first()).not.toHaveText(extra);
    await page.keyboard.press("Escape");
  }
  await expect(validateBtn).toBeEnabled();
  await validateBtn.click();
  const dialog = page.getByRole("dialog", { name: /Valider définitivement/ });
  await shot(page, "confirmation_validation");
  await dialog.getByRole("button", { name: "Valider l’inspection" }).dblclick();
  await expect(dialog).toHaveCount(0);
  await expect(summary).toContainText("Validée par");
  await expect(page.locator(".hx-hero")).toContainText("Validée");
  await page.reload();
  const again = await (await api(page, `/hub/inspections/${INSPECTION}/validate`, "POST")).json();
  expect(again.created).toBe(false);
  const v1 = again.report.version;
  await shot(page, "detail_validee", true);

  // 15-17. Report generated, stored and listed once.
  await page.goto("/app/reports");
  const ref = (await (await api(page, `/hub/inspections/${INSPECTION}`)).json()).reference as string;
  const mine = page.locator("li.hx-report-card", { hasText: `${ref} · Version ${v1}` });
  await expect(mine).toHaveCount(1);
  await expect(mine).toContainText("Généré, non publié");
  await expect(mine).toContainText(String(await confirmedAtValidation()));
  const listing = await (await api(page, "/hub/reports")).json();
  expect(listing.filter((r: any) => r.inspection?.reference === ref && r.version === v1)).toHaveLength(1);
  await shot(page, "rapports_liste");
  // 18. Download and open.
  const [download] = await Promise.all([page.waitForEvent("download"), mine.getByRole("button", { name: /Télécharger le PDF/ }).click()]);
  await download.saveAs(`${EVIDENCE}/rapport_${ref}_V${v1}.pdf`);
  await mine.getByRole("button", { name: /Consulter/ }).click();
  await expect(page.getByRole("dialog", { name: "Rapport PDF" }).locator("iframe")).toHaveAttribute("src", /^blob:/);
  await page.getByRole("button", { name: "Fermer le rapport" }).click();
  await mine.getByRole("button", { name: /Publier/ }).click();
  await expect(mine).toContainText("Publié");

  // 20. Modify the validated inspection → « À actualiser » → regenerate V+1; V1 kept.
  await page.goto(`/app/inspections/${INSPECTION}`);
  await gallery(page, "no_defect").locator(".hx-photo-open").first().click();
  viewer = page.getByRole("dialog");
  const modifiedName = await viewer.getByRole("heading").first().innerText();
  await viewer.getByText("Corrosion", { exact: true }).click();
  await viewer.getByRole("button", { name: /Déclarer une anomalie/ }).click();
  await expect(viewer.getByRole("heading").first()).not.toHaveText(modifiedName);
  await page.keyboard.press("Escape");
  await expect(page.locator(".hx-hero")).toContainText("à actualiser", { ignoreCase: true });
  await page.goto("/app/reports");
  const outdated = page.locator("li.hx-report-card", { hasText: `${ref} · Version ${v1}` });
  await expect(outdated).toContainText("À actualiser");
  await outdated.getByRole("button", { name: /Régénérer/ }).click();
  const v2 = page.locator("li.hx-report-card", { hasText: `${ref} · Version ${v1 + 1}` });
  await expect(v2).toContainText("Généré, non publié");
  await expect(page.locator("li.hx-report-card", { hasText: `${ref} · Version ${v1}` }).first()).toBeVisible();
  const versions = (await (await api(page, "/hub/reports")).json()).filter((r: any) => r.inspection?.reference === ref).map((r: any) => r.version);
  expect(versions).toEqual(expect.arrayContaining([v1, v1 + 1]));
  await shot(page, "rapports_versions");
  const [d2] = await Promise.all([page.waitForEvent("download"), v2.getByRole("button", { name: /Télécharger le PDF/ }).click()]);
  await d2.saveAs(`${EVIDENCE}/rapport_${ref}_V${v1 + 1}.pdf`);
});

test("permissions : client et technicien n’accèdent ni aux rapports d’administration ni à la validation", async ({ page }) => {
  await login(page, "yasmine@residia.demo");
  expect((await api(page, "/hub/reports")).status()).toBe(403);
  expect((await api(page, `/hub/inspections/${INSPECTION}/validate`, "POST")).status()).toBe(403);
  expect((await api(page, `/hub/inspections/${INSPECTION}/photos/bulk`, "POST", { photo_ids: [1], decision: "no_defect" })).status()).toBe(403);
  await page.goto("/app/reports");
  await expect(page).toHaveURL(/\/app$/);
  await page.context().clearCookies();
  await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
  await login(page, "nora@residia.demo");
  expect((await api(page, "/hub/reports")).status()).toBe(403);
  expect((await api(page, `/hub/inspections/${INSPECTION}/validate`, "POST")).status()).toBe(403);
  await page.goto("/app/reports");
  await expect(page).toHaveURL(/\/app$/);
});
