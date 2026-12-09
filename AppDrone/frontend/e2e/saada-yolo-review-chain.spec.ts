import { expect, test, type Page } from "@playwright/test";
import { credential } from "./saada-helpers";

// Spec B (Phase 8): a REAL in-flight YOLO candidate goes through the human
// chain: client linked to the unit -> human review (status + touched unit)
// -> inspection validated and published -> client downloads the PDF ->
// intervention created. Nothing is confirmed without the administrator.
// Run on the isolated stack only (E2E_BASE_URL=http://localhost:8081), with
// CHAIN_ANOMALY_ID / CHAIN_INSPECTION_ID of an imported flight.
const anomalyId = Number(process.env.CHAIN_ANOMALY_ID);
const inspectionId = Number(process.env.CHAIN_INSPECTION_ID);
const unitRef = process.env.CHAIN_UNIT_REF || "SAADA-PREVIEW-42-B12-E03-A01";
const unitBuilding = unitRef.split("-").slice(0, 4).join("-");
const clientEmail = process.env.CHAIN_CLIENT_EMAIL || "salma@residia.demo";
const clientName = process.env.CHAIN_CLIENT_NAME || "Salma";

async function loginAs(page: Page, email: string) {
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();
}

async function linkClient(page: Page, on: boolean) {
  await page.goto(`/app/clients?q=${clientName}`);
  await page.getByText(new RegExp(clientName)).first().click();
  const panel = page.locator(".saada-client-apartment-list");
  const group = panel.locator("details").filter({ has: page.locator(`summary[title="${unitBuilding}"]`) });
  const box = group.locator("label").filter({ has: page.locator(`span[title="${unitRef}"]`) }).locator("input[type=checkbox]");
  if (!(await box.isVisible())) await group.locator("summary").click();
  if ((await box.isChecked()) !== on) await box.click();
  await expect.poll(async () => String(await box.isChecked()), { timeout: 15_000 }).toBe(String(on));
}

test("détection YOLO réelle → revue humaine → rapport publié → PDF client → intervention", async ({ page, browser }) => {
  test.skip(!anomalyId || !inspectionId, "CHAIN_ANOMALY_ID et CHAIN_INSPECTION_ID requis");
  test.setTimeout(180_000);
  await loginAs(page, "admin@residia.demo");
  const token = await page.evaluate(() => sessionStorage.getItem("residia.session") || "");
  const auth = { headers: { Authorization: `Bearer ${token}` } };
  const before = await (await page.request.get(`/api/anomalies/${anomalyId}`, auth)).json();
  // Imported as a candidate, never auto-confirmed nor auto-linked to a unit.
  expect(before.source).toBe("simulator_yolo");
  // Import provenance is kept whatever the later review: the flight only
  // proposed a presumed sector, it never attributed the defect to a unit.
  expect(before.source_metadata?.attribution).not.toBe("exclusive");
  if (before.status === "to_review") expect(before.apartment_ids).toEqual([]);

  await linkClient(page, true);

  // Human review of the detection (skipped when an earlier run already did
  // it: the anomaly is then locked by the inspection's validation, by design).
  await page.goto(`/app/anomalies/${anomalyId}`);
  if (before.status === "to_review") {
    await expect(page.getByText("Candidate non confirmée")).toBeVisible();
    await page.getByRole("button", { name: "Modifier", exact: true }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("État").selectOption("confirmed");
    const unitBox = (field: string) => dialog.locator(".form-field").filter({ has: page.locator(`#field-title-${field}`) })
      .getByRole("checkbox", { name: new RegExp(`^${process.env.CHAIN_UNIT_CODE || "L13"} · `) });
    await unitBox("apartment_ids").check();
    await unitBox("recipient_apartment_ids").check();
    await dialog.getByRole("button", { name: "Enregistrer les modifications" }).click();
  }
  await expect(page.getByText(/Rattachée par un administrateur à : .*\(décision humaine\)/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Détection YOLO — revue humaine effectuée" })).toBeVisible();
  const reviewed = await (await page.request.get(`/api/anomalies/${anomalyId}`, auth)).json();
  expect(reviewed.status).toBe("confirmed");
  expect(reviewed.apartment_ids).toHaveLength(1);

  // Inspection report: submit, validate, publish.
  await page.goto(`/app/inspections/${inspectionId}`);
  const title = (await (await page.request.get(`/api/inspections/${inspectionId}`, auth)).json()).title as string;
  // Review workflow driven by the UI state (draft -> submitted -> approved).
  const publish = page.getByRole("button", { name: "Publier le rapport", exact: true });
  const steps = ["Enregistrer la décision", "Valider l’inspection", "Soumettre pour validation"];
  for (let i = 0; i < 10 && !(await publish.isEnabled()); i++) {
    for (const step of steps) {
      const button = page.getByRole("button", { name: step, exact: true }).first();
      if (await button.isVisible() && await button.isEnabled()) { await button.click(); break; }
    }
    await page.waitForTimeout(1000);
  }
  await expect(publish).toBeEnabled();
  expect((await (await page.request.get(`/api/inspections/${inspectionId}`, auth)).json()).review_status).toBe("approved");
  await publish.click();
  await expect(page.getByText("Publié aux clients", { exact: true })).toBeVisible();
  await page.screenshot({ path: `test-results/evidence/finalisation_20261130/chaine-B-rapport-${inspectionId}.png`, fullPage: true });

  // The linked client downloads the PDF.
  const client = await browser.newPage();
  await loginAs(client, clientEmail);
  await client.goto("/app/reports");
  await client.getByRole("textbox", { name: "Rechercher dans cette liste" }).fill(title.slice(0, 60));
  await expect(client.getByRole("link", { name: title, exact: true })).toBeVisible();
  const download = client.waitForEvent("download");
  await client.getByRole("button", { name: "Télécharger le rapport PDF" }).first().click();
  const pdf = await download;
  expect(pdf.suggestedFilename()).toMatch(/\.pdf$/);
  await pdf.saveAs(`test-results/evidence/finalisation_20261130/chaine-B-rapport-${inspectionId}.pdf`);
  await client.close();

  // Intervention from the confirmed anomaly.
  await page.goto(`/app/anomalies/${anomalyId}`);
  await page.getByRole("button", { name: "Créer une intervention", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const interventions = await (await page.request.get(`/api/interventions?q=${encodeURIComponent(reviewed.title)}`, auth)).json();
  const items = interventions.items || interventions;
  expect(items.some((i: any) => i.anomaly_id === anomalyId)).toBe(true);
});
