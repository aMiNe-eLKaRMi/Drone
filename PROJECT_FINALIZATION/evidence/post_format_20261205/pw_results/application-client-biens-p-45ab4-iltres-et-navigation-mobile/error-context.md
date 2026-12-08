# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: application.spec.ts >> client : biens privés, rapport PDF, filtres et navigation mobile
- Location: e2e/application.spec.ts:245:1

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByRole('heading', { name: 'A1', exact: true })
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" getByRole('heading', { name: 'A1', exact: true }) with timeout 5000ms
  - waiting for getByRole('heading', { name: 'A1', exact: true })

```

```yaml
- complementary:
  - link "résidia.":
    - /url: /app
    - img
    - text: résidia.
  - button "Fermer le menu":
    - img
  - img
  - text: Résidia Immobilier Client
  - img
  - navigation:
    - link "Tableau de bord":
      - /url: /app
      - img
      - text: Tableau de bord
    - text: SUIVI DE MON LOGEMENT
    - link "Mes biens":
      - /url: /app/apartments
      - img
      - text: Mes biens
    - link "Inspections":
      - /url: /app/inspections
      - img
      - text: Inspections
    - link "Rapports":
      - /url: /app/reports
      - img
      - text: Rapports
    - text: MES DEMANDES
    - link "Mes signalements":
      - /url: /app/tickets
      - img
      - text: Mes signalements
    - link "Interventions":
      - /url: /app/interventions
      - img
      - text: Interventions
    - link "Demandes de reprise":
      - /url: /app/reopens
      - img
      - text: Demandes de reprise
    - text: MON ESPACE
    - link "Mon profil":
      - /url: /app/profil
      - img
      - text: Mon profil
  - img
  - paragraph:
    - text: Un patrimoine suivi.
    - strong: Une confiance durable.
  - text: À vos côtés, chaque jour.
  - button "YE Yasmine El Amrani Client":
    - text: YE
    - strong: Yasmine El Amrani
    - text: Client
    - img
  - button "Se déconnecter":
    - img
    - text: Se déconnecter
- banner:
  - button "Ouvrir le menu":
    - img
  - strong: Appartements
  - link "1 notifications non lues":
    - /url: /app/notifications
    - img
  - link "YE":
    - /url: /app/profil
- main:
  - text: PATRIMOINE
  - heading "Mes biens" [level=1]
  - paragraph: Tous les détails de vos biens, au même endroit.
  - strong: "0"
  - text: bien(s)
  - img
  - textbox "Rechercher dans cette liste":
    - /placeholder: Rechercher…
    - text: A1
  - button "Vue en cartes" [pressed]:
    - img
  - button "Vue en liste":
    - img
  - img
  - heading "Aucun résultat pour ces critères" [level=3]
  - paragraph: Essayez une autre recherche ou un autre état.
  - text: 0 sur 0 résultat
  - button "Page précédente" [disabled]:
    - img
  - text: Page 1 sur 1
  - button "Page suivante" [disabled]:
    - img
