// P9 (4 Dec 2026): the 3D view must release its memory. Opens and leaves the
// Saada 3D page 20 times WITHOUT reloading the document (in-app links, the
// only case where a leak can accumulate), with zoom/rotate, and measures the
// JS heap after a forced GC through CDP. WebGL contexts are counted too. Fails if the heap keeps growing beyond 25 % after
// the first stabilised visit. Evidence: test-results/3d-memory.json.
import { test, expect } from "@playwright/test";
import fs from "node:fs";
import { login } from "./saada-helpers";

test("vue 3D : mémoire stable sur 20 ouvertures", async ({ page }) => {
  test.setTimeout(900_000);
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("HeapProfiler.enable");
  const heap = async () => {
    await cdp.send("HeapProfiler.collectGarbage");
    const { usedSize } = await cdp.send("Runtime.getHeapUsage");
    return Math.round(usedSize / 1048576 * 10) / 10;
  };
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    (window as any).__webgl = 0;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, type: string, ...rest: any[]) {
      const context = original.call(this, type as any, ...rest);
      if (context && /webgl/.test(type) && !(this as any).__counted) {
        (this as any).__counted = true; (window as any).__webgl++;
        ((window as any).__contexts ||= []).push(context);
      }
      return context;
    } as any;
  });
  const warnings: string[] = [];
  page.on("console", (m) => { if (/Too many active WebGL contexts|CONTEXT_LOST/i.test(m.text())) warnings.push(m.text().slice(0, 120)); });
  await login(page);
  const navigate = async (href: string) => {
    await page.locator(`nav a[href='${href}'], aside a[href='${href}']`).first().click();
    await page.waitForURL((url) => url.pathname === href);
  };
  const samples: { visit: number; heap_mb: number; dom_nodes: number; webgl_created: number; live_contexts: number; live_canvases: number }[] = [];
  for (let visit = 1; visit <= 20; visit++) {
    await navigate("/app/saada");
    await expect(page.locator(".saada-model-loading")).toHaveCount(0, { timeout: 90_000 });
    await expect(page.locator(".saada-view-canvas canvas")).toBeVisible();
    for (let i = 0; i < 3; i++) {
      await page.getByRole("button", { name: "Zoomer", exact: true }).click();
      await page.getByRole("button", { name: "Tourner à droite" }).click();
    }
    await navigate("/app");
    await expect(page.getByRole("heading", { name: /Bonjour,|^Mes biens$/ })).toBeVisible();
    const dom = await page.evaluate(() => ({ nodes: document.getElementsByTagName("*").length,
      created: (window as any).__webgl,
      live_contexts: ((window as any).__contexts || []).filter((c: any) => !c.isContextLost()).length,
      canvases: document.querySelectorAll("canvas").length }));
    samples.push({ visit, heap_mb: await heap(), dom_nodes: dom.nodes, webgl_created: dom.created, live_contexts: dom.live_contexts, live_canvases: dom.canvases });
  }
  fs.mkdirSync("test-results", { recursive: true });
  fs.writeFileSync("test-results/3d-memory.json", JSON.stringify({ samples, warnings }, null, 1));
  const reference = samples[2].heap_mb;
  const last = samples[samples.length - 1].heap_mb;
  expect(await page.evaluate(() => performance.navigation.type), "no reload").toBe(0);
  expect(samples[samples.length - 1].live_canvases, "3D canvas removed when leaving").toBe(0);
  expect(samples[samples.length - 1].live_contexts, "WebGL contexts released").toBe(0);
  expect(warnings, "no WebGL context eviction").toEqual([]);
  expect(last, `heap ${JSON.stringify(samples.map(s => s.heap_mb))}`).toBeLessThan(reference * 1.25);
});
