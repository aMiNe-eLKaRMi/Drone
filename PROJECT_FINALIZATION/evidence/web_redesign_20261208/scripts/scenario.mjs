// Full acceptance scenario on the isolated stack (8081/8001), driven through the UI.
import { createRequire } from "node:module";
import fs from "node:fs";
const require = createRequire("/home/amine/Project/Drone/AppDrone/frontend/package.json");
const { chromium } = require("@playwright/test");
const BASE = process.env.BASE || "http://localhost:8081";
const INSP = Number(process.env.INSP || 367);
const OUT = "/tmp/claude-1000/s/148709592196/scratchpad/shots/" + (process.env.TAG || "scenario"); fs.mkdirSync(OUT, { recursive: true });
const pw = (fs.readFileSync("/home/amine/Project/Drone/AppDrone/.env","utf8").match(/^DEMO_PASSWORD=(.*)$/m)||[])[1]?.trim().replace(/^['"]|['"]$/g,"");
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on("pageerror", e => errors.push("pageerror " + e.message));
page.on("response", r => { if (r.status() >= 500) errors.push(`http ${r.status()} ${r.url()}`); });
const tokens = {};
async function token(email) {
  if (tokens[email]) return tokens[email];
  const cache = `/tmp/claude-1000/s/148709592196/scratchpad/tok_${BASE.replace(/\W/g,"_")}_${email.replace(/\W/g,"_")}`;
  let t = fs.existsSync(cache) ? fs.readFileSync(cache, "utf8") : "";
  if (t && !(await page.request.get(BASE + "/api/auth/me", { headers: { Authorization: `Bearer ${t}` } })).ok()) t = "";
  if (!t) { const r = await page.request.post(BASE + "/api/auth/login", { data: { email, password: pw } });
    if (!r.ok()) throw new Error("login " + email + " " + r.status()); t = (await r.json()).access_token; fs.writeFileSync(cache, t, { mode: 0o600 }); }
  return (tokens[email] = t);
}
async function as(email, path) {
  const t = await token(email);
  await page.goto(BASE + "/connexion"); await page.evaluate(x => sessionStorage.setItem("residia.session", x), t);
  await page.goto(BASE + path, { waitUntil: "networkidle" }); await page.waitForTimeout(600);
}
async function api(email, method, path, data) {
  const r = await page.request.fetch(BASE + "/api" + path, { method, data, headers: { Authorization: `Bearer ${await token(email)}` } });
  const ct = r.headers()["content-type"] || ""; return [r.status(), ct.includes("json") ? await r.json() : await r.body()];
}
let n = 0; const shot = async (name) => { await page.screenshot({ path: `${OUT}/${String(++n).padStart(2, "0")}_${name}.png` }); };
const results = []; const check = (label, ok, extra = "") => { results.push([ok ? "PASS" : "FAIL", label, extra]); console.log(ok ? "PASS" : "FAIL", label, extra); };
const notes = async (email) => (await api(email, "GET", "/hub/notifications"))[1].items;
const ADMIN = "admin@residia.demo", CLIENT = "yasmine@residia.demo", OTHER = "mehdi@residia.demo", T1 = "amine@residia.demo", T2 = "nora@residia.demo";
const local = (days, h) => { const d = new Date(Date.now() + days * 86400000); d.setHours(h, 0, 0, 0);
  const p = x => String(x).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(h)}:00`; };
const before = { client: (await notes(CLIENT)).length, other: (await notes(OTHER)).length, admin: (await notes(ADMIN)).length, t1: (await notes(T1)).length, t2: (await notes(T2)).length };

try {
  // 1. Admin validates the photographs of an existing inspection.
  await as(ADMIN, `/app/inspections/${INSP}`); await shot("admin_inspection_before");
  let detail = (await api(ADMIN, "GET", `/hub/inspections/${INSP}`))[1];
  const [p1, p2, p3] = detail.photos;
  const nameOf = async (id) => (await api(ADMIN, "GET", `/hub/inspections/${INSP}`))[1].photos.find(p => p.id === id).business_name;
  const openPhoto = async (id) => { await page.keyboard.press("Escape"); await page.waitForTimeout(300);
    const name = await nameOf(id); await page.locator(".hx-photo", { hasText: name }).locator(".hx-photo-open").click(); await page.waitForTimeout(700); };
  const setTypes = async (wanted) => { for (const lab of ["Fissure", "Fuite", "Décollement", "Corrosion", "Gonflement"]) {
    const l = page.locator(".hx-type-checks label", { hasText: lab }); const on = await l.locator("input").isChecked();
    if (on !== wanted.includes(lab)) await l.click(); } };
  const decideDefect = async () => { await page.getByRole("button", { name: /Déclarer une anomalie|Confirmer l’anomalie/ }).click(); await page.waitForTimeout(900); };
  const decideNormal = async () => { await page.getByRole("button", { name: /Rejeter l’anomalie|Confirmer : aucune anomalie/ }).click(); await page.waitForTimeout(900); };
  // p1: association corrected to the targeted apartment, then anomaly (crack), then types changed (crack + leakage)
  await openPhoto(p1.id);
  const sel = page.getByLabel("Appartement associé"); const opt = await sel.locator("option", { hasText: "A13" }).first().getAttribute("value");
  if ((await sel.inputValue()) !== opt) { await sel.selectOption(opt); await page.getByRole("button", { name: "Enregistrer" }).click(); await page.waitForTimeout(900); }
  await setTypes(["Fissure"]); await shot("admin_photo1_viewer"); await decideDefect();
  await openPhoto(p1.id); await setTypes(["Fissure", "Fuite"]); await decideDefect();
  // p2: anomaly, then turned to normal (anomaly → normal)
  await openPhoto(p2.id); await setTypes(["Décollement"]); await decideDefect();
  await openPhoto(p2.id); await decideNormal();
  // p3: normal, then anomaly (normal → anomaly)
  await openPhoto(p3.id); await decideNormal();
  await openPhoto(p3.id); await setTypes(["Corrosion"]); await shot("admin_photo3_viewer"); await decideDefect();
  await page.keyboard.press("Escape"); await page.waitForTimeout(500); await shot("admin_inspection_validated");
  detail = (await api(ADMIN, "GET", `/hub/inspections/${INSP}`))[1];
  const byId = Object.fromEntries(detail.photos.map(p => [p.id, p]));
  check("photo renamed after association", /^BL_A13_I\d{3}\.jpg$/.test(byId[p1.id].business_name), byId[p1.id].business_name);
  check("multi-type anomaly", byId[p1.id].effective_status === "defect" && byId[p1.id].effective_types.join() === "crack,leakage", byId[p1.id].effective_types.join());
  check("anomaly → normal", byId[p2.id].effective_status === "no_defect");
  check("normal → anomaly", byId[p3.id].effective_status === "defect");
  check("all photos validated", detail.counts.validated === detail.counts.total, `${detail.counts.validated}/${detail.counts.total}`);
  const hist = (await api(ADMIN, "GET", `/hub/photos/${p2.id}/history`))[1];
  check("history kept (author + date)", hist.length >= 2 && hist.every(h => h.actor && h.at), `${hist.length} events`);
  // 2. PDF generation
  const [ps, pdf] = await api(ADMIN, "GET", `/hub/inspections/${INSP}/report/preview`);
  check("PDF preview generated", ps === 200 && pdf.slice(0, 4).toString() === "%PDF", `${pdf.length} bytes`);
  fs.writeFileSync(`${OUT}/preview.pdf`, pdf);
  // 3. publish through the UI
  await page.reload({ waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Publier le rapport|Publier une nouvelle version/ }).click(); await page.waitForTimeout(1500); await shot("admin_published");
  detail = (await api(ADMIN, "GET", `/hub/inspections/${INSP}`))[1];
  check("report published", !!detail.report.version, `V${detail.report.version}`);
  const cNotes = await notes(CLIENT);
  check("client notified of report", cNotes.slice(0, cNotes.length - before.client).some(x => ["report_available", "inspection_published"].includes(x.category)));
  // client sees inspection and report
  await as(CLIENT, "/app/inspections"); await shot("client_inspections");
  const cl = (await api(CLIENT, "GET", "/hub/inspections"))[1];
  check("client sees published inspection", cl.items.some(i => i.id === INSP));
  const cd = (await api(CLIENT, "GET", `/hub/inspections/${INSP}`))[1];
  check("client sees only validated photos of own unit", cd.photos.length === 1 && cd.photos[0].business_name.startsWith("BL_A13"), cd.photos.map(p => p.business_name).join());
  const rep = cd.reports[0]; const [rs, rpdf] = await api(CLIENT, "GET", `/hub/reports/${rep.id}/pdf`);
  check("client downloads report", rs === 200 && rpdf.slice(0, 4).toString() === "%PDF");
  fs.writeFileSync(`${OUT}/client_report.pdf`, rpdf);
  await as(CLIENT, `/app/inspections/${INSP}`); await shot("client_inspection_detail");
  const [os] = await api(OTHER, "GET", `/hub/inspections/${INSP}`);
  check("other client denied", os === 404, String(os));
  const [osr] = await api(OTHER, "GET", `/hub/reports/${rep.id}/pdf`);
  check("other client denied report", osr === 404 || osr === 403, String(osr));

  // 4. intervention with two technicians
  await as(ADMIN, `/app/inspections/${INSP}`);
  await page.getByRole("button", { name: /Créer une intervention/ }).first().click(); await page.waitForTimeout(1200);
  await page.locator(".hx-pick", { hasText: "BL_A13" }).first().click(); await shot("wizard_step1");
  await page.getByRole("button", { name: /Continuer/ }).click();
  const techRows = page.locator(".hx-pick-row"); const tn = await techRows.count();
  for (let i = 0; i < tn; i++) { const t = await techRows.nth(i).innerText(); if (/Amine|Nora/.test(t)) await techRows.nth(i).click(); }
  await shot("wizard_step2"); await page.getByRole("button", { name: /Continuer/ }).click();
  await page.locator("input[type=datetime-local]").first().fill(local(3, 9));
  await page.locator("textarea").first().fill("Reprise de la fissure en façade, côté appartement A13. Prévoir nacelle.");
  await shot("wizard_step3"); await page.getByRole("button", { name: /Continuer/ }).click(); await shot("wizard_step4");
  await page.getByRole("button", { name: /Enregistrer et envoyer/ }).click(); await page.waitForURL(/\/app\/interventions\/\d+/); await page.waitForTimeout(1000);
  const IV = Number(page.url().split("/").pop()); await shot("admin_intervention_created");
  let iv = (await api(ADMIN, "GET", `/hub/interventions/${IV}`))[1];
  check("intervention created from inspection", iv.inspection?.id === INSP && iv.status === "pending_confirmation", iv.status);
  check("two technicians assigned", iv.technicians.length === 2, iv.technicians.map(t => t.name).join());
  const cN1 = (await notes(CLIENT)).filter(x => x.link === `/app/interventions/${IV}`);
  check("client notified once", cN1.length === 1, String(cN1.length));
  check("non-concerned client not notified", !(await notes(OTHER)).some(x => x.link === `/app/interventions/${IV}`));
  check("both technicians notified", (await notes(T1)).some(x => x.link === `/app/interventions/${IV}`) && (await notes(T2)).some(x => x.link === `/app/interventions/${IV}`));

  // 5. client requests a postponement
  const slotBefore = iv.start;
  await as(CLIENT, `/app/interventions/${IV}`); await shot("client_intervention_proposed");
  await page.getByRole("button", { name: /Demander un report/ }).click();
  await page.locator(".hx-modal textarea").fill("Absente ce jour-là, je serai disponible le lendemain.");
  await page.locator(".hx-modal input[type=datetime-local]").fill(local(4, 14)); await shot("client_postpone_modal");
  await page.locator(".hx-modal").getByRole("button", { name: "Envoyer" }).click(); await page.waitForTimeout(1200); await shot("client_postpone_sent");
  iv = (await api(ADMIN, "GET", `/hub/interventions/${IV}`))[1];
  check("postpone requested; appointment unchanged", iv.status === "postpone_requested" && iv.start === slotBefore, iv.status);
  check("admin notified of postponement", (await notes(ADMIN)).some(x => x.link === `/app/interventions/${IV}` && x.category === "postpone_requested"));
  // 6. admin reschedules
  await as(ADMIN, `/app/interventions/${IV}`); await shot("admin_sees_postpone");
  await page.getByRole("button", { name: /Modifier le rendez-vous/ }).click();
  await page.locator(".hx-modal input[type=datetime-local]").fill(local(4, 14));
  await page.locator(".hx-modal input:not([type])").fill("Report demandé par la cliente");
  await page.locator(".hx-modal").getByRole("button", { name: "Envoyer" }).click(); await page.waitForTimeout(1200); await shot("admin_rescheduled");
  iv = (await api(ADMIN, "GET", `/hub/interventions/${IV}`))[1];
  check("new slot; old responses kept in history", iv.start !== slotBefore && iv.slots.length === 2 && iv.slots.some(s => !s.active && s.responses.some(r => r.response === "postpone_requested")) && iv.status === "pending_confirmation", iv.status);
  check("client notified of new slot", (await notes(CLIENT)).filter(x => x.link === `/app/interventions/${IV}`).length === 2);
  check("technicians notified of new slot", (await notes(T1)).filter(x => x.link === `/app/interventions/${IV}`).length >= 2);
  // 7. client accepts the new slot
  await as(CLIENT, `/app/interventions/${IV}`);
  await page.getByRole("button", { name: /Accepter le rendez-vous/ }).click(); await page.waitForTimeout(1200); await shot("client_accepted");
  iv = (await api(ADMIN, "GET", `/hub/interventions/${IV}`))[1];
  check("planned after acceptance", iv.status === "planned", iv.status);
  // 8. technician starts and completes
  const statsBefore = (await api(T2, "GET", "/hub/technician/stats"))[1];
  await as(T2, "/app"); await shot("tech_dashboard_before");
  await as(T2, `/app/interventions/${IV}`); await shot("tech_intervention");
  check("technician sees the other technician", (await api(T2, "GET", `/hub/interventions/${IV}`))[1].technicians.length === 2);
  await page.getByRole("button", { name: /Démarrer/ }).click(); await page.waitForTimeout(1200); await shot("tech_started");
  await page.getByRole("button", { name: /Marquer comme terminée/ }).click(); await page.waitForTimeout(1200); await shot("tech_completed");
  iv = (await api(ADMIN, "GET", `/hub/interventions/${IV}`))[1];
  check("intervention completed", iv.status === "completed" && !iv.late, iv.status);
  const statsAfter = (await api(T2, "GET", "/hub/technician/stats"))[1];
  check("dashboard refreshed", statsAfter.chart.completed === statsBefore.chart.completed + 1 && statsAfter.total === statsBefore.total, `${statsBefore.chart.completed}→${statsAfter.chart.completed}`);
  await as(T2, "/app"); await shot("tech_dashboard_after");
  check("client notified of completion", (await notes(CLIENT)).some(x => x.link === `/app/interventions/${IV}` && x.category === "intervention_completed"));
  const [late] = await api(T1, "POST", `/hub/interventions/${IV}/status`, { action: "start", lock_version: iv.lock_version });
  check("no transition from completed", late === 409 || late === 422, String(late));
  const [ts] = await api(T1, "POST", `/hub/interventions/${IV}/reschedule`, { start: new Date(Date.now() + 9e8).toISOString(), duration_minutes: 60 });
  check("technician cannot change appointment", ts === 403, String(ts));
  fs.writeFileSync(`${OUT}/ids.json`, JSON.stringify({ INSP, IV }));
} catch (e) { console.log("SCENARIO ERROR", e.stack); await shot("error"); }
console.log("\nSUMMARY", results.filter(r => r[0] === "PASS").length, "pass /", results.length);
if (errors.length) console.log("ERRORS\n" + [...new Set(errors)].join("\n"));
fs.writeFileSync(`${OUT}/results.json`, JSON.stringify(results, null, 1));
await browser.close();
