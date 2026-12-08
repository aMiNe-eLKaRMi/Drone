# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: executor-offline.spec.ts >> exécuteur indisponible : état affiché et actions désactivées
- Location: e2e/executor-offline.spec.ts:4:1

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByText('L’exécuteur WSL est hors ligne. L’inspection ne peut pas être lancée.')
Expected: visible
Timeout: 20000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" getByText('L’exécuteur WSL est hors ligne. L’inspection ne peut pas être lancée.') with timeout 20000ms
  - waiting for getByText('L’exécuteur WSL est hors ligne. L’inspection ne peut pas être lancée.')

```

```yaml
- complementary:
  - link "résidia.":
    - /url: /app
    - img
    - text: résidia.
  - img
  - text: Résidia Immobilier Administrateur
  - img
  - navigation:
    - link "Tableau de bord":
      - /url: /app
      - img
      - text: Tableau de bord
    - text: RÉSIDENCE
    - link "Résidence Saada":
      - /url: /app/saada
      - img
      - text: Résidence Saada
    - text: INSPECTIONS & RÉSULTATS
    - link "Inspections":
      - /url: /app/inspections
      - img
      - text: Inspections
    - link "Inspections terrain":
      - /url: /app/inspections-terrain
      - img
      - text: Inspections terrain
    - link "Analyse intelligente":
      - /url: /app/analyse-ia
      - img
      - text: Analyse intelligente
    - link "Anomalies":
      - /url: /app/anomalies
      - img
      - text: Anomalies
    - link "Rapports":
      - /url: /app/reports
      - img
      - text: Rapports
    - text: CLIENTS & INTERVENTIONS
    - link "Clients":
      - /url: /app/clients
      - img
      - text: Clients
    - link "Techniciens":
      - /url: /app/technicians
      - img
      - text: Techniciens
    - link "Interventions":
      - /url: /app/interventions
      - img
      - text: Interventions
    - text: MON ESPACE
    - link "Journal d’activité":
      - /url: /app/audit
      - img
      - text: Journal d’activité
    - link "Mon profil":
      - /url: /app/profil
      - img
      - text: Mon profil
  - img
  - paragraph:
    - text: Un patrimoine suivi.
    - strong: Une confiance durable.
  - text: À vos côtés, chaque jour.
  - button "LB Lina Benali Administrateur":
    - text: LB
    - strong: Lina Benali
    - text: Administrateur
    - img
  - button "Se déconnecter":
    - img
    - text: Se déconnecter
- banner:
  - text: Espace administrateur /
  - strong: Inspections
  - img
  - textbox "Rechercher un bien ou une intervention":
    - /placeholder: Rechercher un bien…
  - text: ↵
  - link "18 notifications non lues":
    - /url: /app/notifications
    - img
  - link "LB":
    - /url: /app/profil
