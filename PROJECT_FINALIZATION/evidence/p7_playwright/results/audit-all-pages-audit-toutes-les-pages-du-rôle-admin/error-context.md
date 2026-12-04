# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: audit-all-pages.spec.ts >> audit : toutes les pages du rôle admin
- Location: e2e/audit-all-pages.spec.ts:27:3

# Error details

```
Error: problèmes détectés

expect(received).toEqual(expected) // deep equality

- Expected  - 1
+ Received  + 6

- Array []
+ Array [
+   "tablet /app/reports · 39 cellule(s) de tableau hors de l’écran",
+   "tablet /app/clients · 13 cellule(s) de tableau hors de l’écran",
+   "tablet /app/interventions · 26 cellule(s) de tableau hors de l’écran",
+   "tablet /app/audit · 39 cellule(s) de tableau hors de l’écran",
+ ]
```

# Page snapshot

```yaml
- generic [ref=f33e3]:
  - complementary [ref=f33e4]:
    - link "résidia." [ref=f33e5] [cursor=pointer]:
      - /url: /app
    - button "Fermer le menu" [ref=f33e13] [cursor=pointer]
    - generic [ref=f33e23]:
      - text: Résidia Immobilier
      - generic [ref=f33e24]: Administrateur
    - navigation [ref=f33e27]:
      - link "Tableau de bord" [ref=f33e28] [cursor=pointer]:
        - /url: /app
      - generic [ref=f33e35]:
        - generic [ref=f33e36]: RÉSIDENCE
        - link "Résidence Saada" [ref=f33e37] [cursor=pointer]:
          - /url: /app/saada
      - generic [ref=f33e43]:
        - generic [ref=f33e44]: INSPECTIONS & RÉSULTATS
        - link "Inspections" [ref=f33e45] [cursor=pointer]:
          - /url: /app/inspections
        - link "Inspections terrain" [ref=f33e50] [cursor=pointer]:
          - /url: /app/inspections-terrain
        - link "Anomalies" [ref=f33e55] [cursor=pointer]:
          - /url: /app/anomalies
        - link "Rapports" [ref=f33e61] [cursor=pointer]:
          - /url: /app/reports
      - generic [ref=f33e67]:
        - generic [ref=f33e68]: CLIENTS & INTERVENTIONS
        - link "Clients" [ref=f33e69] [cursor=pointer]:
          - /url: /app/clients
        - link "Techniciens" [ref=f33e76] [cursor=pointer]:
          - /url: /app/technicians
        - link "Interventions" [ref=f33e80] [cursor=pointer]:
          - /url: /app/interventions
      - generic [ref=f33e84]:
        - generic [ref=f33e85]: MON ESPACE
        - link "Journal d’activité" [ref=f33e86] [cursor=pointer]:
          - /url: /app/audit
        - link "Mon profil" [ref=f33e90] [cursor=pointer]:
          - /url: /app/profil
    - generic [ref=f33e95]:
      - generic [ref=f33e96]:
        - paragraph [ref=f33e100]:
          - text: Un patrimoine suivi.
          - strong [ref=f33e101]: Une confiance durable.
        - generic [ref=f33e102]: À vos côtés, chaque jour.
      - button "LB Lina Benali Administrateur" [ref=f33e103] [cursor=pointer]:
        - generic [ref=f33e104]: LB
        - generic [ref=f33e105]:
          - strong [ref=f33e106]: Lina Benali
          - generic [ref=f33e107]: Administrateur
      - button "Se déconnecter" [ref=f33e111] [cursor=pointer]
  - generic [ref=f33e115]:
    - banner [ref=f33e116]:
      - generic [ref=f33e117]:
        - button "Ouvrir le menu" [ref=f33e118] [cursor=pointer]
        - strong [ref=f33e120]: Mon profil
      - generic [ref=f33e121]:
        - link "161 notifications non lues" [ref=f33e122] [cursor=pointer]:
          - /url: /app/notifications
        - link "LB" [ref=f33e127] [cursor=pointer]:
          - /url: /app/profil
    - main [ref=f33e128]:
      - generic [ref=f33e130]:
        - generic [ref=f33e131]: MON ESPACE
        - heading "Mon profil" [level=1] [ref=f33e132]
        - paragraph [ref=f33e133]: Vos informations personnelles et la sécurité de votre compte.
      - generic [ref=f33e134]:
        - generic [ref=f33e135]: LB
        - generic [ref=f33e136]:
          - heading "Lina Benali" [level=2] [ref=f33e137]
          - paragraph [ref=f33e138]: admin@residia.demo
        - generic [ref=f33e139]: Administrateur
      - generic [ref=f33e143]:
        - generic [ref=f33e144]:
          - generic [ref=f33e146]:
            - heading "Informations personnelles" [level=2] [ref=f33e147]
            - paragraph [ref=f33e148]: L’email d’identification est géré par votre administrateur.
          - generic [ref=f33e149]:
            - generic [ref=f33e150]:
              - text: Nom complet
              - textbox "Nom complet" [ref=f33e151]: Lina Benali
            - generic [ref=f33e152]:
              - text: Adresse email
              - textbox "Adresse email" [disabled] [ref=f33e153]: admin@residia.demo
            - generic [ref=f33e154]:
              - text: Téléphone
              - textbox "Téléphone" [ref=f33e155]: +212 661 000 101
            - button "Enregistrer" [ref=f33e156] [cursor=pointer]
        - generic [ref=f33e161]:
          - generic [ref=f33e163]:
            - heading "Modifier mon mot de passe" [level=2] [ref=f33e164]
            - paragraph [ref=f33e165]: La modification vous déconnectera de toutes vos sessions.
          - generic [ref=f33e166]:
            - generic [ref=f33e167]:
              - text: Mot de passe actuel
              - textbox "Mot de passe actuel" [ref=f33e168]
            - generic [ref=f33e169]:
              - text: Nouveau mot de passe
              - textbox "Nouveau mot de passe" [ref=f33e170]:
                - /placeholder: 12 caractères minimum
            - generic [ref=f33e171]:
              - text: Confirmer le nouveau mot de passe
              - textbox "Confirmer le nouveau mot de passe" [ref=f33e172]
            - button "Modifier le mot de passe" [ref=f33e173] [cursor=pointer]
      - generic [ref=f33e177]:
        - generic [ref=f33e179]:
          - heading "Liens de développement" [level=2] [ref=f33e180]
          - paragraph [ref=f33e181]: Réservés à l’administrateur en environnement de développement. Aucun mot de passe n’est envoyé.
        - generic [ref=f33e182]: Aucun lien actif. Les nouvelles invitations apparaîtront ici.
    - contentinfo [ref=f33e183]:
      - generic [ref=f33e184]: © 2026 Résidia
      - generic [ref=f33e185]: Votre patrimoine, en confiance.
```

