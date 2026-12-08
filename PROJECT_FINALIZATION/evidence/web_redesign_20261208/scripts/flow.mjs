// usage: node flow.mjs <base> <email> <WxH> <script.mjs>  — script exports default async (page, shot, log)
import { createRequire } from "node:module";
import fs from "node:fs";
const require = createRequire("/home/amine/Project/Drone/AppDrone/frontend/package.json");
const { chromium } = require("@playwright/test");
const [base, email, size, script] = process.argv.slice(2);
const [w, h] = size.split("x").map(Number);
const pw = (fs.readFileSync("/home/amine/Project/Drone/AppDrone/.env","utf8").match(/^DEMO_PASSWORD=(.*)$/m)||[])[1]?.trim().replace(/^['"]|['"]$/g,"");
const cache = `/tmp/claude-1000/s/148709592196/scratchpad/tok_${base.replace(/\W/g,"_")}_${email.replace(/\W/g,"_")}`;
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: w, height: h } });
const errors = [];
page.on("pageerror", e => errors.push("pageerror " + e.message));
page.on("console", m => { if (m.type() === "error") errors.push("console " + m.text()); });
page.on("response", r => { if (r.status() >= 400 && r.url().includes("/api/")) errors.push(`http ${r.status()} ${r.url()}`); });
let token = fs.existsSync(cache) ? fs.readFileSync(cache, "utf8") : "";
if (token) { const me = await page.request.get(base + "/api/auth/me", { headers: { Authorization: `Bearer ${token}` } }); if (!me.ok()) token = ""; }
if (!token) {
  const r = await page.request.post(base + "/api/auth/login", { data: { email, password: pw } });
  if (!r.ok()) { console.log("login failed", r.status(), await r.text()); process.exit(1); }
  token = (await r.json()).access_token; fs.writeFileSync(cache, token, { mode: 0o600 });
}
await page.goto(base + "/connexion");
await page.evaluate(t => sessionStorage.setItem("residia.session", t), token);
const outdir = "/tmp/claude-1000/s/148709592196/scratchpad/shots/flow"; fs.mkdirSync(outdir, { recursive: true });
const shot = async (n, full=false) => { await page.screenshot({ path: `${outdir}/${n}.png`, fullPage: full });
  const ov = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1); if (ov) console.log("OVERFLOW-X", n); console.log("shot", n); };
const api = async (method, path, data) => { const r = await page.request.fetch(base + "/api" + path, { method, data, headers: { Authorization: `Bearer ${token}` } }); return [r.status(), await r.json().catch(() => null)]; };
const mod = await import(script);
try { await mod.default({ page, shot, log: console.log, base, api }); } catch (e) { console.log("FLOW ERROR", e.message); await shot("error"); }
if (errors.length) console.log("ERRORS\n" + [...new Set(errors)].join("\n"));
await browser.close();