- main:
  - heading "Inspections Saada" [level=1]
  - paragraph: Préparez le périmètre, suivez le vol, puis consultez les sorties et les preuves de capture.
  - strong: Exécuteur WSL
  - text: Disponible · 16 bâtiments · 224 appartements
  - region "Choisir le périmètre de l’inspection":
    - text: 01 · PRÉPARER
    - heading "Choisir le périmètre de l’inspection" [level=2]
    - paragraph: Le plan affiche les points réellement accessibles avant tout décollage.
    - radiogroup "Périmètre d’inspection":
      - radio "Toute la résidence 16 bâtiments" [checked]:
        - strong: Toute la résidence
        - text: 16 bâtiments
      - radio "Bâtiments Un ou plusieurs bâtiments":
        - strong: Bâtiments
        - text: Un ou plusieurs bâtiments
      - radio "Appartements Logements filtrés par étage":
        - strong: Appartements
        - text: Logements filtrés par étage
    - strong: Résidence entière
    - paragraph: Le plan et les indisponibilités seront calculés sur le simulateur.
    - button "Calculer le plan"
  - region "Mission en cours":
    - text: 02 · SUIVRE
    - heading "Mission en cours" [level=2]
    - paragraph: Les statuts proviennent du contrôleur de vol et des exports du simulateur.
    - strong: Aucune mission en cours
    - paragraph: Calculez un plan puis lancez une inspection pour suivre les mesures du drone.
  - region "Captures et détections":
    - text: 03 · RÉSULTATS
    - heading "Captures et détections" [level=2]
    - paragraph: Une capture valide prouve une photo. Le score YOLO ne confirme pas à lui seul une anomalie.
    - strong: Les photos apparaîtront après l’export de la sortie.
    - paragraph: Les résultats sont importés à partir du manifeste de cette mission, jamais depuis le dossier le plus récent.
    - heading "Historique des missions" [level=3]
    - button "1 cible(s) 07/12/2026 02:27:05 Inspection échouée 3 points":
      - strong: 1 cible(s)
      - text: 07/12/2026 02:27:05 Inspection échouée 3 points
    - button "1 cible(s) 07/12/2026 02:18:15 Échec du calcul du plan 0 points":
      - strong: 1 cible(s)
      - text: 07/12/2026 02:18:15 Échec du calcul du plan 0 points
    - button "1 cible(s) 07/12/2026 02:03:19 Échec du calcul du plan 0 points":
      - strong: 1 cible(s)
      - text: 07/12/2026 02:03:19 Échec du calcul du plan 0 points
    - button "1 cible(s) 07/12/2026 00:26:59 Inspection échouée 3 points":
      - strong: 1 cible(s)
      - text: 07/12/2026 00:26:59 Inspection échouée 3 points
    - button "1 cible(s) 05/12/2026 14:29:09 Inspection échouée 3 points":
      - strong: 1 cible(s)
      - text: 05/12/2026 14:29:09 Inspection échouée 3 points
    - button "1 cible(s) 05/12/2026 14:18:01 Inspection échouée 3 points":
      - strong: 1 cible(s)
      - text: 05/12/2026 14:18:01 Inspection échouée 3 points
    - button "1 cible(s) 05/12/2026 14:05:56 Inspection échouée 3 points":
      - strong: 1 cible(s)
      - text: 05/12/2026 14:05:56 Inspection échouée 3 points
    - button "1 cible(s) 02/12/2026 17:11:03 Inspection échouée 2 points":
      - strong: 1 cible(s)
      - text: 02/12/2026 17:11:03 Inspection échouée 2 points
    - button "2 cible(s) 02/12/2026 16:55:47 Mission terminée 6 points":
      - strong: 2 cible(s)
      - text: 02/12/2026 16:55:47 Mission terminée 6 points
    - button "Toute la résidence 02/12/2026 16:17:15 Plan prêt 1628 points":
      - strong: Toute la résidence
      - text: 02/12/2026 16:17:15 Plan prêt 1628 points
    - button "Toute la résidence 02/12/2026 14:42:32 Plan prêt 1628 points":
      - strong: Toute la résidence
      - text: 02/12/2026 14:42:32 Plan prêt 1628 points
    - button "Toute la résidence 01/12/2026 14:42:30 Mission terminée 1628 points":
      - strong: Toute la résidence
      - text: 01/12/2026 14:42:30 Mission terminée 1628 points
    - button "Toute la résidence 01/12/2026 14:24:04 Inspection échouée 1628 points":
      - strong: Toute la résidence
      - text: 01/12/2026 14:24:04 Inspection échouée 1628 points
    - button "1 cible(s) 01/12/2026 08:26:56 Mission terminée 112 points":
      - strong: 1 cible(s)
      - text: 01/12/2026 08:26:56 Mission terminée 112 points
    - button "1 cible(s) 30/11/2026 11:45:58 Inspection échouée 112 points":
      - strong: 1 cible(s)
      - text: 30/11/2026 11:45:58 Inspection échouée 112 points
    - button "1 cible(s) 29/11/2026 16:42:47 Mission terminée 112 points":
      - strong: 1 cible(s)
      - text: 29/11/2026 16:42:47 Mission terminée 112 points
    - button "1 cible(s) 29/11/2026 16:30:39 Mission terminée 3 points":
      - strong: 1 cible(s)
      - text: 29/11/2026 16:30:39 Mission terminée 3 points
    - button "1 cible(s) 29/11/2026 16:21:43 Mission terminée 4 points":
      - strong: 1 cible(s)
      - text: 29/11/2026 16:21:43 Mission terminée 4 points
    - button "1 cible(s) 29/11/2026 16:08:31 Mission terminée 4 points":
      - strong: 1 cible(s)
      - text: 29/11/2026 16:08:31 Mission terminée 4 points
    - button "1 cible(s) 29/11/2026 15:16:17 Inspection échouée 112 points":
      - strong: 1 cible(s)
      - text: 29/11/2026 15:16:17 Inspection échouée 112 points
    - button "1 cible(s) 29/11/2026 15:04:42 Mission terminée 4 points":
      - strong: 1 cible(s)
      - text: 29/11/2026 15:04:42 Mission terminée 4 points
    - button "2 cible(s) 29/11/2026 14:40:28 Mission terminée 7 points":
      - strong: 2 cible(s)
      - text: 29/11/2026 14:40:28 Mission terminée 7 points
    - button "2 cible(s) 29/11/2026 14:28:30 Mission terminée 7 points":
      - strong: 2 cible(s)
      - text: 29/11/2026 14:28:30 Mission terminée 7 points
    - button "1 cible(s) 29/11/2026 13:56:27 Plan prêt 28 points":
      - strong: 1 cible(s)
      - text: 29/11/2026 13:56:27 Plan prêt 28 points
    - button "1 cible(s) 29/11/2026 13:15:35 Mission terminée 84 points":
      - strong: 1 cible(s)
      - text: 29/11/2026 13:15:35 Mission terminée 84 points
    - button "1 cible(s) 28/11/2026 22:29:38 Mission terminée 84 points":
      - strong: 1 cible(s)
      - text: 28/11/2026 22:29:38 Mission terminée 84 points
    - button "2 cible(s) 28/11/2026 21:18:28 Inspection échouée 28 points":
      - strong: 2 cible(s)
      - text: 28/11/2026 21:18:28 Inspection échouée 28 points
    - button "1 cible(s) 28/11/2026 21:07:25 Arrêtée par l’opérateur 30 points":
      - strong: 1 cible(s)
      - text: 28/11/2026 21:07:25 Arrêtée par l’opérateur 30 points
    - button "2 cible(s) 28/11/2026 20:52:11 Mission terminée 28 points":
      - strong: 2 cible(s)
      - text: 28/11/2026 20:52:11 Mission terminée 28 points
    - button "1 cible(s) 28/11/2026 17:08:49 Inspection échouée 84 points":
      - strong: 1 cible(s)
      - text: 28/11/2026 17:08:49 Inspection échouée 84 points
