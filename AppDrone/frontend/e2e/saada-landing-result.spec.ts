import { test, expect } from "@playwright/test";
import path from "node:path";

test("Saada : consulter le retour confirmé du vol demandé depuis le navigateur",async({page})=>{
  test.setTimeout(120000);
  await page.goto("/connexion");
  await page.getByRole("button",{name:"Administrateur",exact:true}).click();
  await page.getByRole("button",{name:"Se connecter",exact:true}).click();
  await expect(page.getByRole("heading",{name:/Bonjour,/})).toBeVisible();
  await page.goto("/app/saada");
  await expect(page.locator(".saada-history-row").first()).toBeVisible({timeout:60000});
  await page.locator(".saada-history-row").first().click();
  await expect(page.getByText("Atterrissage de repli au H confirmé",{exact:true})).toBeVisible({timeout:60000});
  await expect(page.getByText(/Repli au H · 0\.00 m du centre/)).toBeVisible();
  await expect(page.getByText("Inspection interrompue",{exact:true})).toBeVisible();
  await page.locator(".saada-tech summary").click();
  await expect(page.locator(".saada-tech pre")).toContainText("operator_requested_return_to_H");
  const evidence=process.env.SAADA_EVIDENCE_DIR||"/tmp/saada-browser-evidence";
  await page.screenshot({path:path.join(evidence,"05-arret-retour-h.png"),fullPage:true});
},);
