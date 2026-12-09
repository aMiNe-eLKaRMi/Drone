import { test, expect } from "@playwright/test";
import { login as sharedLogin } from "./saada-helpers";
import type { Page } from "@playwright/test";

const photo = {
  name: "preuve-v2.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a6VIAAAAASUVORK5CYII=",
    "base64",
  ),
};
async function login(
  page: Page,
  role: "Administrateur" | "Client" | "Technicien",
) {
  // Seeded demo accounts; the first login per account uses the visible form,
  // later ones reuse its session (saada-helpers, RI-08).
  const email = { Administrateur: "admin@residia.demo", Client: "yasmine@residia.demo",
    Technicien: "amine@residia.demo" }[role];
  await sharedLogin(page, email);
}
async function logout(page: Page) {
  await page
    .getByRole("button", { name: "Se déconnecter", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Bienvenue chez vous." }),
  ).toBeVisible();
}
async function call(page: Page, path: string, body?: any, method = "POST") {
  const token = await page.evaluate(() =>
    sessionStorage.getItem("residia.session"),
  );
  const response = await page.request.fetch("/api" + path, {
    method: body === undefined ? "GET" : method,
    headers: { Authorization: "Bearer " + token },
    data: body,
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  return response.json();
}
const RUN_DAY_OFFSET = 10 + (Math.floor(Date.now() / 60_000) % 500);

async function decide(page: Page, reason?: string) {
  const dialog = page.getByRole("dialog");
  if (reason)
    await dialog.getByLabel("Motif visible par le client").fill(reason);
  await dialog
    .getByRole("button", { name: "Enregistrer la décision", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
}

// Retiré lors de la refonte du 08/12/2026 : notion de zone retirée de l’interface (§7).
test.skip("technicien : zone commune sans appartement affecté, soumission, validation et publication", async ({
  page,
}) => {
  await login(page, "Administrateur");
  const c = await call(page, "/catalog");
  const apartment = c.apartments.find((a: any) => a.reference === "A-101");
  const roof = c.zones.find(
    (z: any) => z.kind === "roof" && z.building_id === apartment.building_id,
  );
  const technician = c.users.find((u: any) => u.email === "amine@residia.demo");
  const title = "Inspection toiture navigateur V2 " + Date.now();
  const ins = await call(page, "/inspections", {
    title,
    building_id: apartment.building_id,
    zone_id: roof.id,
    target_type: "common",
    responsible_id: technician.id,
    apartment_ids: [apartment.id],
    scheduled_date: new Date().toLocaleDateString("en-CA"),
  });
  await logout(page);
  await login(page, "Technicien");
  await page.goto(`/app/inspections/${ins.id}`);
  await page
    .getByLabel("Observations de la visite", { exact: true })
    .fill("Joint endommagé sur l’acrotère de toiture, relevé manuellement.");
  await page
    .getByLabel("Conclusion", { exact: true })
    .fill("Une reprise ciblée est proposée et doit être validée.");
  await page
    .getByLabel("Réalisation", { exact: true })
    .selectOption("completed");
  await page
    .getByLabel("Date de réalisation")
    .fill(new Date().toLocaleDateString("en-CA"));
  await page
    .getByRole("button", { name: "Enregistrer la visite", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Proposer une anomalie", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Intitulé de l’anomalie")
    .fill("Joint toiture proposé V2");
  await dialog.getByLabel("Type de défaut").selectOption("humidity");
  await dialog
    .getByRole("textbox", { name: "Localisation", exact: true })
    .fill("Acrotère nord");
  await dialog
    .getByLabel("Description de l’observation")
    .fill("Le joint de la toiture commune présente un décollement visible.");
  await dialog
    .locator(".form-field")
    .filter({ has: page.locator("#field-title-recipient_apartment_ids") })
    .getByRole("checkbox", { name: "A1 · Bâtiment A · Jasmin · Les Jardins d’Anfa", exact: true })
    .check();
  await dialog
    .getByRole("button", { name: "Enregistrer", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await page.locator("input[type=file]").setInputFiles(photo);
  await expect(page.getByText("preuve-v2.png", { exact: true })).toBeVisible();
  await page
    .getByRole("button", { name: "Soumettre pour validation", exact: true })
    .click();
  await expect(page.getByText("À valider", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Publier le rapport", exact: true }),
  ).toHaveCount(0);
  await logout(page);
  await login(page, "Administrateur");
  await page.goto(`/app/inspections/${ins.id}`);
  await expect(
    page.getByRole("button", { name: "Publier le rapport", exact: true }),
  ).toBeDisabled();
  await page
    .getByRole("button", { name: "Valider l’inspection", exact: true })
    .click();
  await decide(page, "Observations vérifiées ; publication autorisée.");
  await page
    .getByRole("button", { name: "Publier le rapport", exact: true })
    .click();
  await expect(
    page.getByText("Publié aux clients", { exact: true }),
  ).toBeVisible();
  const anomaly = await call(page, `/inspections/${ins.id}`);
  expect(anomaly.anomalies[0].apartment_ids).toEqual([]);
  await logout(page);
  await login(page, "Client");
  await page.goto(`/app/inspections/${ins.id}`);
  await expect(
    page.getByRole("link", { name: "Joint toiture proposé V2", exact: false }),
  ).toBeVisible();
});

// Retiré lors de la refonte du 08/12/2026 : création d’intervention hors inspection retirée (410, §12) ; rendez-vous couverts par hub-workflow.spec.ts.
test.skip("rendez-vous confirmé, confidentialité d’une note et reprise client motivée", async ({
  page,
}) => {
  await login(page, "Administrateur");
  const c = await call(page, "/catalog");
  const apt = c.apartments.find((a: any) => a.reference === "A-101");
  const tech = c.users.find((u: any) => u.email === "amine@residia.demo");
  const work = await call(page, "/interventions", {
    title: "Réparation avec rendez-vous V2 " + Date.now(),
    building_id: apt.building_id,
    apartment_id: apt.id,
    technician_id: tech.id,
    scheduled_date: new Date().toLocaleDateString("en-CA"),
    description: "Contrôler et réparer la fuite du logement.",
  });
  await page.goto(`/app/interventions/${work.id}`);
  await page
    .getByRole("button", { name: "Mettre en attente", exact: true })
    .click();
  const waiting = page.getByRole("dialog");
  await waiting
    .getByLabel("Motif de l’attente", { exact: true })
    .selectOption("access");
  await waiting
    .getByLabel("Explication visible par le client")
    .fill("Votre accord est attendu pour organiser l’accès au logement.");
  await waiting
    .getByLabel("Responsable de la prochaine action")
    .selectOption(String(apt.owner_id));
  await waiting
    .getByLabel("Prochaine action attendue")
    .fill("Communiquer vos disponibilités pour l’accès.");
  await waiting
    .getByLabel("Suivi ou relance prévu le")
    .fill(
      new Date(Date.now() + (2 + RUN_DAY_OFFSET) * 86400000).toLocaleDateString("en-CA") +
        "T09:00",
    );
  await decide(page);
  await page
    .getByRole("button", { name: "Reprendre le traitement", exact: true })
    .click();
  await decide(page, "L’accès est organisé ; la planification peut reprendre.");
  await expect(
    page.getByRole("button", { name: "Reprendre le traitement", exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: "Proposer un créneau", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  // A different day per run: several runs on the same isolated database must
  // not collide with the appointments left by previous runs (the slot-conflict
  // check of the application is real and stays enforced).
  const day = new Date(Date.now() + (4 + RUN_DAY_OFFSET) * 86400000).toLocaleDateString("en-CA");
  await dialog.getByLabel("Début du créneau").fill(day + "T10:00");
  await dialog.getByLabel("Fin du créneau").fill(day + "T11:00");
  await dialog
    .getByLabel("Technicien", { exact: true })
    .selectOption(String(tech.id));
  await dialog
    .getByLabel("Instructions d’accès communiquées aux personnes autorisées")
    .fill("Sonner à l’interphone A-101.");
  await decide(page);
  await expect(
    page.getByText("Créneau proposé, non confirmé", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("Visibilité du message").selectOption("internal");
  await page
    .getByRole("textbox", { name: "Votre commentaire" })
    .fill("NOTE-INTERNE-NAVIGATEUR-V2");
  await page.getByRole("button", { name: "Envoyer", exact: true }).click();
  await expect(
    page.getByText("NOTE-INTERNE-NAVIGATEUR-V2", { exact: true }),
  ).toBeVisible();
  await page
    .getByLabel("Visibilité des nouveaux fichiers")
    .selectOption("internal");
  await page
    .locator("input[type=file]")
    .setInputFiles({ ...photo, name: "interne-v2.png" });
  await expect(page.getByText("interne-v2.png", { exact: true })).toBeVisible();
  await logout(page);
  await login(page, "Client");
  await page.goto(`/app/interventions/${work.id}`);
  await expect(
    page.getByText("NOTE-INTERNE-NAVIGATEUR-V2", { exact: true }),
  ).toHaveCount(0);
  await expect(page.getByText("interne-v2.png", { exact: true })).toHaveCount(
    0,
  );
  await page
    .getByRole("button", { name: "Confirmer ce rendez-vous", exact: true })
    .click();
  await decide(page);
  await expect(page.getByText("Confirmée", { exact: true })).toBeVisible();
  await logout(page);
  await login(page, "Administrateur");
  for (const status of ["in_progress", "completed", "closed"])
    await call(page, `/interventions/${work.id}/progress`, {
      status,
      completion_report:
        "Travaux réalisés et compte rendu contrôlé pour ce parcours.",
    });
  await logout(page);
  await login(page, "Client");
  await page.goto(`/app/interventions/${work.id}`);
  await page
    .getByRole("button", { name: "Le problème persiste", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByLabel("Motif visible par le client")
    .fill("Une fuite apparaît encore après la dernière intervention.");
  await page
    .getByRole("dialog")
    .locator("input[type=file]")
    .setInputFiles({ ...photo, name: "reprise-v2.png" });
  await decide(page);
  const reprise = page
    .locator(".related-list")
    .getByRole("link", { name: /REP-/ });
  await expect(reprise).toBeVisible();
  await reprise.click();
  await expect(
    page.getByRole("heading", { name: "Examen de la demande de reprise" }),
  ).toBeVisible();
  const url = page.url();
  await logout(page);
  await login(page, "Administrateur");
  await page.goto(url);
  await page
    .getByRole("button", { name: "Examiner la demande", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByLabel("Décision", { exact: true })
    .selectOption("rejected");
  await decide(
    page,
    "La visite complémentaire montre une trace sèche ; un nouveau contrôle est proposé si elle évolue.",
  );
  await expect(
    page
      .locator(".workflow-notice")
      .filter({ hasText: "La visite complémentaire montre une trace sèche" }),
  ).toBeVisible();
});

// Retiré lors de la refonte du 08/12/2026 : le menu client ne contient plus les signalements (§13).
test.skip("mobile : bien prérempli, validation sans perte et envoi unique avec photo", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page, "Client");
  await page.goto("/app/apartments");
  await page
    .locator(".entity-card")
    .filter({ has: page.getByRole("heading", { name: "A1", exact: true }) })
    .click();
  await page
    .getByRole("button", { name: "Signaler un problème", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Appartement concerné")).not.toHaveValue("");
  await dialog.getByRole("button", { name: "Continuer", exact: true }).click();
  const title = "Demande mobile V2 " + Date.now();
  await dialog.getByLabel("Quel problème rencontrez-vous ?").fill(title);
  await dialog
    .getByLabel("Catégorie", { exact: true })
    .selectOption("humidity");
  await dialog.getByRole("button", { name: "Continuer", exact: true }).click();
  await dialog.getByLabel("Décrivez le problème").fill("Court");
  await dialog.getByRole("button", { name: "Continuer", exact: true }).click();
  await expect(dialog.getByLabel("Décrivez le problème")).toHaveValue("Court");
  await dialog
    .getByLabel("Décrivez le problème")
    .fill("Une trace d’humidité récente apparaît autour de la fenêtre.");
  await dialog.locator("input[type=file]").setInputFiles(photo);
  await dialog.getByRole("button", { name: "Continuer", exact: true }).click();
  await expect(dialog.locator(".wizard-summary")).toContainText(title);
  await dialog
    .getByRole("button", { name: "Envoyer mon signalement", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
  await expect(page.getByText("preuve-v2.png", { exact: true })).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  const list = await call(page, `/tickets?q=${encodeURIComponent(title)}`);
  expect(list.total).toBe(1);
});