- contentinfo: © 2026 Résidia Votre patrimoine, en confiance.
```

# Test source

```ts
  163 |   await page.locator("input[type=file]").setInputFiles({
  164 |     name: "verification.png",
  165 |     mimeType: "image/png",
  166 |     buffer: Buffer.from(
  167 |       "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a6VIAAAAASUVORK5CYII=",
  168 |       "base64",
  169 |     ),
  170 |   });
  171 |   await expect(
  172 |     page.getByText("verification.png", { exact: true }),
  173 |   ).toBeVisible();
  174 |   await page
  175 |     .getByRole("textbox", { name: "Votre commentaire" })
  176 |     .fill("Je serai disponible demain après-midi.");
  177 |   await page.getByRole("button", { name: "Envoyer", exact: true }).click();
  178 |   await expect(
  179 |     page.getByText("Je serai disponible demain après-midi.", { exact: true }),
  180 |   ).toBeVisible();
  181 |   await logout(page);
  182 |   await login(page, "Administrateur");
  183 |   await page.goto(ticketPath);
  184 |   await page
  185 |     .getByRole("button", { name: "Créer une intervention", exact: true })
  186 |     .click();
  187 |   await page
  188 |     .getByLabel("Technicien affecté")
  189 |     .selectOption({ label: "Amine Idrissi · Plomberie et étanchéité" });
  190 |   await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  191 |   await expect(page).toHaveURL(/\/app\/interventions\/\d+$/);
  192 |   const interventionPath = new URL(page.url()).pathname;
  193 |   await logout(page);
  194 |   await login(page, "Technicien");
  195 |   await page.goto(interventionPath);
  196 |   await page.getByLabel("État de l’intervention").selectOption("in_progress");
  197 |   await page.getByRole("button", { name: "Enregistrer l’avancement" }).click();
  198 |   await expect(page.getByLabel("État de l’intervention")).toHaveValue(
  199 |     "in_progress",
  200 |   );
  201 |   await page
  202 |     .getByLabel("Compte rendu", { exact: true })
  203 |     .fill(
  204 |       "Raccord remplacé. Test d’étanchéité réalisé avec succès et zone remise en état.",
  205 |     );
  206 |   await page.getByLabel("État de l’intervention").selectOption("completed");
  207 |   await page.getByRole("button", { name: "Soumettre pour validation" }).click();
  208 |   await expect(
  209 |     page.getByRole("heading", { name: "Compte rendu d’intervention" }),
  210 |   ).toBeVisible();
  211 |   await expect(
  212 |     page.getByRole("button", { name: "Valider la clôture" }),
  213 |   ).toHaveCount(0);
  214 |   await logout(page);
  215 |   await login(page, "Administrateur");
  216 |   await page.goto(interventionPath);
  217 |   await page.getByLabel("État de l’intervention").selectOption("closed");
  218 |   await page
  219 |     .getByRole("button", { name: "Valider la clôture", exact: true })
  220 |     .click();
  221 |   await expect(
  222 |     page.getByRole("heading", { name: "Compte rendu d’intervention" }),
  223 |   ).toBeVisible();
  224 |   await page.goto(ticketPath);
  225 |   await expect(page.getByLabel("État du signalement")).toHaveValue(
  226 |     "in_progress",
  227 |   );
  228 |   await page
  229 |     .getByRole("button", {
  230 |       name: "Demander la confirmation du client",
  231 |       exact: true,
  232 |     })
  233 |     .click();
  234 |   await page
  235 |     .getByLabel("Motif visible par le client")
  236 |     .fill("Compte rendu contrôlé ; merci de confirmer le résultat.");
  237 |   await page
  238 |     .getByRole("button", { name: "Enregistrer la décision", exact: true })
  239 |     .click();
  240 |   await expect(
  241 |     page.getByText("Résolution à confirmer", { exact: true }),
  242 |   ).toBeVisible();
  243 | });
  244 | 
  245 | test("client : biens privés, rapport PDF, filtres et navigation mobile", async ({
  246 |   page,
  247 | }) => {
  248 |   await page.setViewportSize({ width: 390, height: 844 });
  249 |   await login(page, "Client");
  250 |   expect(
  251 |     await page.evaluate(() => document.documentElement.scrollWidth),
  252 |   ).toBeLessThanOrEqual(390);
  253 |   await page.getByRole("button", { name: "Ouvrir le menu" }).click();
  254 |   await page.getByRole("link", { name: "Mes biens", exact: true }).click();
  255 |   await expect(
  256 |     page.getByRole("heading", { name: "Mes biens", exact: true }),
  257 |   ).toBeVisible();
  258 |   await page
  259 |     .getByRole("textbox", { name: "Rechercher dans cette liste" })
  260 |     .fill("A1");
  261 |   await expect(
  262 |     page.getByRole("heading", { name: "A1", exact: true }),
> 263 |   ).toBeVisible();
      |     ^ Error: expect(locator).toBeVisible() failed
  264 |   await expect(
  265 |     page.getByRole("heading", { name: "B1", exact: true }),
  266 |   ).toHaveCount(0);
  267 |   await page.goto("/app/reports");
  268 |   const downloadPromise = page.waitForEvent("download");
  269 |   await page
  270 |     .getByRole("button", { name: "Télécharger le rapport PDF" })
  271 |     .first()
  272 |     .click();
  273 |   const downloaded = await downloadPromise;
  274 |   expect(downloaded.suggestedFilename()).toMatch(/\.pdf$/);
  275 |   // Earlier runs publish more inspections (12 per page): search like a user.
  276 |   await page.goto("/app/inspections?q=" + encodeURIComponent("Contrôle d’étanchéité"));
  277 |   await expect(
  278 |     page.getByRole("link", {
  279 |       name: "Contrôle d’étanchéité des façades",
  280 |       exact: true,
  281 |     }),
  282 |   ).toBeVisible();
  283 |   await expect(
  284 |     page.getByRole("link", {
  285 |       name: "Diagnostic humidité · Appartement A-202",
  286 |       exact: true,
  287 |     }),
  288 |   ).toHaveCount(0);
  289 |   // Isolation over every page, not only the filtered view.
  290 |   const token = await page.evaluate(() => sessionStorage.getItem("residia.session"));
  291 |   const all = await (await page.request.get("/api/inspections?page_size=100", { headers: { Authorization: `Bearer ${token}` } })).json();
  292 |   expect(all.total).toBeLessThanOrEqual(100);
  293 |   expect(all.items.map((i: any) => i.title)).not.toContain("Diagnostic humidité · Appartement A-202");
  294 |   expect(all.items.map((i: any) => i.title)).toContain("Contrôle d’étanchéité des façades");
  295 | });
  296 | 
  297 | test("inspection manuelle avec anomalie et publication du PDF au client concerné", async ({
  298 |   page,
  299 | }) => {
  300 |   const stamp = Date.now();
  301 |   const title = `Inspection navigateur ${stamp}`;
  302 |   const today = new Date().toLocaleDateString("en-CA");
  303 |   await login(page, "Administrateur");
  304 |   await page.goto("/app/inspections-terrain");
  305 |   await page
  306 |     .getByRole("button", { name: "Planifier une inspection", exact: true })
  307 |     .click();
  308 |   await page.getByLabel("Intitulé de l’inspection").fill(title);
  309 |   await page
  310 |     .getByRole("combobox", { name: "Bâtiment", exact: true })
  311 |     .selectOption({ label: "Les Jardins d’Anfa — Bâtiment A · Jasmin" });
  312 |   await page.getByLabel("Type de zone").selectOption("facade");
  313 |   await page.getByLabel("Zone physique réutilisable").selectOption({label:"Façade principale · Bâtiment A · Jasmin"});
  314 |   await page
  315 |     .getByRole("checkbox", { name: "A1 · Bâtiment A · Jasmin · Les Jardins d’Anfa", exact: true })
  316 |     .check();
  317 |   await page.getByLabel("État de l’inspection").selectOption("completed");
  318 |   await page.getByLabel("Date de réalisation").fill(today);
  319 |   await page
  320 |     .getByLabel("Observations de la visite")
  321 |     .fill("Visite visuelle manuelle et contrôle des joints de façade.");
  322 |   await page
  323 |     .getByLabel("Conclusion", { exact: true })
  324 |     .fill("Prévoir une reprise localisée des joints et une visite de suivi.");
  325 |   await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  326 |   await expect(
  327 |     page.getByRole("heading", { name: title, exact: true }),
  328 |   ).toBeVisible();
  329 |   await page
  330 |     .getByRole("button", { name: "Ajouter une anomalie", exact: true })
  331 |     .click();
  332 |   await page
  333 |     .getByLabel("Intitulé de l’anomalie")
  334 |     .fill(`Joint à reprendre ${stamp}`);
  335 |   await page.getByLabel("Type de défaut").selectOption("humidity");
  336 |   await page.getByLabel("Localisation").fill("Façade nord, balcon A-101");
  337 |   await page
  338 |     .locator(".form-field")
  339 |     .filter({ has: page.locator("#field-title-apartment_ids") })
  340 |     .getByRole("checkbox", { name: "A1 · Bâtiment A · Jasmin · Les Jardins d’Anfa", exact: true })
  341 |     .check();
  342 |   await page
  343 |     .locator(".form-field")
  344 |     .filter({ has: page.locator("#field-title-recipient_apartment_ids") })
  345 |     .getByRole("checkbox", { name: "A1 · Bâtiment A · Jasmin · Les Jardins d’Anfa", exact: true })
  346 |     .check();
  347 |   await page
  348 |     .getByLabel("Description de l’observation")
  349 |     .fill("Joint dégradé et traces d’humidité observées manuellement.");
  350 |   await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  351 |   await expect(
  352 |     page.getByRole("link", { name: new RegExp(`Joint à reprendre ${stamp}`) }),
  353 |   ).toBeVisible();
  354 |   await page
  355 |     .getByRole("button", { name: "Soumettre pour validation", exact: true })
  356 |     .click();
  357 |   await page
  358 |     .getByRole("button", { name: "Valider l’inspection", exact: true })
  359 |     .click();
  360 |   await page
  361 |     .getByRole("button", { name: "Enregistrer la décision", exact: true })
  362 |     .click();
  363 |   await page
```