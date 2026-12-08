import { test, expect } from "@playwright/test";
import { login as sharedLogin } from "./saada-helpers";
import type { Page } from "@playwright/test";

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

test("administrateur : toutes les pages et création/modification/suppression d’une résidence", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await login(page, "Administrateur");
  const pages: Record<string, string> = {
    clients: "Clients",
    technicians: "Techniciens",
    residences: "Résidences",
    buildings: "Bâtiments",
    reopens: "Demandes de reprise",
    "email-deliveries": "Envois email",
    apartments: "Appartements",
    purchases: "Achats & propriétaires",
    inspections: "Inspections Saada",
    tickets: "Signalements",
    interventions: "Interventions",
    reports: "Rapports",
    notifications: "Notifications",
    audit: "Journal d’activité",
    profil: "Mon profil",
  };
  for (const [path, title] of Object.entries(pages)) {
    await page.goto(`/app/${path}`);
    await expect(
      page.getByRole("heading", { name: title, exact: true }),
    ).toBeVisible();
    await expect(page.getByRole("status", { name: "" })).toHaveCount(0);
    await expect(page.locator(".error-state")).toHaveCount(0);
  }
  await page.goto("/app/residences");
  await page
    .getByRole("button", { name: "Nouvelle résidence", exact: true })
    .click();
  await page
    .getByLabel("Nom de la résidence")
    .fill("Résidence Vérification Navigateur");
  await page.getByLabel("Adresse complète").fill("12 rue du Test, Casablanca");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await page
    .getByRole("link", { name: /Résidence Vérification Navigateur/ })
    .click();
  await page.getByRole("button", { name: "Modifier", exact: true }).click();
  await page
    .getByLabel("Description", { exact: true })
    .fill("Résidence de vérification automatique du formulaire.");
  await page
    .getByRole("button", { name: "Enregistrer les modifications" })
    .click();
  await expect(
    page.getByText("Résidence de vérification automatique du formulaire.", {
      exact: true,
    }),
  ).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Supprimer cet élément" }).click();
  await expect(
    page.getByRole("heading", { name: "Résidences", exact: true }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});

// Retiré lors de la refonte du 08/12/2026 : les interventions ne se créent plus depuis un signalement mais depuis une inspection validée (§12) ; couvert par hub-workflow.spec.ts.
test.skip("achat → activation → signalement avec photo → intervention → clôture", async ({
  page,
}) => {
  const stamp = Date.now();
  const email = `navigateur-${stamp}@example.com`;
  const password = "MotDePasseNavigateur2026!";
  const title = `Fuite vérification navigateur ${stamp}`;
  await login(page, "Administrateur");
  await page.goto("/app/purchases");
  await page
    .getByRole("button", { name: "Enregistrer un achat", exact: true })
    .click();
  await page
    .getByLabel("Appartement", { exact: false })
    .first()
    .selectOption({ label: "D1 · Bâtiment D · Cèdre · Le Clos des Oliviers" });
  await page.getByLabel("Email du client", { exact: true }).fill(email);
  await page.getByLabel("Nom du nouveau client").fill("Client Navigateur");
  await page.getByLabel("Référence de l’acte").fill(`UI-${stamp}`);
  await page
    .getByRole("checkbox", { name: /Confirmer un transfert de propriété/ })
    .check();
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  const link = await page
    .getByRole("textbox", { name: "Lien d’activation" })
    .inputValue();
  await page.getByRole("button", { name: "Terminer", exact: true }).click();
  await logout(page);
  await page.goto(link);
  await page.getByLabel("Votre nouveau mot de passe").fill(password);
  await page.getByLabel("Confirmer le mot de passe").fill(password);
  await page
    .getByRole("button", { name: "Enregistrer mon mot de passe" })
    .click();
  await page.getByRole("link", { name: "Aller à la connexion" }).click();
  await page.getByLabel("Adresse email").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: /Bonjour, Client/ }),
  ).toBeVisible();
  await page.goto("/app/apartments");
  await expect(
    page.getByRole("heading", { name: "D1", exact: true }),
  ).toBeVisible();
  await page.goto("/app/tickets");
  await page
    .getByRole("button", { name: "Signaler un problème", exact: true })
    .first()
    .click();
  await page
    .getByLabel("Appartement concerné")
    .selectOption({ label: "D1 · Bâtiment D · Cèdre · Le Clos des Oliviers" });
  await page.getByRole("button", { name: "Continuer", exact: true }).click();
  await page.getByLabel("Quel problème rencontrez-vous ?").fill(title);
  await page.getByLabel("Catégorie").selectOption("humidity");
  await page.getByRole("button", { name: "Continuer", exact: true }).click();
  await page
    .getByLabel("Décrivez le problème")
    .fill(
      "Une fuite est apparue dans la cuisine. Merci de vérifier le raccord.",
    );
  await page.getByRole("button", { name: "Continuer", exact: true }).click();
  await page
    .getByRole("button", { name: "Envoyer mon signalement", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
  const ticketPath = new URL(page.url()).pathname;
  await page.locator("input[type=file]").setInputFiles({
    name: "verification.png",
    mimeType: "image/png",
    buffer: Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a6VIAAAAASUVORK5CYII=",
      "base64",
    ),
  });
  await expect(
    page.getByText("verification.png", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("textbox", { name: "Votre commentaire" })
    .fill("Je serai disponible demain après-midi.");
  await page.getByRole("button", { name: "Envoyer", exact: true }).click();
  await expect(
    page.getByText("Je serai disponible demain après-midi.", { exact: true }),
  ).toBeVisible();
  await logout(page);
  await login(page, "Administrateur");
  await page.goto(ticketPath);
  await page
    .getByRole("button", { name: "Créer une intervention", exact: true })
    .click();
  await page
    .getByLabel("Technicien affecté")
    .selectOption({ label: "Amine Idrissi · Plomberie et étanchéité" });
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page).toHaveURL(/\/app\/interventions\/\d+$/);
  const interventionPath = new URL(page.url()).pathname;
  await logout(page);
  await login(page, "Technicien");
  await page.goto(interventionPath);
  await page.getByLabel("État de l’intervention").selectOption("in_progress");
  await page.getByRole("button", { name: "Enregistrer l’avancement" }).click();
  await expect(page.getByLabel("État de l’intervention")).toHaveValue(
    "in_progress",
  );
  await page
    .getByLabel("Compte rendu", { exact: true })
    .fill(
      "Raccord remplacé. Test d’étanchéité réalisé avec succès et zone remise en état.",
    );
  await page.getByLabel("État de l’intervention").selectOption("completed");
  await page.getByRole("button", { name: "Soumettre pour validation" }).click();
  await expect(
    page.getByRole("heading", { name: "Compte rendu d’intervention" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Valider la clôture" }),
  ).toHaveCount(0);
  await logout(page);
  await login(page, "Administrateur");
  await page.goto(interventionPath);
  await page.getByLabel("État de l’intervention").selectOption("closed");
  await page
    .getByRole("button", { name: "Valider la clôture", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Compte rendu d’intervention" }),
  ).toBeVisible();
  await page.goto(ticketPath);
  await expect(page.getByLabel("État du signalement")).toHaveValue(
    "in_progress",
  );
  await page
    .getByRole("button", {
      name: "Demander la confirmation du client",
      exact: true,
    })
    .click();
  await page
    .getByLabel("Motif visible par le client")
    .fill("Compte rendu contrôlé ; merci de confirmer le résultat.");
  await page
    .getByRole("button", { name: "Enregistrer la décision", exact: true })
    .click();
  await expect(
    page.getByText("Résolution à confirmer", { exact: true }),
  ).toBeVisible();
});

test("client : biens privés, rapport PDF, filtres et navigation mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page, "Client");
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "Ouvrir le menu" }).click();
  await page.getByRole("link", { name: "Mes biens", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Mes biens", exact: true }),
  ).toBeVisible();
  // Property cards: only the client's own units (refonte 08/12/2026).
  await expect(page.getByRole("heading", { name: /Appartement A01$/ }).first()).toBeVisible();
  // Inspections: explorer filtered through the URL, cards open the detail.
  await page.goto("/app/inspections?q=" + encodeURIComponent("Contrôle d’étanchéité"));
  await expect(
    page.getByRole("heading", { name: "Contrôle d’étanchéité des façades", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Diagnostic humidité · Appartement A-202", exact: true }),
  ).toHaveCount(0);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByRole("heading", { name: "Contrôle d’étanchéité des façades", exact: true }).click();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Télécharger" }).first().click();
  const downloaded = await downloadPromise;
  expect(downloaded.suggestedFilename()).toMatch(/\.pdf$/);
  // Isolation over every page, not only the filtered view.
  const token = await page.evaluate(() => sessionStorage.getItem("residia.session"));
  const all = await (await page.request.get("/api/inspections?page_size=100", { headers: { Authorization: `Bearer ${token}` } })).json();
  expect(all.total).toBeLessThanOrEqual(100);
  expect(all.items.map((i: any) => i.title)).not.toContain("Diagnostic humidité · Appartement A-202");
  expect(all.items.map((i: any) => i.title)).toContain("Contrôle d’étanchéité des façades");
});

// Retiré lors de la refonte du 08/12/2026 : le bouton « Planifier une inspection » et le formulaire manuel ont été retirés (§5) ; publication couverte par hub-workflow.spec.ts.
test.skip("inspection manuelle avec anomalie et publication du PDF au client concerné", async ({
  page,
}) => {
  const stamp = Date.now();
  const title = `Inspection navigateur ${stamp}`;
  const today = new Date().toLocaleDateString("en-CA");
  await login(page, "Administrateur");
  await page.goto("/app/inspections-terrain");
  await page
    .getByRole("button", { name: "Planifier une inspection", exact: true })
    .click();
  await page.getByLabel("Intitulé de l’inspection").fill(title);
  await page
    .getByRole("combobox", { name: "Bâtiment", exact: true })
    .selectOption({ label: "Les Jardins d’Anfa — Bâtiment A · Jasmin" });
  await page.getByLabel("Type de zone").selectOption("facade");
  await page.getByLabel("Zone physique réutilisable").selectOption({label:"Façade principale · Bâtiment A · Jasmin"});
  await page
    .getByRole("checkbox", { name: "A1 · Bâtiment A · Jasmin · Les Jardins d’Anfa", exact: true })
    .check();
  await page.getByLabel("État de l’inspection").selectOption("completed");
  await page.getByLabel("Date de réalisation").fill(today);
  await page
    .getByLabel("Observations de la visite")
    .fill("Visite visuelle manuelle et contrôle des joints de façade.");
  await page
    .getByLabel("Conclusion", { exact: true })
    .fill("Prévoir une reprise localisée des joints et une visite de suivi.");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: title, exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Ajouter une anomalie", exact: true })
    .click();
  await page
    .getByLabel("Intitulé de l’anomalie")
    .fill(`Joint à reprendre ${stamp}`);
  await page.getByLabel("Type de défaut").selectOption("humidity");
  await page.getByLabel("Localisation").fill("Façade nord, balcon A-101");
  await page
    .locator(".form-field")
    .filter({ has: page.locator("#field-title-apartment_ids") })
    .getByRole("checkbox", { name: "A1 · Bâtiment A · Jasmin · Les Jardins d’Anfa", exact: true })
    .check();
  await page
    .locator(".form-field")
    .filter({ has: page.locator("#field-title-recipient_apartment_ids") })
    .getByRole("checkbox", { name: "A1 · Bâtiment A · Jasmin · Les Jardins d’Anfa", exact: true })
    .check();
  await page
    .getByLabel("Description de l’observation")
    .fill("Joint dégradé et traces d’humidité observées manuellement.");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(
    page.getByRole("link", { name: new RegExp(`Joint à reprendre ${stamp}`) }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Soumettre pour validation", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Valider l’inspection", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Enregistrer la décision", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Publier le rapport", exact: true })
    .click();
  await expect(
    page.getByText("Publié aux clients", { exact: true }),
  ).toBeVisible();
  await logout(page);
  await login(page, "Client");
  await page.goto("/app/reports");
  await page
    .getByRole("textbox", { name: "Rechercher dans cette liste" })
    .fill(title);
  await expect(
    page.getByRole("link", { name: title, exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Télécharger le rapport PDF" }),
  ).toHaveCount(1);
  const downloadPromise = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Télécharger le rapport PDF" })
    .click();
  expect((await downloadPromise).suggestedFilename()).toMatch(/\.pdf$/);
});
