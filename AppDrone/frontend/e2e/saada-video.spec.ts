import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { login, sessionToken } from "./saada-helpers";

// Flight video in AppDrone: explicit state per run, playback in the page,
// download, and no video ever announced for a run without a checked file.
const withVideo = process.env.VIDEO_MISSION_ID || "";
const without = process.env.NO_VIDEO_MISSION_ID || "";
const evidenceDir = process.env.VIDEO_EVIDENCE_DIR || "test-results/evidence/dernieres_simulations_20261129";

test("vidéo disponible : lecture et téléchargement", async ({ page }) => {
  test.skip(!withVideo, "VIDEO_MISSION_ID requis");
  test.setTimeout(5 * 60_000);
  await login(page);
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${withVideo}"]`).click();
  const panel = page.getByTestId("run-video").first();
  await expect(panel).toHaveAttribute("data-state", "available", { timeout: 60_000 });
  await expect(panel).toContainText("Vidéo disponible");
  await panel.getByRole("button", { name: "Lire la vidéo" }).click();
  const video = panel.locator("video");
  await expect(video).toBeVisible({ timeout: 120_000 });
  // The element must really decode: metadata loaded and frames playable.
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.readyState), { timeout: 60_000 }).toBeGreaterThanOrEqual(1);
  const info = await video.evaluate(async (v: HTMLVideoElement) => {
    v.muted = true; v.currentTime = Math.min(30, v.duration / 2);
    await new Promise(r => v.addEventListener("seeked", r, { once: true }));
    return { duration: v.duration, width: v.videoWidth, height: v.videoHeight, error: v.error?.code ?? null };
  });
  console.log("VIDEO", JSON.stringify(info));
  expect(info.error).toBeNull();
  expect(info.duration).toBeGreaterThan(10);
  expect(info.width).toBe(640);
  await panel.scrollIntoViewIfNeeded();
  await page.screenshot({ path: path.join(evidenceDir, `video-${withVideo.slice(0, 8)}.png`) });
  const download = await (await page.request.get(`/api/saada/missions/${withVideo}/runs/${(await panel.innerText()).match(/full_inspection_\d+_\d+_\d+/)![0]}/video?download=true`,
    { headers: { Authorization: `Bearer ${await sessionToken(page)}` } }));
  expect(download.status()).toBe(200);
  expect(download.headers()["content-disposition"]).toContain("attachment");
  expect((await download.body()).length).toBeGreaterThan(100_000);
});

test("run sans vidéo : état explicite, jamais annoncé disponible", async ({ page }) => {
  test.skip(!without, "NO_VIDEO_MISSION_ID requis");
  await login(page);
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${without}"]`).click();
  const panel = page.getByTestId("run-video").first();
  await expect(panel).toBeVisible({ timeout: 60_000 });
  await expect(panel).not.toHaveAttribute("data-state", "available");
  await expect(panel.getByRole("button", { name: "Lire la vidéo" })).toHaveCount(0);
  console.log("NO_VIDEO", (await panel.innerText()).replace(/\s+/g, " "));
});

test("vidéo refusée à un client (API directe)", async ({ page }) => {
  test.skip(!withVideo, "VIDEO_MISSION_ID requis");
  await login(page, "yasmine@residia.demo");
  const run = fs.readdirSync("/home/amine/Project/Autonomous-Drone-Inspection/rosbags").find(() => false);
  const r = await page.request.get(`/api/saada/missions/${withVideo}/runs/full_inspection_20261129_160836_39890/video`,
    { headers: { Authorization: `Bearer ${await sessionToken(page)}` } });
  expect(r.status()).toBe(403);
  void run;
});
