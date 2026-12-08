// usage: node shot.mjs <base> <email> <outdir> <WxH> path1 path2 ...
import { createRequire } from "node:module";
import fs from "node:fs";
const require = createRequire("/home/amine/Project/Drone/AppDrone/frontend/package.json");
const { chromium } = require("@playwright/test");
const [base, email, out, size, ...paths] = process.argv.slice(2);
const [w, h] = size.split("x").map(Number);
const pw = process.env.PROD_ACCOUNTS
  ? fs.readFileSync(process.env.PROD_ACCOUNTS, "utf8").split("\n").map(l => l.split("\t")).find(c => c[0] === email)?.[2]?.trim()
  : (fs.readFileSync("/home/amine/Project/Drone/AppDrone/.env","utf8").match(/^DEMO_PASSWORD=(.*)$/m)||[])[1]?.trim().replace(/^['"]|['"]$/g,"");
const cache = `/tmp/claude-1000/s/148709592196/scratchpad/tok_${base.replace(/\W/g,"_")}_${email.replace(/\W/g,"_")}`;
fs.mkdirSync(out, { recursive: true });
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
for (const p of paths) {
  errors.length = 0;
  await page.goto(base + p, { waitUntil: "networkidle" }).catch(e => errors.push("goto " + e.message));
  await page.waitForTimeout(1200);
  const name = `${email.split("@")[0]}_${p.replace(/\W+/g, "_")}_${w}.png`;
  await page.screenshot({ path: `${out}/${name}`, fullPage: !process.env.VIEWPORT });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  console.log(name, overflow ? "OVERFLOW-X" : "", errors.slice(0, 5).join(" | "));
}
console.log("TOKEN_OK");
await browser.close();