- contentinfo: © 2026 Résidia Votre patrimoine, en confiance.
```

# Test source

```ts
  1  | import { test, expect } from "@playwright/test";
  2  | import fs from "node:fs";
  3  | import { login } from "./saada-helpers";
  4  | test("exécuteur indisponible : état affiché et actions désactivées", async ({ page }) => {
  5  |   await login(page);
  6  |   await page.goto("/app/inspections");
> 7  |   await expect(page.getByText("L’exécuteur WSL est hors ligne. L’inspection ne peut pas être lancée.")).toBeVisible({ timeout: 20_000 });
     |                                                                                                         ^ Error: expect(locator).toBeVisible() failed
  8  |   await page.getByRole("radio", { name: /Bâtiments/ }).click();
  9  |   await page.locator(".saada-target-list label").filter({ has: page.locator("strong", { hasText: /^Bâtiment A$/ }) }).locator("input").check();
  10 |   await expect(page.getByRole("button", { name: "Calculer le plan", exact: true })).toBeDisabled();
  11 |   fs.mkdirSync("../docs/validation/saada_app_audit_20261128", { recursive: true });
  12 |   await page.screenshot({ path: "../docs/validation/dernieres_simulations_20261129/executeur-hors-ligne.png" });
  13 | });
  14 | 
```