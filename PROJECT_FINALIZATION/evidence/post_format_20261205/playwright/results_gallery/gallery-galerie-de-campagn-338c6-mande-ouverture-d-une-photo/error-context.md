# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: gallery.spec.ts >> galerie de campagne : pagination, chargement à la demande, ouverture d'une photo
- Location: e2e/gallery.spec.ts:4:1

# Error details

```
Test timeout of 180000ms exceeded.
```

```
Error: locator.click: Test timeout of 180000ms exceeded.
Call log:
  - waiting for locator('[data-mission-id="c880868e-7eb0-4d77-8a2b-c7fb931100ed"]')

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
        - strong [ref=f1e130]: Inspections
      - generic [ref=f1e131]:
        - generic [ref=f1e132]:
          - textbox "Rechercher un bien ou une intervention" [ref=f1e136]:
            - /placeholder: Rechercher un bien…
          - generic [ref=f1e137]: ↵
        - link "18 notifications non lues" [ref=f1e138] [cursor=pointer]:
          - /url: /app/notifications
        - link "LB" [ref=f1e144] [cursor=pointer]:
          - /url: /app/profil
    - main [ref=f1e145]:
      - generic [ref=f1e146]:
        - generic [ref=f1e148]:
          - heading "Inspections Saada" [level=1] [ref=f1e149]
          - paragraph [ref=f1e150]: Préparez le périmètre, suivez le vol, puis consultez les sorties et les preuves de capture.
        - generic [ref=f1e151]:
          - strong [ref=f1e153]: Exécuteur WSL
          - generic [ref=f1e154]: Disponible
          - generic [ref=f1e155]: · 16 bâtiments · 224 appartements
        - region [ref=f1e156]:
          - generic [ref=f1e158]:
            - generic [ref=f1e159]: 01 · PRÉPARER
            - heading "Choisir le périmètre de l’inspection" [level=2] [ref=f1e160]
            - paragraph [ref=f1e161]: Le plan affiche les points réellement accessibles avant tout décollage.
          - radiogroup "Périmètre d’inspection" [ref=f1e162]:
            - radio "Toute la résidence 16 bâtiments" [checked] [ref=f1e163] [cursor=pointer]:
              - strong [ref=f1e164]: Toute la résidence
              - generic [ref=f1e165]: 16 bâtiments
            - radio "Bâtiments Un ou plusieurs bâtiments" [ref=f1e166] [cursor=pointer]:
              - strong [ref=f1e167]: Bâtiments
              - generic [ref=f1e168]: Un ou plusieurs bâtiments
            - radio "Appartements Logements filtrés par étage" [ref=f1e169] [cursor=pointer]:
              - strong [ref=f1e170]: Appartements
              - generic [ref=f1e171]: Logements filtrés par étage
          - generic [ref=f1e172]:
            - generic [ref=f1e173]:
              - strong [ref=f1e174]: Résidence entière
              - paragraph [ref=f1e175]: Le plan et les indisponibilités seront calculés sur le simulateur.
            - button "Calculer le plan" [ref=f1e176] [cursor=pointer]
        - region [ref=f1e177]:
          - generic [ref=f1e179]:
            - generic [ref=f1e180]: 02 · SUIVRE
            - heading "Mission en cours" [level=2] [ref=f1e181]
            - paragraph [ref=f1e182]: Les statuts proviennent du contrôleur de vol et des exports du simulateur.
          - generic [ref=f1e183]:
            - strong [ref=f1e184]: Aucune mission en cours
            - paragraph [ref=f1e185]: Calculez un plan puis lancez une inspection pour suivre les mesures du drone.
        - region [ref=f1e186]:
          - generic [ref=f1e188]:
            - generic [ref=f1e189]: 03 · RÉSULTATS
            - heading "Captures et détections" [level=2] [ref=f1e190]
            - paragraph [ref=f1e191]: Une capture valide prouve une photo. Le score YOLO ne confirme pas à lui seul une anomalie.
          - generic [ref=f1e192]:
            - strong [ref=f1e193]: Les photos apparaîtront après l’export de la sortie.
            - paragraph [ref=f1e194]: Les résultats sont importés à partir du manifeste de cette mission, jamais depuis le dossier le plus récent.
          - generic [ref=f1e195]:
            - heading "Historique des missions" [level=3] [ref=f1e196]
            - button "1 cible(s) 07/12/2026 02:27:05 Inspection échouée 3 points" [ref=f1e197] [cursor=pointer]:
              - generic [ref=f1e198]:
                - strong [ref=f1e199]: 1 cible(s)
                - generic [ref=f1e200]: 07/12/2026 02:27:05
              - generic [ref=f1e201]: Inspection échouée
              - generic [ref=f1e202]: 3 points
            - button "1 cible(s) 07/12/2026 02:18:15 Échec du calcul du plan 0 points" [ref=f1e203] [cursor=pointer]:
              - generic [ref=f1e204]:
                - strong [ref=f1e205]: 1 cible(s)
                - generic [ref=f1e206]: 07/12/2026 02:18:15
              - generic [ref=f1e207]: Échec du calcul du plan
              - generic [ref=f1e208]: 0 points
            - button "1 cible(s) 07/12/2026 02:03:19 Échec du calcul du plan 0 points" [ref=f1e209] [cursor=pointer]:
              - generic [ref=f1e210]:
                - strong [ref=f1e211]: 1 cible(s)
                - generic [ref=f1e212]: 07/12/2026 02:03:19
              - generic [ref=f1e213]: Échec du calcul du plan
              - generic [ref=f1e214]: 0 points
            - button "1 cible(s) 07/12/2026 00:26:59 Inspection échouée 3 points" [ref=f1e215] [cursor=pointer]:
              - generic [ref=f1e216]:
                - strong [ref=f1e217]: 1 cible(s)
                - generic [ref=f1e218]: 07/12/2026 00:26:59
              - generic [ref=f1e219]: Inspection échouée
              - generic [ref=f1e220]: 3 points
            - button "1 cible(s) 05/12/2026 14:29:09 Inspection échouée 3 points" [ref=f1e221] [cursor=pointer]:
              - generic [ref=f1e222]:
                - strong [ref=f1e223]: 1 cible(s)
                - generic [ref=f1e224]: 05/12/2026 14:29:09
              - generic [ref=f1e225]: Inspection échouée
              - generic [ref=f1e226]: 3 points
            - button "1 cible(s) 05/12/2026 14:18:01 Inspection échouée 3 points" [ref=f1e227] [cursor=pointer]:
              - generic [ref=f1e228]:
                - strong [ref=f1e229]: 1 cible(s)
                - generic [ref=f1e230]: 05/12/2026 14:18:01
              - generic [ref=f1e231]: Inspection échouée
              - generic [ref=f1e232]: 3 points
            - button "1 cible(s) 05/12/2026 14:05:56 Inspection échouée 3 points" [ref=f1e233] [cursor=pointer]:
              - generic [ref=f1e234]:
                - strong [ref=f1e235]: 1 cible(s)
                - generic [ref=f1e236]: 05/12/2026 14:05:56
              - generic [ref=f1e237]: Inspection échouée
              - generic [ref=f1e238]: 3 points
            - button "1 cible(s) 02/12/2026 17:11:03 Inspection échouée 2 points" [ref=f1e239] [cursor=pointer]:
              - generic [ref=f1e240]:
                - strong [ref=f1e241]: 1 cible(s)
                - generic [ref=f1e242]: 02/12/2026 17:11:03
              - generic [ref=f1e243]: Inspection échouée
              - generic [ref=f1e244]: 2 points
            - button "2 cible(s) 02/12/2026 16:55:47 Mission terminée 6 points" [ref=f1e245] [cursor=pointer]:
              - generic [ref=f1e246]:
                - strong [ref=f1e247]: 2 cible(s)
                - generic [ref=f1e248]: 02/12/2026 16:55:47
              - generic [ref=f1e249]: Mission terminée
              - generic [ref=f1e250]: 6 points
            - button "Toute la résidence 02/12/2026 16:17:15 Plan prêt 1628 points" [ref=f1e251] [cursor=pointer]:
              - generic [ref=f1e252]:
                - strong [ref=f1e253]: Toute la résidence
                - generic [ref=f1e254]: 02/12/2026 16:17:15
              - generic [ref=f1e255]: Plan prêt
              - generic [ref=f1e256]: 1628 points
            - button "Toute la résidence 02/12/2026 14:42:32 Plan prêt 1628 points" [ref=f1e257] [cursor=pointer]:
              - generic [ref=f1e258]:
                - strong [ref=f1e259]: Toute la résidence
                - generic [ref=f1e260]: 02/12/2026 14:42:32
              - generic [ref=f1e261]: Plan prêt
              - generic [ref=f1e262]: 1628 points
            - button "Toute la résidence 01/12/2026 14:42:30 Mission terminée 1628 points" [ref=f1e263] [cursor=pointer]:
              - generic [ref=f1e264]:
                - strong [ref=f1e265]: Toute la résidence
                - generic [ref=f1e266]: 01/12/2026 14:42:30
              - generic [ref=f1e267]: Mission terminée
              - generic [ref=f1e268]: 1628 points
            - button "Toute la résidence 01/12/2026 14:24:04 Inspection échouée 1628 points" [ref=f1e269] [cursor=pointer]:
              - generic [ref=f1e270]:
                - strong [ref=f1e271]: Toute la résidence
                - generic [ref=f1e272]: 01/12/2026 14:24:04
              - generic [ref=f1e273]: Inspection échouée
              - generic [ref=f1e274]: 1628 points
            - button "1 cible(s) 01/12/2026 08:26:56 Mission terminée 112 points" [ref=f1e275] [cursor=pointer]:
              - generic [ref=f1e276]:
                - strong [ref=f1e277]: 1 cible(s)
                - generic [ref=f1e278]: 01/12/2026 08:26:56
              - generic [ref=f1e279]: Mission terminée
              - generic [ref=f1e280]: 112 points
            - button "1 cible(s) 30/11/2026 11:45:58 Inspection échouée 112 points" [ref=f1e281] [cursor=pointer]:
              - generic [ref=f1e282]:
                - strong [ref=f1e283]: 1 cible(s)
                - generic [ref=f1e284]: 30/11/2026 11:45:58
              - generic [ref=f1e285]: Inspection échouée
              - generic [ref=f1e286]: 112 points
            - button "1 cible(s) 29/11/2026 16:42:47 Mission terminée 112 points" [ref=f1e287] [cursor=pointer]:
              - generic [ref=f1e288]:
                - strong [ref=f1e289]: 1 cible(s)
                - generic [ref=f1e290]: 29/11/2026 16:42:47
              - generic [ref=f1e291]: Mission terminée
              - generic [ref=f1e292]: 112 points
            - button "1 cible(s) 29/11/2026 16:30:39 Mission terminée 3 points" [ref=f1e293] [cursor=pointer]:
              - generic [ref=f1e294]:
                - strong [ref=f1e295]: 1 cible(s)
                - generic [ref=f1e296]: 29/11/2026 16:30:39
              - generic [ref=f1e297]: Mission terminée
              - generic [ref=f1e298]: 3 points
            - button "1 cible(s) 29/11/2026 16:21:43 Mission terminée 4 points" [ref=f1e299] [cursor=pointer]:
              - generic [ref=f1e300]:
                - strong [ref=f1e301]: 1 cible(s)
                - generic [ref=f1e302]: 29/11/2026 16:21:43
              - generic [ref=f1e303]: Mission terminée
              - generic [ref=f1e304]: 4 points
            - button "1 cible(s) 29/11/2026 16:08:31 Mission terminée 4 points" [ref=f1e305] [cursor=pointer]:
              - generic [ref=f1e306]:
                - strong [ref=f1e307]: 1 cible(s)
                - generic [ref=f1e308]: 29/11/2026 16:08:31
              - generic [ref=f1e309]: Mission terminée
              - generic [ref=f1e310]: 4 points
            - button "1 cible(s) 29/11/2026 15:16:17 Inspection échouée 112 points" [ref=f1e311] [cursor=pointer]:
              - generic [ref=f1e312]:
                - strong [ref=f1e313]: 1 cible(s)
                - generic [ref=f1e314]: 29/11/2026 15:16:17
              - generic [ref=f1e315]: Inspection échouée
              - generic [ref=f1e316]: 112 points
            - button "1 cible(s) 29/11/2026 15:04:42 Mission terminée 4 points" [ref=f1e317] [cursor=pointer]:
              - generic [ref=f1e318]:
                - strong [ref=f1e319]: 1 cible(s)
                - generic [ref=f1e320]: 29/11/2026 15:04:42
              - generic [ref=f1e321]: Mission terminée
              - generic [ref=f1e322]: 4 points
            - button "2 cible(s) 29/11/2026 14:40:28 Mission terminée 7 points" [ref=f1e323] [cursor=pointer]:
              - generic [ref=f1e324]:
                - strong [ref=f1e325]: 2 cible(s)
                - generic [ref=f1e326]: 29/11/2026 14:40:28
              - generic [ref=f1e327]: Mission terminée
              - generic [ref=f1e328]: 7 points
            - button "2 cible(s) 29/11/2026 14:28:30 Mission terminée 7 points" [ref=f1e329] [cursor=pointer]:
              - generic [ref=f1e330]:
                - strong [ref=f1e331]: 2 cible(s)
                - generic [ref=f1e332]: 29/11/2026 14:28:30
              - generic [ref=f1e333]: Mission terminée
              - generic [ref=f1e334]: 7 points
            - button "1 cible(s) 29/11/2026 13:56:27 Plan prêt 28 points" [ref=f1e335] [cursor=pointer]:
              - generic [ref=f1e336]:
                - strong [ref=f1e337]: 1 cible(s)
                - generic [ref=f1e338]: 29/11/2026 13:56:27
              - generic [ref=f1e339]: Plan prêt
              - generic [ref=f1e340]: 28 points
            - button "1 cible(s) 29/11/2026 13:15:35 Mission terminée 84 points" [ref=f1e341] [cursor=pointer]:
              - generic [ref=f1e342]:
                - strong [ref=f1e343]: 1 cible(s)
                - generic [ref=f1e344]: 29/11/2026 13:15:35
              - generic [ref=f1e345]: Mission terminée
              - generic [ref=f1e346]: 84 points
            - button "1 cible(s) 28/11/2026 22:29:38 Mission terminée 84 points" [ref=f1e347] [cursor=pointer]:
              - generic [ref=f1e348]:
                - strong [ref=f1e349]: 1 cible(s)
                - generic [ref=f1e350]: 28/11/2026 22:29:38
              - generic [ref=f1e351]: Mission terminée
              - generic [ref=f1e352]: 84 points
            - button "2 cible(s) 28/11/2026 21:18:28 Inspection échouée 28 points" [ref=f1e353] [cursor=pointer]:
              - generic [ref=f1e354]:
                - strong [ref=f1e355]: 2 cible(s)
                - generic [ref=f1e356]: 28/11/2026 21:18:28
              - generic [ref=f1e357]: Inspection échouée
              - generic [ref=f1e358]: 28 points
            - button "1 cible(s) 28/11/2026 21:07:25 Arrêtée par l’opérateur 30 points" [ref=f1e359] [cursor=pointer]:
              - generic [ref=f1e360]:
                - strong [ref=f1e361]: 1 cible(s)
                - generic [ref=f1e362]: 28/11/2026 21:07:25
              - generic [ref=f1e363]: Arrêtée par l’opérateur
              - generic [ref=f1e364]: 30 points
            - button "2 cible(s) 28/11/2026 20:52:11 Mission terminée 28 points" [ref=f1e365] [cursor=pointer]:
              - generic [ref=f1e366]:
                - strong [ref=f1e367]: 2 cible(s)
                - generic [ref=f1e368]: 28/11/2026 20:52:11
              - generic [ref=f1e369]: Mission terminée
              - generic [ref=f1e370]: 28 points
            - button "1 cible(s) 28/11/2026 17:08:49 Inspection échouée 84 points" [ref=f1e371] [cursor=pointer]:
              - generic [ref=f1e372]:
                - strong [ref=f1e373]: 1 cible(s)
                - generic [ref=f1e374]: 28/11/2026 17:08:49
              - generic [ref=f1e375]: Inspection échouée
              - generic [ref=f1e376]: 84 points
    - contentinfo [ref=f1e377]:
      - generic [ref=f1e378]: © 2026 Résidia
      - generic [ref=f1e379]: Votre patrimoine, en confiance.
```

