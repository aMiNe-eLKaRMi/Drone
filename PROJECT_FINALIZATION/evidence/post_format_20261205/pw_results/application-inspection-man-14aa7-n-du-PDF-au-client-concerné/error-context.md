# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: application.spec.ts >> inspection manuelle avec anomalie et publication du PDF au client concerné
- Location: e2e/application.spec.ts:297:1

# Error details

```
Test timeout of 45000ms exceeded.
```

```
Error: locator.check: Test timeout of 45000ms exceeded.
Call log:
  - waiting for getByRole('checkbox', { name: 'A1 · Bâtiment A · Jasmin · Les Jardins d’Anfa', exact: true })

```

# Page snapshot

```yaml
- generic [ref=f1e3]:
  - complementary [ref=f1e4]:
    - link "résidia." [ref=f1e5] [cursor=pointer]:
      - /url: /app
    - generic [ref=f1e19]:
      - text: Résidia Immobilier
      - generic [ref=f1e20]: Administrateur
    - navigation [ref=f1e23]:
      - link "Tableau de bord" [ref=f1e24] [cursor=pointer]:
        - /url: /app
      - generic [ref=f1e31]:
        - generic [ref=f1e32]: RÉSIDENCE
        - link "Résidence Saada" [ref=f1e33] [cursor=pointer]:
          - /url: /app/saada
      - generic [ref=f1e39]:
        - generic [ref=f1e40]: INSPECTIONS & RÉSULTATS
        - link "Inspections" [ref=f1e41] [cursor=pointer]:
          - /url: /app/inspections
        - link "Inspections terrain" [ref=f1e46] [cursor=pointer]:
          - /url: /app/inspections-terrain
        - link "Analyse intelligente" [ref=f1e51] [cursor=pointer]:
          - /url: /app/analyse-ia
        - link "Anomalies" [ref=f1e65] [cursor=pointer]:
          - /url: /app/anomalies
        - link "Rapports" [ref=f1e71] [cursor=pointer]:
          - /url: /app/reports
      - generic [ref=f1e77]:
        - generic [ref=f1e78]: CLIENTS & INTERVENTIONS
        - link "Clients" [ref=f1e79] [cursor=pointer]:
          - /url: /app/clients
        - link "Techniciens" [ref=f1e86] [cursor=pointer]:
          - /url: /app/technicians
        - link "Interventions" [ref=f1e90] [cursor=pointer]:
          - /url: /app/interventions
      - generic [ref=f1e94]:
        - generic [ref=f1e95]: MON ESPACE
        - link "Journal d’activité" [ref=f1e96] [cursor=pointer]:
          - /url: /app/audit
        - link "Mon profil" [ref=f1e100] [cursor=pointer]:
          - /url: /app/profil
    - generic [ref=f1e105]:
      - generic [ref=f1e106]:
        - paragraph [ref=f1e110]:
          - text: Un patrimoine suivi.
          - strong [ref=f1e111]: Une confiance durable.
        - generic [ref=f1e112]: À vos côtés, chaque jour.
      - button "LB Lina Benali Administrateur" [ref=f1e113] [cursor=pointer]:
        - generic [ref=f1e114]: LB
        - generic [ref=f1e115]:
          - strong [ref=f1e116]: Lina Benali
          - generic [ref=f1e117]: Administrateur
      - button "Se déconnecter" [ref=f1e121] [cursor=pointer]
  - generic [ref=f1e125]:
    - banner [ref=f1e126]:
      - generic [ref=f1e127]:
        - generic [ref=f1e128]: Espace administrateur
        - generic [ref=f1e129]: /
        - strong [ref=f1e130]: Inspections terrain
      - generic [ref=f1e131]:
        - generic [ref=f1e132]:
          - textbox "Rechercher un bien ou une intervention" [ref=f1e136]:
            - /placeholder: Rechercher un bien…
          - generic [ref=f1e137]: ↵
        - link "2 notifications non lues" [ref=f1e138] [cursor=pointer]:
          - /url: /app/notifications
        - link "LB" [ref=f1e144] [cursor=pointer]:
          - /url: /app/profil
    - main [ref=f1e145]:
      - generic [ref=f1e146]:
        - generic [ref=f1e147]:
          - generic [ref=f1e148]: SUIVI & MAINTENANCE
          - heading "Inspections terrain" [level=1] [ref=f1e149]
          - paragraph [ref=f1e150]: Planifiez vos visites et documentez chaque observation.
        - button "Planifier une inspection" [ref=f1e152] [cursor=pointer]
      - generic [ref=f1e154]:
        - generic [ref=f1e155]:
          - generic [ref=f1e156]:
            - strong [ref=f1e157]: "7"
            - text: élément(s)
          - generic [ref=f1e158]:
            - textbox "Rechercher dans cette liste" [ref=f1e163]:
              - /placeholder: Rechercher…
            - combobox "Filtrer par état" [ref=f1e166]:
              - option "Tous les états" [selected]
              - option "Planifiée"
              - option "En cours"
              - option "Terminée"
              - option "Annulée"
        - table [ref=f1e168]:
          - rowgroup [ref=f1e169]:
            - row [ref=f1e170]:
              - columnheader "INTITULÉ / RÉFÉRENCE" [ref=f1e171]
              - columnheader "DATE PRÉVUE" [ref=f1e172]
              - columnheader "ÉTAT" [ref=f1e173]
              - columnheader [ref=f1e174]
          - rowgroup [ref=f1e175]:
            - row [ref=f1e176] [cursor=pointer]:
              - cell "Visite de toiture à renseigner par le technicien Les Jardins d’Anfa" [ref=f1e177]:
                - generic [ref=f1e179]:
                  - link "Visite de toiture à renseigner par le technicien" [ref=f1e180]:
                    - /url: /app/inspections/7
                  - generic [ref=f1e181]: Les Jardins d’Anfa
              - cell "06 déc. 2026" [ref=f1e182]
              - cell "Planifiée" [ref=f1e183]
              - cell [ref=f1e186]
            - row [ref=f1e189] [cursor=pointer]:
              - cell "Visite de suivi des terrasses Les Jardins d’Anfa" [ref=f1e190]:
                - generic [ref=f1e192]:
                  - link "Visite de suivi des terrasses" [ref=f1e193]:
                    - /url: /app/inspections/6
                  - generic [ref=f1e194]: Les Jardins d’Anfa
              - cell "23 nov. 2026" [ref=f1e195]
              - cell "Terminée" [ref=f1e196]
              - cell [ref=f1e199]
            - row [ref=f1e202] [cursor=pointer]:
              - cell "Diagnostic humidité · Appartement A-202 Les Jardins d’Anfa" [ref=f1e203]:
                - generic [ref=f1e205]:
                  - link "Diagnostic humidité · Appartement A-202" [ref=f1e206]:
                    - /url: /app/inspections/5
                  - generic [ref=f1e207]: Les Jardins d’Anfa
              - cell "04 déc. 2026" [ref=f1e208]
              - cell "En cours" [ref=f1e209]
              - cell [ref=f1e212]
            - row [ref=f1e215] [cursor=pointer]:
              - cell "Contrôle des revêtements extérieurs Le Clos des Oliviers" [ref=f1e216]:
                - generic [ref=f1e218]:
                  - link "Contrôle des revêtements extérieurs" [ref=f1e219]:
                    - /url: /app/inspections/4
                  - generic [ref=f1e220]: Le Clos des Oliviers
              - cell "12 déc. 2026" [ref=f1e221]
              - cell "Planifiée" [ref=f1e222]
              - cell [ref=f1e225]
            - row [ref=f1e228] [cursor=pointer]:
              - cell "Inspection des balcons et garde-corps Le Clos des Oliviers" [ref=f1e229]:
                - generic [ref=f1e231]:
                  - link "Inspection des balcons et garde-corps" [ref=f1e232]:
                    - /url: /app/inspections/3
                  - generic [ref=f1e233]: Le Clos des Oliviers
              - cell "09 déc. 2026" [ref=f1e234]
              - cell "Planifiée" [ref=f1e235]
              - cell [ref=f1e238]
            - row [ref=f1e241] [cursor=pointer]:
              - cell "Visite préventive des parties communes Les Jardins d’Anfa" [ref=f1e242]:
                - generic [ref=f1e244]:
                  - link "Visite préventive des parties communes" [ref=f1e245]:
                    - /url: /app/inspections/2
                  - generic [ref=f1e246]: Les Jardins d’Anfa
              - cell "07 déc. 2026" [ref=f1e247]
              - cell "Planifiée" [ref=f1e248]
              - cell [ref=f1e251]
            - row [ref=f1e254] [cursor=pointer]:
              - cell "Contrôle d’étanchéité des façades Les Jardins d’Anfa" [ref=f1e255]:
                - generic [ref=f1e257]:
                  - link "Contrôle d’étanchéité des façades" [ref=f1e258]:
                    - /url: /app/inspections/1
                  - generic [ref=f1e259]: Les Jardins d’Anfa
              - cell "30 nov. 2026" [ref=f1e260]
              - cell "Terminée" [ref=f1e261]
              - cell [ref=f1e264]
        - generic [ref=f1e267]:
          - generic [ref=f1e268]: 1–7 sur 7 résultats
          - generic [ref=f1e269]:
            - button "Page précédente" [disabled] [ref=f1e270]
            - generic [ref=f1e273]: Page 1 sur 1
            - button "Page suivante" [disabled] [ref=f1e274]
      - dialog [ref=f1e277]:
        - generic [ref=f1e278]:
          - generic [ref=f1e279]:
            - heading "Créer une inspection" [level=2] [ref=f1e280]
            - paragraph [ref=f1e281]: Les champs marqués d’un astérisque sont obligatoires.
          - button "Fermer" [ref=f1e282] [cursor=pointer]
        - generic [ref=f1e286]:
          - generic [ref=f1e287]:
            - generic [ref=f1e288]: Inspection et observations renseignées manuellement.
            - generic [ref=f1e292]:
              - generic [ref=f1e293]:
                - text: Intitulé de l’inspection
                - generic [aria-hidden] [ref=f1e294]: "*"
              - textbox "Intitulé de l’inspection" [active] [ref=f1e295]: Inspection navigateur 1796479263726
            - generic [ref=f1e296]:
              - generic [ref=f1e297]:
                - text: Bâtiment
                - generic [aria-hidden] [ref=f1e298]: "*"
              - combobox "Bâtiment" [ref=f1e299]:
                - option "Sélectionner…"
                - option "Les Jardins d’Anfa — Bâtiment A · Jasmin" [selected]
                - option "Les Jardins d’Anfa — Bâtiment B · Iris"
                - option "Le Clos des Oliviers — Bâtiment C · Olivier"
                - option "Le Clos des Oliviers — Bâtiment D · Cèdre"
            - generic [ref=f1e300]:
              - generic [ref=f1e301]:
                - text: Type de zone
                - generic [aria-hidden] [ref=f1e302]: "*"
              - combobox "Type de zone" [ref=f1e303]:
                - option "Sélectionner…"
                - option "Bâtiment"
                - option "Façade" [selected]
                - option "Parties communes"
                - option "Appartement"
            - generic [ref=f1e304]:
              - generic [ref=f1e305]:
                - text: Zone physique réutilisable
                - generic [aria-hidden] [ref=f1e306]: "*"
              - combobox "Zone physique réutilisable" [ref=f1e307]:
                - option "Sélectionner…"
                - option "Façade principale · Bâtiment A · Jasmin" [selected]
                - option "Toiture · Bâtiment A · Jasmin"
                - option "Cage d’escalier · Bâtiment A · Jasmin"
                - option "Parking · Bâtiment A · Jasmin"
                - option "Ascenseur · Bâtiment A · Jasmin"
                - option "Local technique · Bâtiment A · Jasmin"
            - generic [ref=f1e308]:
              - generic [ref=f1e309]: Localisation précise
              - textbox "Localisation précise" [ref=f1e310]
            - generic [ref=f1e311]:
              - generic [ref=f1e312]:
                - text: Responsable
                - generic [aria-hidden] [ref=f1e313]: "*"
              - combobox "Responsable" [ref=f1e314]:
                - option "Sélectionner…"
                - option "Lina Benali" [selected]
                - option "Amine Idrissi"
                - option "Nora Mansouri"
            - generic [ref=f1e315]:
              - generic [ref=f1e316]: Appartements destinataires de l’inspection
              - generic [ref=f1e317]:
                - generic [ref=f1e318]:
                  - checkbox "A-101 · Bâtiment A · Jasmin · Les Jardins d’Anfa" [ref=f1e319]
                  - generic [ref=f1e320]: A-101 · Bâtiment A · Jasmin · Les Jardins d’Anfa
                - generic [ref=f1e321]:
                  - checkbox "A-202 · Bâtiment A · Jasmin · Les Jardins d’Anfa" [ref=f1e322]
                  - generic [ref=f1e323]: A-202 · Bâtiment A · Jasmin · Les Jardins d’Anfa
                - generic [ref=f1e324]:
                  - checkbox "A-303 · Bâtiment A · Jasmin · Les Jardins d’Anfa" [ref=f1e325]
                  - generic [ref=f1e326]: A-303 · Bâtiment A · Jasmin · Les Jardins d’Anfa
                - generic [ref=f1e327]:
                  - checkbox "A-404 · Bâtiment A · Jasmin · Les Jardins d’Anfa" [ref=f1e328]
                  - generic [ref=f1e329]: A-404 · Bâtiment A · Jasmin · Les Jardins d’Anfa
              - generic [ref=f1e330]: Seuls les propriétaires de ces appartements pourront consulter la publication.
            - generic [ref=f1e331]:
              - generic [ref=f1e332]:
                - text: Date prévue
                - generic [aria-hidden] [ref=f1e333]: "*"
              - textbox "Date prévue" [ref=f1e334]: 2026-12-05
            - generic [ref=f1e335]:
              - generic [ref=f1e336]:
                - text: État de l’inspection
                - generic [aria-hidden] [ref=f1e337]: "*"
              - combobox "État de l’inspection" [ref=f1e338]:
                - option "Sélectionner…"
                - option "Planifiée" [selected]
                - option "En cours"
                - option "Terminée"
                - option "Annulée"
            - generic [ref=f1e339]:
              - generic [ref=f1e340]: Date de réalisation
              - textbox "Date de réalisation" [ref=f1e341]
            - generic [ref=f1e342]:
              - generic [ref=f1e343]: Observations de la visite
              - textbox "Observations de la visite" [ref=f1e344]
            - generic [ref=f1e345]:
              - generic [ref=f1e346]: Conclusion
              - textbox "Conclusion" [ref=f1e347]
          - generic [ref=f1e348]:
            - button "Annuler" [ref=f1e349] [cursor=pointer]
            - button "Enregistrer" [ref=f1e350] [cursor=pointer]
    - contentinfo [ref=f1e354]:
      - generic [ref=f1e355]: © 2026 Résidia
      - generic [ref=f1e356]: Votre patrimoine, en confiance.
```

# Test source

```ts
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
  263 |   ).toBeVisible();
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
> 316 |     .check();
      |      ^ Error: locator.check: Test timeout of 45000ms exceeded.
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
  364 |     .getByRole("button", { name: "Publier le rapport", exact: true })
  365 |     .click();
  366 |   await expect(
  367 |     page.getByText("Publié aux clients", { exact: true }),
  368 |   ).toBeVisible();
  369 |   await logout(page);
  370 |   await login(page, "Client");
  371 |   await page.goto("/app/reports");
  372 |   await page
  373 |     .getByRole("textbox", { name: "Rechercher dans cette liste" })
  374 |     .fill(title);
  375 |   await expect(
  376 |     page.getByRole("link", { name: title, exact: true }),
  377 |   ).toBeVisible();
  378 |   await expect(
  379 |     page.getByRole("button", { name: "Télécharger le rapport PDF" }),
  380 |   ).toHaveCount(1);
  381 |   const downloadPromise = page.waitForEvent("download");
  382 |   await page
  383 |     .getByRole("button", { name: "Télécharger le rapport PDF" })
  384 |     .click();
  385 |   expect((await downloadPromise).suggestedFilename()).toMatch(/\.pdf$/);
  386 | });
  387 | 
```