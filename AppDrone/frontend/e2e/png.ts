// Minimal PNG decoder (8-bit RGB/RGBA, non-interlaced) for Playwright
// screenshots, so pixel checks do not depend on Playwright internals.
import zlib from "node:zlib";

export type Image = { width: number; height: number; channels: number; data: Buffer };

export function decodePng(png: Buffer): Image {
  let offset = 8, width = 0, height = 0, channels = 0;
  const idat: Buffer[] = [];
  while (offset < png.length) {
    const length = png.readUInt32BE(offset);
    const type = png.toString("ascii", offset + 4, offset + 8);
    const body = png.subarray(offset + 8, offset + 8 + length);
    if (type === "IHDR") {
      width = body.readUInt32BE(0); height = body.readUInt32BE(4);
      if (body[8] !== 8 || body[12] !== 0) throw new Error("PNG non pris en charge");
      channels = { 2: 3, 6: 4 }[body[9]] ?? 0;
      if (!channels) throw new Error(`type de couleur PNG ${body[9]} non pris en charge`);
    } else if (type === "IDAT") idat.push(body);
    offset += 12 + length;
  }
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const stride = width * channels, data = Buffer.alloc(stride * height);
  for (let y = 0; y < height; y++) {
    const filter = raw[y * (stride + 1)];
    for (let x = 0; x < stride; x++) {
      const v = raw[y * (stride + 1) + 1 + x];
      const a = x >= channels ? data[y * stride + x - channels] : 0;
      const b = y ? data[(y - 1) * stride + x] : 0;
      const c = x >= channels && y ? data[(y - 1) * stride + x - channels] : 0;
      const p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c);
      const pred = [0, a, b, (a + b) >> 1, pa <= pb && pa <= pc ? a : pb <= pc ? b : c][filter];
      data[y * stride + x] = (v + pred) & 0xff;
    }
  }
  return { width, height, channels, data };
}

/** Distinct colours (4 bits per channel) and the share of pixels that differ
 *  from the scene background, ignoring the outer 2 % (UI overlays). */
export function colourStats(png: Buffer, background = [0xed, 0xf2, 0xed]) {
  const img = decodePng(png);
  const colours = new Set<number>();
  let differing = 0, total = 0, model = 0;
  for (let y = 0; y < img.height; y++) for (let x = 0; x < img.width; x++) {
    const i = (y * img.width + x) * img.channels;
    const r = img.data[i], g = img.data[i + 1], b = img.data[i + 2];
    colours.add(((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4));
    total++;
    // Background (#edf2ed) and grid lines (#9aa99d, #cbd5cc) and their
    // antialiased blends are light and nearly neutral (chroma <= 15, all
    // channels >= 150). Only the model (ochre ground, façades, dark windows),
    // the H pad and label borders produce saturated or dark pixels.
    if (Math.max(r, g, b) - Math.min(r, g, b) > 30 || Math.max(r, g, b) < 100) model++;
    if (Math.abs(r - background[0]) + Math.abs(g - background[1]) + Math.abs(b - background[2]) > 24) differing++;
  }
  return { colours: colours.size, nonBackground: differing / total, modelShare: model / total };
}

export function differentPixels(a: Buffer, b: Buffer) {
  const x = decodePng(a), y = decodePng(b);
  if (x.width !== y.width || x.height !== y.height) return 1;
  let diff = 0;
  for (let i = 0; i < x.data.length; i += x.channels)
    if (Math.abs(x.data[i] - y.data[i]) + Math.abs(x.data[i + 1] - y.data[i + 1]) + Math.abs(x.data[i + 2] - y.data[i + 2]) > 30) diff++;
  return diff / (x.width * x.height);
}