# Test source

```ts
  1  | import { test, expect } from "@playwright/test";
  2  | import { login, missionId } from "./saada-helpers";
  3  | 
  4  | test("galerie de campagne : pagination, chargement à la demande, ouverture d'une photo", async ({ page }) => {
  5  |   test.setTimeout(180_000);
  6  |   const failed: string[] = [];
  7  |   page.on("console", m => { if (/ERR_INSUFFICIENT_RESOURCES/.test(m.text())) failed.push(m.text()); });
  8  |   const frameRequests: string[] = [];
  9  |   page.on("request", r => { if (/\/frames\//.test(r.url())) frameRequests.push(r.url()); });
  10 |   await login(page);
  11 |   await page.goto("/app/inspections");
> 12 |   await page.locator(`[data-mission-id="${missionId}"]`).click();
     |                                                          ^ Error: locator.click: Test timeout of 180000ms exceeded.
  13 |   const cards = page.locator(".saada-photo-card");
  14 |   await expect(cards.first()).toBeVisible({ timeout: 60_000 });
  15 |   expect(await cards.count()).toBe(60);
  16 |   const more = page.getByRole("button", { name: /Afficher \d+ de plus/ });
  17 |   await expect(page.getByText(/60 \/ \d+ captures affichées/)).toBeVisible();
  18 |   await page.waitForTimeout(3000);
  19 |   const before = frameRequests.length;
  20 |   console.log("FRAME_REQUESTS_AFTER_LOAD", before);
  21 |   expect(before).toBeLessThanOrEqual(60);               // only visible thumbnails are fetched
  22 |   await more.click();
  23 |   await expect.poll(() => cards.count()).toBe(120);
  24 |   await cards.nth(100).scrollIntoViewIfNeeded();
  25 |   await expect(cards.nth(100).locator("img")).toBeVisible({ timeout: 30_000 });
  26 |   await cards.nth(100).click();
  27 |   const dialog = page.getByRole("dialog", { name: "Détail de la capture" });
  28 |   await expect(dialog.locator("img")).toBeVisible({ timeout: 30_000 });
  29 |   await page.keyboard.press("Escape");
  30 |   await page.screenshot({ path: "../docs/validation/audit_20261128/galerie-pagination.png" });
  31 |   expect(failed).toEqual([]);
  32 | });
  33 | 
```