import { test, expect, type APIRequestContext, type Page } from "@playwright/test";
import { login } from "./saada-helpers";

const OUT = process.env.EVIDENCE_DIR || "test-results";
const CLIENT_INSPECTION = Number(process.env.CLIENT_INSPECTION || 344); // L·A13 (Yasmine), e2e stack only

async function token(page: Page) {
  return (await page.evaluate(() => sessionStorage.getItem("residia.session")))!;
}
const H = (t: string) => ({ Authorization: `Bearer ${t}` });

/** Test data on the e2e stack: one validated inspection whose confirmed anomaly concerns a client's apartment. */
async function ensureClientCandidate(request: APIRequestContext, t: string) {
  const rows = await (await request.get("/api/hub/intervention-candidates", { headers: H(t) })).json();
  if (rows.some((c: { id: number; available: number; clients: unknown[] }) => c.id === CLIENT_INSPECTION && c.available > 0)) return;
  const d = await (await request.get(`/api/hub/inspections/${CLIENT_INSPECTION}`, { headers: H(t) })).json();
  for (const p of d.photos)
    expect((await request.post(`/api/hub/photos/${p.id}/decision`, { headers: H(t), data: p.apartment_id ? { decision: "defect", types: ["crack"] } : { decision: "no_defect", types: [] } })).ok()).toBe(true);
  expect((await request.post(`/api/hub/inspections/${CLIENT_INSPECTION}/validate`, { headers: H(t) })).ok()).toBe(true);
}

