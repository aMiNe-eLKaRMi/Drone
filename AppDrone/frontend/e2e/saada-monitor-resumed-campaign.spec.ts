import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const missionId=process.env.SAADA_RESUME_MISSION_ID||"c880868e-7eb0-4d77-8a2b-c7fb931100ed";
const simulatorRoot=process.env.SIMULATOR_ROOT||"/home/amine/Project/Autonomous-Drone-Inspection";
const missionDir=path.join(simulatorRoot,"rosbags/app_missions",missionId);
const checkpointPath=path.join(missionDir,"checkpoint.json");
const evidenceDir=process.env.SAADA_EVIDENCE_DIR||"test-results/evidence/saada_resume_campaign_20261120";
fs.mkdirSync(evidenceDir,{recursive:true});
function hostPath(value:string){
  const prefix="/home/uas/rosbags/";
  return value.startsWith(prefix)?path.join(simulatorRoot,"rosbags",value.slice(prefix.length)):value;
}

function envValue(name:string){
  if(process.env[name])return process.env[name]!;
  const file=path.resolve(process.cwd(),"../.env");
  const line=fs.existsSync(file)?fs.readFileSync(file,"utf8").split(/\r?\n/).find(x=>x.startsWith(`${name}=`)):undefined;
  return line?line.slice(name.length+1).trim().replace(/^['"]|['"]$/g,""):"";
}

test("Suivre la reprise c880 dans AppDrone jusqu’à la première nouvelle photo importée",async({page})=>{
  test.setTimeout(35*60_000);
  const password=envValue("DEMO_PASSWORD");expect(password).toBeTruthy();
  const checkpoint=JSON.parse(fs.readFileSync(checkpointPath,"utf8"));
  const migration=checkpoint.camera_profile_migration;
  expect(migration?.verified_checkpoint_points_before_migration).toBe(155);
  const original=JSON.parse(fs.readFileSync(migration.original_checkpoint_backup,"utf8"));
  expect(original.completed).toHaveLength(155);
  const oldImages=new Set(original.observations.map((item:any)=>item.image));
  const plan=JSON.parse(fs.readFileSync(path.join(missionDir,"plan.json"),"utf8"));
  const done=new Set<string>(original.completed);
  const first=plan.waypoints.find((w:any)=>!done.has(JSON.stringify([w.building_id,w.facade_id,w.floor_ref??null,Number(Number(w.sample).toFixed(8))])));
  const firstPlannedKey=JSON.stringify([first.building_id,first.facade_id,first.floor_ref??null,Number(Number(first.sample).toFixed(8))]);

  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill("admin@residia.demo");
  await page.getByLabel("Mot de passe",{exact:true}).fill(password);
  await page.getByRole("button",{name:"Se connecter",exact:true}).click();
  await expect(page.getByRole("heading",{name:/Bonjour,/})).toBeVisible({timeout:30_000});
  const treeResponse=page.waitForResponse(response=>response.url().includes("/api/saada/tree"),{timeout:30_000});
  await page.goto("/app/inspections");
  const tree=await (await treeResponse).json();
  expect(tree.imported).toBe(true);
  await expect(page.getByRole("heading",{name:"Mission en cours"})).toBeVisible({timeout:30_000});
  const history=await page.evaluate(async()=>{
    const token=sessionStorage.getItem("residia.session");
    const response=await fetch("/api/saada/missions",{headers:token?{Authorization:`Bearer ${token}`}:{}});
    return {status:response.status,rows:await response.json()};
  });
  expect(history.status).toBe(200);
  const rowIndex=history.rows.findIndex((item:any)=>item.mission_id===missionId);
  expect(rowIndex).toBeGreaterThanOrEqual(0);
  await page.locator(".saada-history-row").nth(rowIndex).click();
  await expect(page.getByText("Mission en cours",{exact:false})).toBeVisible();

  let found:any;
  await expect.poll(()=>{
    const current=JSON.parse(fs.readFileSync(checkpointPath,"utf8"));
    found=current.observations.find((item:any)=>!oldImages.has(item.image));
    return current.completed.length;
  },{timeout:30*60_000,intervals:[5_000,10_000]}).toBeGreaterThan(155);
  const runDir=hostPath(found.run),imagePath=hostPath(found.image),sidecarPath=hostPath(found.sidecar);
  const sortiePlan=JSON.parse(fs.readFileSync(path.join(runDir,"coverage_plan.json"),"utf8"));
  expect(sortiePlan.sortie.selected_keys).toContain(found.coverage_key);
  expect(done.has(found.coverage_key),"the new capture must belong to a previously pending point").toBe(false);
  expect(fs.existsSync(imagePath)).toBeTruthy();
  expect(fs.existsSync(sidecarPath)).toBeTruthy();
  console.log(`APPDRONE_RESUMED_CAPTURE mission=${missionId} first_planned=${firstPlannedKey} first_new_capture=${found.coverage_key} run=${path.basename(runDir)} image=${imagePath}`);

  const token=await page.evaluate(()=>sessionStorage.getItem("residia.session"));
  await expect.poll(async()=>{
    const response=await page.request.get(`/api/saada/missions/${missionId}`,{headers:token?{Authorization:`Bearer ${token}`}:{}});
    const state=await response.json();
    const run=state.executor?.runs?.find((item:any)=>item.run_id===path.basename(found.run));
    return !!run?.frames?.some((frame:any)=>frame.name===path.basename(imagePath));
  },{timeout:20*60_000,intervals:[5_000,10_000]}).toBeTruthy();

  const card=page.locator(`.saada-gallery .saada-photo-card[data-run-id="${path.basename(runDir)}"][data-capture-name="${path.basename(imagePath)}"]`);
  await expect(card).toBeVisible({timeout:30_000});
  await page.screenshot({path:path.join(evidenceDir,"03-premiere-nouvelle-photo-en-galerie.png"),fullPage:true});
  await card.click();
  const dialog=page.getByRole("dialog",{name:"Détail de la capture"});
  await expect(dialog).toBeVisible();
  await expect(dialog.locator("img")).toBeVisible();
  await page.screenshot({path:path.join(evidenceDir,"04-detail-premiere-photo.png"),fullPage:true});
  const progress=JSON.parse(fs.readFileSync(checkpointPath,"utf8"));
  console.log(`APPDRONE_GALLERY_CAPTURE mission=${missionId} progress=${progress.completed.length}/1628 landing_or_flight_status=${(await page.locator(".saada-tech").textContent())?.slice(0,180)}`);
});
