# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: audit-all-pages.spec.ts >> audit : toutes les pages du rôle admin
- Location: e2e/audit-all-pages.spec.ts:27:3

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByRole('heading', { name: /Bonjour,/ })
Expected: visible
Timeout: 30000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" getByRole('heading', { name: /Bonjour,/ }) with timeout 30000ms
  - waiting for getByRole('heading', { name: /Bonjour,/ })

```

```yaml
- complementary:
  - img
  - text: résidia.
  - img
  - text: L’immobilier, dans la durée.
  - heading "Chaque adresse mérite toute votre attention." [level=1]
  - paragraph: Un espace commun pour suivre vos biens, entretenir la confiance et voir plus loin.
  - text: GESTION IMMOBILIÈRE & MAINTENANCE Depuis le premier jour.
- main:
  - img
  - heading "Bienvenue chez vous." [level=2]
  - paragraph: Connectez-vous pour prendre soin de votre patrimoine.
  - text: Adresse email
  - textbox "Adresse email":
    - /placeholder: vous@exemple.ma
    - text: admin@residia.demo
  - text: Mot de passe
  - textbox "Mot de passe Afficher le mot de passe":
    - /placeholder: Votre mot de passe
    - text: DemoResidia2026!
  - button "Afficher le mot de passe":
    - img
  - link "Mot de passe oublié ?":
    - /url: /mot-de-passe-oublie
  - alert: Trop de tentatives. Réessayez dans 15 minutes.
  - button "Se connecter":
    - text: Se connecter
    - img
  - img
  - text: Un accès personnel. Des informations protégées. © 2026 Résidia · Votre patrimoine, en confiance.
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
> 23 |   await expect(page.getByRole("heading", { name: /Bonjour,/ })).toBeVisible({ timeout: 30_000 });
     |                                                                 ^ Error: expect(locator).toBeVisible() failed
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
  79 |     expect(problems, "problèmes détectés").toEqual([]);
  80 |   });
  81 | }
  82 | 
```