// Functional/visual audit crawler (30 Nov 2026): for each role, every link of
// the navigation, at desktop and mobile width. Fails on JS errors, CSP
// violations, failed static/API requests, HTTP >= 500 (and unexpected 4xx),
// blank pages and horizontal overflow. Screenshots are kept as evidence.
import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { credential } from "./saada-helpers";

const evidence = process.env.AUDIT_EVIDENCE_DIR || "test-results/audit-all-pages";
const roles = [
  { role: "admin", email: "admin@residia.demo" },
  { role: "client", email: "yasmine@residia.demo" },
  { role: "technicien", email: "amine@residia.demo" },
];
const widths = [{ name: "desktop", width: 1440, height: 900 }, { name: "tablet", width: 820, height: 1180 }, { name: "mobile", width: 390, height: 844 }];

async function signIn(page: Page, email: string) {
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Bonjour,/ })).toBeVisible({ timeout: 30_000 });
}

for (const { role, email } of roles) {
  test(`audit : toutes les pages du rôle ${role}`, async ({ page }) => {
    test.setTimeout(600_000);
    const dir = path.join(evidence, role);
    fs.mkdirSync(dir, { recursive: true });
    const problems: string[] = [];
    let current = "";
    page.on("pageerror", (e) => problems.push(`${current} · pageerror · ${e.message}`));
    page.on("console", (m) => {
      if (m.type() === "error" && !/Failed to load resource: the server responded with a status of 40[134]/.test(m.text()))
        problems.push(`${current} · console.error · ${m.text().slice(0, 300)}`);
    });
    page.on("requestfailed", (r) => {
      const err = r.failure()?.errorText || "";
      if (!/ERR_ABORTED|NS_BINDING_ABORTED/.test(err)) problems.push(`${current} · requestfailed · ${r.url()} ${err}`);
    });
    page.on("response", (r) => {
      if (r.status() >= 500 || (r.status() >= 400 && !/\/api\/auth\/(me|refresh)/.test(r.url())))
        problems.push(`${current} · HTTP ${r.status()} · ${r.request().method()} ${r.url()}`);
    });
    await signIn(page, email);
    const links = await page.locator("nav a[href^='/app'], aside a[href^='/app']").evaluateAll((items) =>
      [...new Set(items.map((a) => (a as HTMLAnchorElement).getAttribute("href")!))]);
    expect(links.length, "la navigation doit proposer des pages").toBeGreaterThan(1);
    const report: any[] = [];
    for (const width of widths) {
      await page.setViewportSize({ width: width.width, height: width.height });
      for (const href of links) {
        current = `${width.name} ${href}`;
        const started = Date.now();
        await page.goto(href);
        await page.waitForLoadState("networkidle", { timeout: 20_000 }).catch(() => problems.push(`${current} · réseau jamais au repos (20 s)`));
        const main = page.locator("main");
        const text = (await main.innerText().catch(() => "")).trim();
        if (text.length < 40) problems.push(`${current} · page quasi vide (${text.length} caractères)`);
        if (/Une erreur est survenue|Something went wrong|undefined|NaN|\[object Object\]/.test(text))
          problems.push(`${current} · texte suspect : ${text.match(/Une erreur est survenue|Something went wrong|undefined|NaN|\[object Object\]/)![0]}`);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        if (overflow > 1) problems.push(`${current} · débordement horizontal ${overflow}px`);
        // ISS-35: content clipped by an inner horizontal scroll (no page overflow).
        const clipped = await page.evaluate(() => [...document.querySelectorAll("main td, main th")]
          .filter((cell) => { const r = cell.getBoundingClientRect(); return r.width > 0 && r.right > window.innerWidth + 1; }).length);
        if (clipped) problems.push(`${current} · ${clipped} cellule(s) de tableau hors de l’écran`);
        const heading = await page.locator("main h1").first().innerText().catch(() => "");
        if (!heading) problems.push(`${current} · aucun titre h1`);
        const unlabeled = await page.locator("main button:visible").evaluateAll((items) => items.filter((b) =>
          !(b.textContent || "").trim() && !b.getAttribute("aria-label") && !b.getAttribute("title")).length);
        if (unlabeled) problems.push(`${current} · ${unlabeled} bouton(s) sans nom accessible`);
        report.push({ width: width.name, href, heading, ms: Date.now() - started, chars: text.length });
        await page.screenshot({ path: path.join(dir, `${width.name}${href.replace(/\//g, "_")}.png`), fullPage: true });
      }
    }
    fs.writeFileSync(path.join(dir, "report.json"), JSON.stringify({ links, report, problems }, null, 2));
    expect(problems, "problèmes détectés").toEqual([]);
  });
}
