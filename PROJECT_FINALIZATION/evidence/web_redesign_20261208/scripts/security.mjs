// Cancellation scenario + permission checks (API and direct URLs) on the isolated stack.
import { createRequire } from "node:module";
import fs from "node:fs";
const require = createRequire("/home/amine/Project/Drone/AppDrone/frontend/package.json");
const { chromium } = require("@playwright/test");
const BASE = "http://localhost:8081";
const pw = (fs.readFileSync("/home/amine/Project/Drone/AppDrone/.env","utf8").match(/^DEMO_PASSWORD=(.*)$/m)||[])[1]?.trim().replace(/^['"]|['"]$/g,"");
const OUT = "/tmp/claude-1000/s/148709592196/scratchpad/shots/security"; fs.mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch(); const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const tokens = {};
async function token(email) { if (tokens[email]) return tokens[email];
  const cache = `/tmp/claude-1000/s/148709592196/scratchpad/tok_${BASE.replace(/\W/g,"_")}_${email.replace(/\W/g,"_")}`;
  let t = fs.existsSync(cache) ? fs.readFileSync(cache, "utf8") : "";
  if (t && !(await page.request.get(BASE + "/api/auth/me", { headers: { Authorization: `Bearer ${t}` } })).ok()) t = "";
  if (!t) { const r = await page.request.post(BASE + "/api/auth/login", { data: { email, password: pw } }); t = (await r.json()).access_token; fs.writeFileSync(cache, t, { mode: 0o600 }); }
  return (tokens[email] = t); }
async function api(email, method, path, data) { const headers = email ? { Authorization: `Bearer ${await token(email)}` } : {};
  const r = await page.request.fetch(BASE + "/api" + path, { method, data, headers }); const ct = r.headers()["content-type"] || "";
  return [r.status(), ct.includes("json") ? await r.json() : null]; }
const results = []; const check = (l, ok, x = "") => { results.push([ok ? "PASS" : "FAIL", l, x]); console.log(ok ? "PASS" : "FAIL", l, x); };
const A = "admin@residia.demo", C = "yasmine@residia.demo", C2 = "mehdi@residia.demo", T1 = "amine@residia.demo", T2 = "nora@residia.demo";
const { INSP, IV } = JSON.parse(fs.readFileSync("/tmp/claude-1000/s/148709592196/scratchpad/shots/scenario/ids.json"));
const notes = async (e) => (await api(e, "GET", "/hub/notifications"))[1].items;

// ---- independent cancellation scenario
const opts = (await api(A, "GET", `/hub/inspections/${INSP}/intervention-options`))[1];
const techs = opts.technicians.filter(t => /Amine/.test(t.name)).map(t => t.id);
const start = new Date(Date.now() + 5 * 86400000); start.setUTCHours(9, 0, 0, 0);
const [cs, created] = await api(A, "POST", "/hub/interventions", { inspection_id: INSP, photo_ids: [opts.anomalies.find(a => a.business_name.startsWith("BL_A13")).id],
  technician_ids: techs, start: start.toISOString(), duration_minutes: 90, instructions: "Contrôle complémentaire du garde-corps.", priority: "high" });
check("second intervention created", cs === 200 || cs === 201, String(cs));
const CX = created.id;
let iv = (await api(T1, "GET", `/hub/interventions/${CX}`))[1];
const [noReason] = await api(T1, "POST", `/hub/interventions/${CX}/status`, { action: "cancel", reason: "", lock_version: iv.lock_version });
check("cancel without reason refused", noReason === 422, String(noReason));
const [shortR] = await api(T1, "POST", `/hub/interventions/${CX}/status`, { action: "cancel", reason: "non", lock_version: iv.lock_version });
check("cancel with too short reason refused", shortR === 422, String(shortR));
const [stale] = await api(T1, "POST", `/hub/interventions/${CX}/status`, { action: "cancel", reason: "Accès impossible", lock_version: iv.lock_version - 1 });
check("stale concurrent change refused", stale === 409, String(stale));
const [otherT] = await api(T2, "POST", `/hub/interventions/${CX}/status`, { action: "cancel", reason: "Accès impossible au bâtiment", lock_version: iv.lock_version });
check("unassigned technician cannot cancel", otherT === 404 || otherT === 403, String(otherT));
// UI cancellation by the assigned technician
await page.goto(BASE + "/connexion"); await page.evaluate(x => sessionStorage.setItem("residia.session", x), await token(T1));
await page.goto(BASE + `/app/interventions/${CX}`, { waitUntil: "networkidle" });
await page.getByRole("button", { name: /^Annuler$/ }).click(); await page.waitForTimeout(400);
const confirmBtn = page.getByRole("button", { name: /Confirmer l’annulation/ });
check("UI: confirm disabled without reason", await confirmBtn.isDisabled());
await page.locator(".hx-modal textarea").fill("Accès à la façade impossible : échafaudage du voisin non démonté.");
await page.screenshot({ path: `${OUT}/cancel_modal.png` });
await confirmBtn.click(); await page.waitForTimeout(1200); await page.screenshot({ path: `${OUT}/cancelled.png` });
iv = (await api(A, "GET", `/hub/interventions/${CX}`))[1];
check("cancelled with reason", iv.status === "cancelled" && /échafaudage/.test(iv.cancellation_reason), iv.status);
check("cancelled never late", iv.late === false);
check("history records reason", iv.history.some(h => h.new === "cancelled" && /échafaudage/.test(h.reason)));
check("admin notified of cancellation", (await notes(A)).some(n => n.link === `/app/interventions/${CX}` && n.category === "intervention_cancelled"));
check("client notified of cancellation", (await notes(C)).some(n => n.link === `/app/interventions/${CX}` && n.category === "intervention_cancelled"));
const [restart] = await api(T1, "POST", `/hub/interventions/${CX}/status`, { action: "start", lock_version: iv.lock_version });
check("no transition from cancelled", restart === 409, String(restart));

// ---- permissions (API)
const deny = async (label, email, method, path, data, ok = [401, 403, 404]) => { const [s] = await api(email, method, path, data); check(label, ok.includes(s), `${method} ${path} → ${s}`); };
await deny("anonymous: inspections", null, "GET", "/hub/inspections");
await deny("anonymous: photo image", null, "GET", "/hub/photos/1639/image");
await deny("client: photo decision", C, "POST", "/hub/photos/1639/decision", { decision: "no_defect" });
await deny("client: publish", C, "POST", `/hub/inspections/${INSP}/report/publish`);
await deny("client: PDF preview", C, "GET", `/hub/inspections/${INSP}/report/preview`);
await deny("client: video", C, "GET", `/hub/inspections/${INSP}/sorties/1/video`);
await deny("client: associations", C, "POST", "/hub/clients/1/apartments", { apartment_ids: [1] });
await deny("client: create intervention", C, "POST", "/hub/interventions", { inspection_id: INSP, photo_ids: [1639], technician_ids: [1], start: start.toISOString(), duration_minutes: 60 });
await deny("client: reschedule", C, "POST", `/hub/interventions/${IV}/reschedule`, { start: start.toISOString(), duration_minutes: 60 });
await deny("client: technician stats", C, "GET", "/hub/technician/stats");
await deny("other client: intervention", C2, "GET", `/hub/interventions/${IV}`);
await deny("other client: respond", C2, "POST", `/hub/interventions/${IV}/respond`, { response: "accept" });
await deny("other client: photo", C2, "GET", "/hub/photos/1639/image");
await deny("other client: hidden photo of the same inspection", C, "GET", "/hub/photos/1640/image");
await deny("technician: inspection detail", T1, "GET", `/hub/inspections/${INSP}`);
await deny("technician: decision", T1, "POST", "/hub/photos/1639/decision", { decision: "no_defect" });
const t2List = (await api(T2, "GET", "/hub/interventions"))[1];
check("technician list scoped", !t2List.some(i => i.id === CX), `${t2List.length} items`);
await deny("technician: unassigned intervention", T2, "GET", `/hub/interventions/${CX}`);
await deny("technician: respond as client", T1, "POST", `/hub/interventions/${IV}/respond`, { response: "accept" });
await deny("legacy creation endpoint", A, "POST", "/interventions", {}, [410, 422]);
const [own] = await api(C, "GET", "/hub/photos/1639/image?size=thumb"); check("client: own validated photo allowed", own === 200, String(own));
const [techPhoto] = await api(T1, "GET", "/hub/photos/1639/image?size=thumb"); check("technician: photo of own intervention allowed", techPhoto === 200, String(techPhoto));

// ---- direct URLs (UI redirects)
const url = async (email, path, expect) => { await page.goto(BASE + "/connexion"); await page.evaluate(x => sessionStorage.setItem("residia.session", x), await token(email));
  await page.goto(BASE + path, { waitUntil: "networkidle" }); await page.waitForTimeout(500); const p = new URL(page.url()).pathname; check(`URL ${email.split("@")[0]} ${path}`, expect(p), "→ " + p); };
await url(C, "/app/clients", p => p === "/app");
await url(C, "/app/inspections-terrain", p => p === "/app/inspections");
await url(C, "/app/audit", p => p !== "/app/audit");
await url(T1, "/app/inspections", p => p === "/app");
await url(T1, `/app/inspections/${INSP}`, p => p === "/app/interventions");
await url(T1, "/app/clients", p => p === "/app");
await url(A, "/app/anomalies", p => p === "/app/inspections");
await url(A, "/app/analyse-ia", p => p === "/app/inspections");
await url(C2, `/app/interventions/${IV}`, p => true);
check("other client sees an error, not the data", await page.locator(".hx-alert-error").count() > 0 && !(await page.content()).includes("BL_A13_I001"));
await page.screenshot({ path: `${OUT}/other_client_denied.png` });
console.log("\nSUMMARY", results.filter(r => r[0] === "PASS").length, "pass /", results.length);
fs.writeFileSync(`${OUT}/results.json`, JSON.stringify({ CX, results }, null, 1));
await browser.close();