test("créer une intervention : choix d'une inspection, préremplissage, enregistrement, notifications, doublons", async ({ page, browser }) => {
  test.setTimeout(180_000);
  await login(page);
  const admin = await token(page);
  await ensureClientCandidate(page.request, admin);
  const candidates = await (await page.request.get("/api/hub/intervention-candidates", { headers: H(admin) })).json();
  const target = candidates.find((c: { id: number }) => c.id === CLIENT_INSPECTION);
  expect(target.clients.length).toBeGreaterThan(0);

  await page.goto("/app/interventions");
  await page.getByRole("button", { name: /Choisir une inspection/ }).click();
  const picker = page.getByRole("dialog", { name: "Choisir une inspection" });
  await expect(picker).toBeVisible();
  await expect(page).toHaveURL(/\/app\/interventions$/); // the form is not left
  const radios = picker.getByRole("radio");
  await expect(radios).toHaveCount(candidates.filter((c: { available: number }) => c.available > 0).length);
  // Only validated inspections with untreated confirmed anomalies are offered.
  for (const c of candidates.filter((x: { available: number }) => x.available > 0)) expect(["validated", "published"]).toContain(c.state);
  await picker.getByLabel("Bâtiment", { exact: true }).selectOption({ label: target.buildings[0].code });
  await picker.getByLabel("Appartement", { exact: true }).selectOption({ label: `${target.apartments[0].building_code} · ${target.apartments[0].code}` });
  await picker.getByLabel("Rechercher une inspection").fill(target.reference);
  await expect(radios).toHaveCount(1);
  await expect(picker.getByRole("button", { name: /Confirmer l’inspection/ })).toBeDisabled();
  await radios.first().check();
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${OUT}/choix_inspection.png` });
  await picker.getByRole("button", { name: /Confirmer l’inspection/ }).click();
  await expect(picker).toHaveCount(0);

  const wizard = page.getByRole("dialog", { name: /Créer une intervention/ });
  const scope = wizard.getByRole("definition");
  await expect(wizard.getByText(target.title, { exact: true }).first()).toBeVisible();
  await expect(scope.filter({ hasText: target.clients[0].name })).toHaveCount(1);
  await expect(scope.filter({ hasText: `${target.apartments[0].building_code}·${target.apartments[0].code}` })).toHaveCount(1);
  const anomalies = wizard.locator(".hx-pick input[type=checkbox]:not([disabled])");
  await expect(anomalies.first()).toBeChecked(); // untreated confirmed anomalies prefilled
  await page.waitForTimeout(400); // opening animation
  await page.screenshot({ path: `${OUT}/assistant_prerempli.png` });
  await wizard.getByRole("button", { name: /Continuer/ }).click();
  const techs = wizard.locator(".hx-pick-row input[type=checkbox]");
  await techs.nth(0).check();
  await techs.nth(1).check();
  const techNames = [await techs.nth(0).getAttribute("aria-label"), await techs.nth(1).getAttribute("aria-label")];
  await wizard.getByRole("button", { name: /Continuer/ }).click();
  const start = new Date(Date.now() + 5 * 86400000);
  start.setHours(10, 0, 0, 0);
  const local = `${start.getFullYear()}-${String(start.getMonth() + 1).padStart(2, "0")}-${String(start.getDate()).padStart(2, "0")}T10:00`;
  await wizard.getByLabel("Date et heure de début").fill(local);
  await wizard.getByLabel(/Instructions/).fill("Test e2e — reprise de fissure.");
  await wizard.getByRole("button", { name: /Continuer/ }).click();
  await expect(wizard.getByText(techNames.join(", "))).toBeVisible();
  await page.screenshot({ path: `${OUT}/assistant_verification.png` });
  const posted = page.waitForResponse((r) => r.url().endsWith("/api/hub/interventions") && r.request().method() === "POST");
  // Double click: one intervention only.
  await wizard.getByRole("button", { name: /Enregistrer et envoyer/ }).dblclick();
  const created = await (await posted).json();
  await expect(page).toHaveURL(new RegExp(`/app/interventions/${created.id}$`));
  await page.screenshot({ path: `${OUT}/intervention_creee.png`, fullPage: true });
  expect(created.clients_notified).toBe(target.clients.length);
  expect(created.technicians.map((t: { name: string }) => t.name).sort()).toEqual([...techNames].sort());

  // Database associations, through the API.
  const detail = await (await page.request.get(`/api/hub/interventions/${created.id}`, { headers: H(admin) })).json();
  expect(detail.inspection?.id ?? detail.inspection_id).toBe(CLIENT_INSPECTION);
  const all = await (await page.request.get("/api/hub/interventions", { headers: H(admin) })).json();
  expect(all.filter((iv: { inspection_id?: number; inspection?: { id: number } }) => (iv.inspection?.id ?? iv.inspection_id) === CLIENT_INSPECTION
    && !["cancelled"].includes((iv as { status: string }).status))).toHaveLength(1);
  // A second intervention on the same anomalies is refused; the inspection leaves the candidate list.
  const options = await (await page.request.get(`/api/hub/inspections/${CLIENT_INSPECTION}/intervention-options`, { headers: H(admin) })).json();
  const again = await page.request.post("/api/hub/interventions", { headers: H(admin), data: {
    inspection_id: CLIENT_INSPECTION, photo_ids: options.anomalies.map((a: { id: number }) => a.id),
    technician_ids: [options.technicians[0].id], start: start.toISOString(), duration_minutes: 60 } });
  expect(again.status()).toBe(409);
  expect((await (await page.request.get("/api/hub/intervention-candidates", { headers: H(admin) })).json())
    .find((c: { id: number }) => c.id === CLIENT_INSPECTION).available).toBe(0);

  // Notifications received by a technician and by the client, in their own interface.
  for (const [email, title] of [["amine@residia.demo", "Nouvelle intervention affectée"], ["yasmine@residia.demo", "Proposition de rendez-vous"]]) {
    const ctx = await browser.newContext();
    const p = await ctx.newPage();
    await login(p, email);
    const items = (await (await p.request.get("/api/hub/notifications", { headers: H(await token(p)) })).json()).items;
    expect(items.some((n: { title: string; link: string }) => n.title === title && n.link === `/app/interventions/${created.id}`)).toBe(true);
    await p.goto("/app/notifications");
    await expect(p.getByText(title).first()).toBeVisible();
    await p.screenshot({ path: `${OUT}/notification_${email.split("@")[0]}.png` });
    if (email.startsWith("amine")) {
      // Technicians and clients cannot choose inspections nor create interventions.
      expect((await p.request.get("/api/hub/intervention-candidates", { headers: H(await token(p)) })).status()).toBe(403);
      await p.goto("/app/interventions");
      await expect(p.getByRole("button", { name: /Choisir une inspection/ })).toHaveCount(0);
    }
    await ctx.close();
  }
  // Leave the anomaly available for the next run: cancel (never delete) the test intervention.
  const cancelled = await page.request.post(`/api/hub/interventions/${created.id}/status`, { headers: H(admin),
    data: { action: "cancel", reason: "Annulation du test automatisé", lock_version: detail.lock_version } });
  expect(cancelled.ok()).toBe(true);
});

test("créer une intervention depuis le détail d'une inspection validée", async ({ page }) => {
  await login(page);
  const admin = await token(page);
  const candidate = (await (await page.request.get("/api/hub/intervention-candidates", { headers: H(admin) })).json())
    .find((c: { available: number }) => c.available > 0);
  test.skip(!candidate, "aucune inspection validée avec anomalie disponible");
  await page.goto(`/app/inspections/${candidate.id}`);
  await page.getByRole("button", { name: /Créer une intervention/ }).first().click();
  const wizard = page.getByRole("dialog", { name: /Créer une intervention/ });
  await expect(wizard.getByRole("definition").first()).toHaveText(candidate.title);
  await expect(wizard.locator(".hx-pick input[type=checkbox]:checked")).not.toHaveCount(0);
  await page.screenshot({ path: `${OUT}/detail_creer_intervention.png` });
  await wizard.getByRole("button", { name: "Fermer" }).click();
  // A non-validated inspection cannot start an intervention.
  const pending = (await (await page.request.get("/api/hub/inspections?status=to_validate", { headers: H(admin) })).json()).items[0];
  if (pending) {
    await page.goto(`/app/inspections/${pending.id}`);
    await expect(page.getByRole("button", { name: /Créer une intervention/ }).first()).toBeDisabled();
  }
});
