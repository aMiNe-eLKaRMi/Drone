# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: audit-all-pages.spec.ts >> audit : toutes les pages du rôle client
- Location: e2e/audit-all-pages.spec.ts:27:3

# Error details

```
Error: problèmes détectés

expect(received).toEqual(expected) // deep equality

- Expected  - 1
+ Received  + 5

- Array []
+ Array [
+   "tablet /app/inspections · 26 cellule(s) de tableau hors de l’écran",
+   "tablet /app/reports · 13 cellule(s) de tableau hors de l’écran",
+   "tablet /app/interventions · 26 cellule(s) de tableau hors de l’écran",
+ ]
```

# Page snapshot

```yaml
- generic [ref=f24e3]:
  - complementary [ref=f24e4]:
    - link "résidia." [ref=f24e5] [cursor=pointer]:
      - /url: /app
    - button "Fermer le menu" [ref=f24e13] [cursor=pointer]
    - generic [ref=f24e23]:
      - text: Résidia Immobilier
      - generic [ref=f24e24]: Client
    - navigation [ref=f24e27]:
      - link "Tableau de bord" [ref=f24e28] [cursor=pointer]:
        - /url: /app
      - generic [ref=f24e35]:
        - generic [ref=f24e36]: SUIVI DE MON LOGEMENT
        - link "Mes biens" [ref=f24e37] [cursor=pointer]:
          - /url: /app/apartments
        - link "Inspections" [ref=f24e42] [cursor=pointer]:
          - /url: /app/inspections
        - link "Rapports" [ref=f24e47] [cursor=pointer]:
          - /url: /app/reports
      - generic [ref=f24e53]:
        - generic [ref=f24e54]: MES DEMANDES
        - link "Mes signalements" [ref=f24e55] [cursor=pointer]:
          - /url: /app/tickets
        - link "Interventions" [ref=f24e60] [cursor=pointer]:
          - /url: /app/interventions
        - link "Demandes de reprise" [ref=f24e64] [cursor=pointer]:
          - /url: /app/reopens
      - generic [ref=f24e69]:
        - generic [ref=f24e70]: MON ESPACE
        - link "Mon profil" [ref=f24e71] [cursor=pointer]:
          - /url: /app/profil
    - generic [ref=f24e76]:
      - generic [ref=f24e77]:
        - paragraph [ref=f24e81]:
          - text: Un patrimoine suivi.
          - strong [ref=f24e82]: Une confiance durable.
        - generic [ref=f24e83]: À vos côtés, chaque jour.
      - button "YE Yasmine El Amrani Client" [ref=f24e84] [cursor=pointer]:
        - generic [ref=f24e85]: YE
        - generic [ref=f24e86]:
          - strong [ref=f24e87]: Yasmine El Amrani
          - generic [ref=f24e88]: Client
      - button "Se déconnecter" [ref=f24e92] [cursor=pointer]
  - generic [ref=f24e96]:
    - banner [ref=f24e97]:
      - generic [ref=f24e98]:
        - button "Ouvrir le menu" [ref=f24e99] [cursor=pointer]
        - strong [ref=f24e101]: Mon profil
      - generic [ref=f24e102]:
        - link "0 notifications non lues" [ref=f24e103] [cursor=pointer]:
          - /url: /app/notifications
        - link "YE" [ref=f24e107] [cursor=pointer]:
          - /url: /app/profil
    - main [ref=f24e108]:
      - generic [ref=f24e110]:
        - generic [ref=f24e111]: MON ESPACE
        - heading "Mon profil" [level=1] [ref=f24e112]
        - paragraph [ref=f24e113]: Vos informations personnelles et la sécurité de votre compte.
      - generic [ref=f24e114]:
        - generic [ref=f24e115]: YE
        - generic [ref=f24e116]:
          - heading "Yasmine El Amrani" [level=2] [ref=f24e117]
          - paragraph [ref=f24e118]: yasmine@residia.demo
        - generic [ref=f24e119]: Client
      - generic [ref=f24e123]:
        - generic [ref=f24e124]:
          - generic [ref=f24e126]:
            - heading "Informations personnelles" [level=2] [ref=f24e127]
            - paragraph [ref=f24e128]: L’email d’identification est géré par votre administrateur.
          - generic [ref=f24e129]:
            - generic [ref=f24e130]:
              - text: Nom complet
              - textbox "Nom complet" [ref=f24e131]: Yasmine El Amrani
            - generic [ref=f24e132]:
              - text: Adresse email
              - textbox "Adresse email" [disabled] [ref=f24e133]: yasmine@residia.demo
            - generic [ref=f24e134]:
              - text: Téléphone
              - textbox "Téléphone" [ref=f24e135]: +212 661 000 201
            - button "Enregistrer" [ref=f24e136] [cursor=pointer]
        - generic [ref=f24e141]:
          - generic [ref=f24e143]:
            - heading "Modifier mon mot de passe" [level=2] [ref=f24e144]
            - paragraph [ref=f24e145]: La modification vous déconnectera de toutes vos sessions.
          - generic [ref=f24e146]:
            - generic [ref=f24e147]:
              - text: Mot de passe actuel
              - textbox "Mot de passe actuel" [ref=f24e148]
            - generic [ref=f24e149]:
              - text: Nouveau mot de passe
              - textbox "Nouveau mot de passe" [ref=f24e150]:
                - /placeholder: 12 caractères minimum
            - generic [ref=f24e151]:
              - text: Confirmer le nouveau mot de passe
              - textbox "Confirmer le nouveau mot de passe" [ref=f24e152]
            - button "Modifier le mot de passe" [ref=f24e153] [cursor=pointer]
    - contentinfo [ref=f24e157]:
      - generic [ref=f24e158]: © 2026 Résidia
      - generic [ref=f24e159]: Votre patrimoine, en confiance.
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