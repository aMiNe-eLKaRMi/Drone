import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { login, sessionToken } from "./saada-helpers";

// Final video validation (8 Dec 2026): a video is "working" only when the
// browser really decodes frames, time advances while playing and stops on
// pause, seeking lands where asked, fullscreen opens, the download is served
// and partial content (HTTP 206) works. Several missions from new flights.
const missions = (process.env.VIDEO_MISSION_IDS || "").split(",").map(s => s.trim()).filter(Boolean);
const evidenceDir = process.env.VIDEO_EVIDENCE_DIR || "test-results/evidence/final_video_20261208";
const deniedAccounts = (process.env.VIDEO_DENIED_ACCOUNTS || "yasmine@residia.demo").split(",").filter(Boolean);

async function openVideo(page: Page, missionId: string) {
  await page.goto("/app/inspections");
  await page.locator(`[data-mission-id="${missionId}"]`).click();
  const panel = page.getByTestId("run-video").first();
  await expect(panel).toHaveAttribute("data-state", "available", { timeout: 60_000 });
  await panel.getByRole("button", { name: "Lire la vidéo" }).click();
  const video = panel.locator("video");
  await expect(video).toBeVisible({ timeout: 120_000 });
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.readyState), { timeout: 60_000 })
    .toBeGreaterThanOrEqual(2);
  const runId = (await panel.innerText()).match(/full_inspection_\d+_\d+_\d+/)?.[0] ?? "";
  return { panel, video, runId };
}

/** Pixel spread of the current frame: a black or uniform frame means nothing was decoded. */
const frameSpread = (v: HTMLVideoElement) => {
  const c = document.createElement("canvas");
  c.width = 64; c.height = 36;
  const g = c.getContext("2d")!;
  g.drawImage(v, 0, 0, 64, 36);
  const d = g.getImageData(0, 0, 64, 36).data;
  let lo = 255, hi = 0;
  for (let i = 0; i < d.length; i += 4) { const y = (d[i] + d[i + 1] + d[i + 2]) / 3; lo = Math.min(lo, y); hi = Math.max(hi, y); }
  return hi - lo;
};

for (const missionId of missions) {
  test(`vidéo ${missionId.slice(0, 8)} : lecture, pause, reprise, déplacement, plein écran, téléchargement`, async ({ page }) => {
    test.setTimeout(6 * 60_000);
    const errors: string[] = [];
    page.on("pageerror", e => errors.push(`pageerror: ${e.message}`));
    page.on("console", m => { if (m.type() === "error") errors.push(`console: ${m.text()}`); });
    await login(page);
    const { panel, video, runId } = await openVideo(page, missionId);
    expect(runId).not.toBe("");

    const meta = await video.evaluate((v: HTMLVideoElement) => ({ duration: v.duration, width: v.videoWidth, height: v.videoHeight, controls: v.controls }));
    expect(meta.duration).toBeGreaterThan(10);
    expect(meta.width).toBe(640);
    expect(meta.height).toBe(360);

    // Play: time advances and frames are decoded.
    await video.evaluate((v: HTMLVideoElement) => { v.muted = true; return v.play(); });
    const t0 = await video.evaluate((v: HTMLVideoElement) => v.currentTime);
    await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime), { timeout: 20_000 }).toBeGreaterThan(t0 + 1);
    const played = await video.evaluate((v: HTMLVideoElement) => ({
      frames: v.getVideoPlaybackQuality().totalVideoFrames, paused: v.paused, error: v.error?.code ?? null }));
    expect(played.paused).toBe(false);
    expect(played.error).toBeNull();
    expect(played.frames).toBeGreaterThan(2);
    expect(await video.evaluate(frameSpread)).toBeGreaterThan(20);

    // Pause: time stops.
    await video.evaluate((v: HTMLVideoElement) => v.pause());
    const tp = await video.evaluate((v: HTMLVideoElement) => v.currentTime);
    await page.waitForTimeout(1500);
    expect(await video.evaluate((v: HTMLVideoElement) => v.paused)).toBe(true);
    expect(await video.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeCloseTo(tp, 2);

    // Resume.
    await video.evaluate((v: HTMLVideoElement) => v.play());
    await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime), { timeout: 20_000 }).toBeGreaterThan(tp + .5);

    // Seek into the second half (progress bar) and decode the frame there.
    const target = Math.floor(meta.duration * .6);
    const seeked = await video.evaluate(async (v: HTMLVideoElement, t: number) => {
      v.pause(); v.currentTime = t;
      await new Promise(r => v.addEventListener("seeked", r, { once: true }));
      return v.currentTime;
    }, target);
    expect(Math.abs(seeked - target)).toBeLessThan(1);
    expect(await video.evaluate(frameSpread)).toBeGreaterThan(20);

    // Fullscreen (trusted click gives the user activation the API requires).
    await video.click();
    const fullscreen = await video.evaluate(async (v: HTMLVideoElement) => {
      await v.requestFullscreen();
      const ok = document.fullscreenElement === v;
      await document.exitFullscreen();
      return ok;
    });
    expect(fullscreen).toBe(true);

    fs.mkdirSync(evidenceDir, { recursive: true });
    await panel.scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(evidenceDir, `video-${missionId.slice(0, 8)}.png`) });

    // Download and partial content.
    const auth = { Authorization: `Bearer ${await sessionToken(page)}` };
    const base = `/api/saada/missions/${missionId}/runs/${runId}/video`;
    const download = await page.request.get(`${base}?download=true`, { headers: auth });
    expect(download.status()).toBe(200);
    expect(download.headers()["content-disposition"]).toContain("attachment");
    expect(download.headers()["content-type"]).toBe("video/mp4");
    const size = (await download.body()).length;
    expect(Number(download.headers()["content-length"])).toBe(size);
    const part = await page.request.get(base, { headers: { ...auth, Range: "bytes=100-1099" } });
    expect(part.status()).toBe(206);
    expect(part.headers()["content-range"]).toBe(`bytes 100-1099/${size}`);
    expect((await part.body()).length).toBe(1000);

    console.log("VIDEO", JSON.stringify({ missionId, runId, ...meta, frames: played.frames, seeked, fullscreen, size }));
    expect(errors, errors.join("\n")).toEqual([]);
  });
}

test("vidéo refusée aux rôles non administrateurs (API directe)", async ({ page }) => {
  test.skip(!missions.length, "VIDEO_MISSION_IDS requis");
  await login(page);
  const { runId } = await openVideo(page, missions[0]);
  for (const email of deniedAccounts) {
    await page.evaluate(() => sessionStorage.clear());
    await login(page, email);
    const r = await page.request.get(`/api/saada/missions/${missions[0]}/runs/${runId}/video`,
      { headers: { Authorization: `Bearer ${await sessionToken(page)}` } });
    expect(r.status(), email).toBe(403);
  }
});
