import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidence=process.env.SAADA_EVIDENCE_DIR||"/tmp/saada-browser-evidence";
fs.mkdirSync(evidence,{recursive:true});

async function login(page:any){
  await page.goto("/connexion");
  const adminPassword=process.env.E2E_ADMIN_PASSWORD;
  expect(adminPassword,"E2E_ADMIN_PASSWORD must come from the local test environment").toBeTruthy();
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe",{exact:true}).fill(adminPassword!);
  await page.getByRole("button",{name:"Se connecter",exact:true}).click();
  await expect(page.getByRole("heading",{name:/Bonjour,/})).toBeVisible();
}

test("Saada : ouvrir une galerie importée et arrêter le second vol avec retour au H",async({page})=>{
  test.setTimeout(60*60*1000);
  const missionSnapshots:any[]=[];
  page.on("response",async(response)=>{
    if(response.url().includes("/api/saada/missions/")&&!response.url().endsWith("/start")&&!response.url().endsWith("/stop")){
      try{const body=await response.json();if(body?.executor?.runs)missionSnapshots.push(body);}catch{/* réponse non JSON : ignorée */}
    }
  });
  await login(page);
  await page.goto("/app/saada");
  await expect(page.getByText("Disponible",{exact:true})).toBeVisible();

  const history=page.locator(".saada-history-row");
  await expect(history.first()).toBeVisible({timeout:60000});
  let hasGallery=false;
  for(let index=0;index<await history.count();index++){
    await history.nth(index).click();
    if(await page.locator(".saada-photo-card").count()>0){hasGallery=true;break;}
  }
  expect(hasGallery).toBeTruthy();
  await page.locator(".saada-photo-card").first().click();
  await expect(page.getByRole("dialog",{name:"Détail de la capture"})).toBeVisible();
  await page.screenshot({path:path.join(evidence,"03-galerie-photo.png"),fullPage:true});
  await expect(page.getByRole("link",{name:"Préparer le rapport",exact:true})).toBeVisible();
  await page.getByRole("link",{name:"Préparer le rapport",exact:true}).click();
  await expect(page).toHaveURL(/\/app\/inspections/);

  await page.goto("/app/saada");
  await page.getByRole("radio",{name:/Appartements/}).click();
  await page.getByLabel("Bâtiment").selectOption({label:"SAADA-PREVIEW-42-B01"});
  await page.locator(".saada-filters label").filter({hasText:"Étage"}).locator("select").selectOption("0");
  const second=page.locator(".saada-apartment-list label").filter({hasText:"SAADA-PREVIEW-42-B01-E00-A02"});
  await expect(second).toBeVisible();
  const secondCheckbox=second.locator("input[type=checkbox]");
  if(!(await secondCheckbox.isChecked())) await secondCheckbox.check();
  await page.getByRole("button",{name:"Calculer le plan"}).click();
  await expect(page.getByText(/Essai court : 2 point/)).toBeVisible({timeout:180000});
  const startedResponse=page.waitForResponse(r=>r.url().includes("/saada/missions/")&&r.url().endsWith("/start"));
  await page.getByRole("button",{name:"Lancer l’inspection",exact:true}).click();
  const started=await (await startedResponse).json();
  await page.locator(".saada-tech summary").click();
  const flightState=async()=>{try{return JSON.parse(await page.locator(".saada-tech pre").innerText());}catch{return null;}};
  const requestStop=async()=>{
    page.once("dialog",dialog=>dialog.accept());
    await page.getByRole("button",{name:"Arrêter et revenir au H"}).click();
    await expect(page.getByText("Arrêt demandé",{exact:true})).toBeVisible({timeout:15000});
    await expect.poll(async()=>{const s=await flightState();return s?.stop_reason||"";},{timeout:60000,interval:500}).toBe("operator_requested_return_to_H");
  };
  try {
    await expect.poll(async()=>{const s=await flightState();return s?.armed===true&&s?.captured>=1&&s?.phase!=="RETURN_HOME"&&s?.phase!=="LANDING";},{timeout:20*60*1000,interval:500}).toBeTruthy();
  } catch(error) {
    const state=await flightState();
    if(state?.armed===true){await requestStop();await expect.poll(()=>page.locator(".saada-tech pre").innerText().catch(()=>""),{timeout:20*60*1000,interval:1000}).toContain("landed_on_H");}
    throw error;
  }
  await page.screenshot({path:path.join(evidence,"04-suivi-avant-arret.png"),fullPage:true});
  await requestStop();
  await expect(page.getByText("Retour au H",{exact:true}).first()).toBeVisible({timeout:60000});
  await expect.poll(()=>page.locator(".saada-tech pre").innerText().catch(()=>""),{timeout:20*60*1000,interval:1000}).toContain("landed_on_H");
  await expect(page.getByText("Atterrissage de repli au H confirmé",{exact:true})).toBeVisible({timeout:30000});
  await expect.poll(()=>{
    const run=missionSnapshots.at(-1)?.executor?.runs?.[0];
    return run?.run_status?.export==="succeeded"&&run?.mission_summary?.frames_captured===1;
  },{timeout:180000,interval:1000}).toBeTruthy();
  await expect(page.getByText("Inspection interrompue",{exact:true})).toBeVisible({timeout:120000});
  await expect(page.getByText(/Repli au H · \d+\.\d+ m du centre/)).toBeVisible();
  await expect.poll(()=>page.locator(".saada-photo-card").count(),{timeout:120000,interval:1000}).toBeGreaterThan(0);
  await expect.poll(()=>missionSnapshots.at(-1)?.executor?.runs?.length||0,{timeout:120000,interval:1000}).toBe(1);
  await page.screenshot({path:path.join(evidence,"05-arret-retour-h.png"),fullPage:true});
  const finalState=await flightState();
  expect(finalState?.return_result?.status).toBe("landed_on_H");
  expect(finalState?.return_result?.horizontal_error_m).toBeLessThan(0.5);
  expect(finalState?.captured).toBeGreaterThan(0);
  expect((await page.locator(".saada-tech").innerText())).toContain(started.mission_id);
},);
