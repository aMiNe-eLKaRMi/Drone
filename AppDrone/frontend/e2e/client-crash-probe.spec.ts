import { test } from "@playwright/test";
import { credential } from "./saada-helpers";
for (const [label, viewport] of [["desktop", { width: 1440, height: 1000 }], ["mobile", { width: 390, height: 844 }]] as const) {
  test(`client login ${label}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    const errors: string[] = [];
    page.on("pageerror", e => errors.push("PAGEERROR " + e.message + " " + (e.stack || "").split("\n").slice(0, 12).join(" | ")));
    page.on("console", m => { if (m.type() === "error") errors.push("CONSOLE " + m.text()); });
    await page.goto("/connexion");
    await page.getByLabel("Adresse email").fill(process.env.PROBE_EMAIL || "yasmine@residia.demo");
    await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
    await page.getByRole("button", { name: "Se connecter", exact: true }).click();
    await page.waitForTimeout(5000);
    console.log(label, "URL", page.url(), "H1", await page.locator("h1").allInnerTexts());
    for (const e of errors) console.log(label, e.slice(0, 2500));
  });
}