# Test source

```ts
  1  | // Functional/visual audit crawler (30 Nov 2026): for each role, every link of
  2  | // the navigation, at desktop and mobile width. Fails on JS errors, CSP
  3  | // violations, failed static/API requests, HTTP >= 500 (and unexpected 4xx),
  4  | // blank pages and horizontal overflow. Screenshots are kept as evidence.
  5  | import { test, expect, type Page } from "@playwright/test";
  6  | import fs from "node:fs";
  7  | import path from "node:path";
  8  | import { credential } from "./saada-helpers";
  9  | 
  10 | const evidence = process.env.AUDIT_EVIDENCE_DIR || "test-results/audit-all-pages";
  11 | const roles = [
  12 |   { role: "admin", email: "admin@residia.demo" },
  13 |   { role: "client", email: "yasmine@residia.demo" },
  14 |   { role: "technicien", email: "amine@residia.demo" },
  15 | ];
  16 | const widths = [{ name: "desktop", width: 1440, height: 900 }, { name: "tablet", width: 820, height: 1180 }, { name: "mobile", width: 390, height: 844 }];
  17 | 
  18 | async function signIn(page: Page, email: string) {
  19 |   await page.goto("/connexion");
  20 |   await page.getByLabel("Adresse email").fill(email);
  21 |   await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
  22 |   await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  23 |   await expect(page.getByRole("heading", { name: /Bonjour,/ })).toBeVisible({ timeout: 30_000 });
  24 | }
  25 | 
  26 | for (const { role, email } of roles) {
  27 |   test(`audit : toutes les pages du rôle ${role}`, async ({ page }) => {
  28 |     test.setTimeout(600_000);
  29 |     const dir = path.join(evidence, role);
  30 |     fs.mkdirSync(dir, { recursive: true });
  31 |     const problems: string[] = [];
  32 |     let current = "";
  33 |     page.on("pageerror", (e) => problems.push(`${current} · pageerror · ${e.message}`));
  34 |     page.on("console", (m) => {
  35 |       if (m.type() === "error" && !/Failed to load resource: the server responded with a status of 40[134]/.test(m.text()))
  36 |         problems.push(`${current} · console.error · ${m.text().slice(0, 300)}`);
  37 |     });
  38 |     page.on("requestfailed", (r) => {
  39 |       const err = r.failure()?.errorText || "";
  40 |       if (!/ERR_ABORTED|NS_BINDING_ABORTED/.test(err)) problems.push(`${current} · requestfailed · ${r.url()} ${err}`);
  41 |     });
  42 |     page.on("response", (r) => {
  43 |       if (r.status() >= 500 || (r.status() >= 400 && !/\/api\/auth\/(me|refresh)/.test(r.url())))
  44 |         problems.push(`${current} · HTTP ${r.status()} · ${r.request().method()} ${r.url()}`);
  45 |     });
  46 |     await signIn(page, email);
  47 |     const links = await page.locator("nav a[href^='/app'], aside a[href^='/app']").evaluateAll((items) =>
  48 |       [...new Set(items.map((a) => (a as HTMLAnchorElement).getAttribute("href")!))]);
  49 |     expect(links.length, "la navigation doit proposer des pages").toBeGreaterThan(1);
  50 |     const report: any[] = [];
  51 |     for (const width of widths) {
  52 |       await page.setViewportSize({ width: width.width, height: width.height });
  53 |       for (const href of links) {
  54 |         current = `${width.name} ${href}`;
  55 |         const started = Date.now();
  56 |         await page.goto(href);
  57 |         await page.waitForLoadState("networkidle", { timeout: 20_000 }).catch(() => problems.push(`${current} · réseau jamais au repos (20 s)`));
  58 |         const main = page.locator("main");
  59 |         const text = (await main.innerText().catch(() => "")).trim();
  60 |         if (text.length < 40) problems.push(`${current} · page quasi vide (${text.length} caractères)`);
  61 |         if (/Une erreur est survenue|Something went wrong|undefined|NaN|\[object Object\]/.test(text))
  62 |           problems.push(`${current} · texte suspect : ${text.match(/Une erreur est survenue|Something went wrong|undefined|NaN|\[object Object\]/)![0]}`);
  63 |         const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  64 |         if (overflow > 1) problems.push(`${current} · débordement horizontal ${overflow}px`);
  65 |         // ISS-35: content clipped by an inner horizontal scroll (no page overflow).
  66 |         const clipped = await page.evaluate(() => [...document.querySelectorAll("main td, main th")]
  67 |           .filter((cell) => { const r = cell.getBoundingClientRect(); return r.width > 0 && r.right > window.innerWidth + 1; }).length);
  68 |         if (clipped) problems.push(`${current} · ${clipped} cellule(s) de tableau hors de l’écran`);
  69 |         const heading = await page.locator("main h1").first().innerText().catch(() => "");
  70 |         if (!heading) problems.push(`${current} · aucun titre h1`);
  71 |         const unlabeled = await page.locator("main button:visible").evaluateAll((items) => items.filter((b) =>
  72 |           !(b.textContent || "").trim() && !b.getAttribute("aria-label") && !b.getAttribute("title")).length);
  73 |         if (unlabeled) problems.push(`${current} · ${unlabeled} bouton(s) sans nom accessible`);
  74 |         report.push({ width: width.name, href, heading, ms: Date.now() - started, chars: text.length });
  75 |         await page.screenshot({ path: path.join(dir, `${width.name}${href.replace(/\//g, "_")}.png`), fullPage: true });
  76 |       }
  77 |     }
  78 |     fs.writeFileSync(path.join(dir, "report.json"), JSON.stringify({ links, report, problems }, null, 2));
> 79 |     expect(problems, "problèmes détectés").toEqual([]);
     |                                            ^ Error: problèmes détectés
  80 |   });
  81 | }
  82 | 
```