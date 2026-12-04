import { describe, expect, it } from "vitest";
import {
  boxFromDrag, boxStyle, CLASS_COLOR, confirmationDetail, DEFECT_CLASSES, estimateDays, estimateDuration, estimateMinutes, estimateRequests,
  photoTitle, reviewLabel, stateLabel, stateTone, uncertaintyLabel,
} from "../ai";

describe("analyse intelligente helpers", () => {
  it("maps normalised boxes to clamped CSS percentages", () => {
    expect(boxStyle({ x: 0.1, y: 0.2, w: 0.3, h: 0.4 })).toEqual({ left: "10%", top: "20%", width: "30%", height: "40%" });
    const clipped = boxStyle({ x: 0.9, y: 0.95, w: 0.5, h: 0.5 });
    expect(parseFloat(clipped.width)).toBeCloseTo(10);
    expect(parseFloat(clipped.height)).toBeCloseTo(5);
  });
  it("turns a drag into a normalised box in any direction, refusing tiny ones", () => {
    expect(boxFromDrag({ x: 300, y: 150 }, { x: 100, y: 50 }, 1000, 500)).toEqual({ x: 0.1, y: 0.1, w: 0.2, h: 0.2 });
    expect(boxFromDrag({ x: -50, y: -10 }, { x: 2000, y: 900 }, 1000, 500)).toEqual({ x: 0, y: 0, w: 1, h: 1 });
    expect(boxFromDrag({ x: 10, y: 10 }, { x: 12, y: 40 }, 1000, 500)).toBeNull();
    expect(boxFromDrag({ x: 0, y: 0 }, { x: 10, y: 10 }, 0, 500)).toBeNull();
  });
  it("estimates requests and duration from the configured limits", () => {
    expect(estimateRequests("standard", 10)).toBe("10");
    expect(estimateRequests("detailed", 10)).toBe("40");
    expect(estimateRequests("adaptive", 10)).toBe("10 à 30");
    const limits = { limits: { requests_per_minute: 20, tokens_per_minute: 7000, daily_requests: 800, estimated_tokens_per_request: 3348 } };
    expect(estimateMinutes("standard", 10, limits)).toBe(5); // 2 requests/min under the token ceiling
    expect(estimateMinutes("detailed", 1, limits)).toBe(2);
    expect(estimateDays("standard", 10, limits)).toBe(0);
    expect(estimateDuration("standard", 10, limits)).toBe("environ 5 min");
    // Groq free tier: 190 000 tokens/day ≈ 56 requests of 3 348 tokens.
    const daily = { limits: { ...limits.limits, daily_tokens: 190000 } };
    expect(estimateDays("standard", 1628, daily)).toBe(30);
    expect(estimateDays("detailed", 14, daily)).toBe(0);
    expect(estimateDuration("detailed", 100, daily)).toBe("environ 8 jours (plafond journalier du fournisseur)");
  });
  it("labels states, tones, uncertainty and reviews without inventing values", () => {
    expect(stateLabel("no_defect")).toBe("Aucun défaut visible");
    expect(stateTone("defects_found")).toBe("danger");
    expect(stateLabel("inconnu")).toBe("inconnu");
    expect(stateTone("inconnu")).toBe("neutral");
    expect(uncertaintyLabel(null)).toBe("non indiquée");
    expect(uncertaintyLabel("high")).toBe("élevée");
    expect(reviewLabel("pending")).toBe("À examiner");
  });
  it("gives every class a distinct colour", () => {
    expect(new Set(DEFECT_CLASSES.map((c) => CLASS_COLOR[c])).size).toBe(DEFECT_CLASSES.length);
  });
  it("builds a short photo title and reads the confirmation request", () => {
    expect(photoTitle({ name: "x.jpg", building_ref: "SAADA-PREVIEW-42-B01", facade_ref: "SAADA-PREVIEW-42-B01-FAC2", floor_ref: "SAADA-PREVIEW-42-B01-E03", point_sample: "0.0625" }))
      .toBe("B01 · FAC2 · E03 · 6 %");
    expect(confirmationDetail({ code: "confirmation_required", photos: 30, estimated_requests: [30, 30], message: "m" })?.photos).toBe(30);
    expect(confirmationDetail("texte")).toBeNull();
    expect(confirmationDetail({ code: "autre" })).toBeNull();
  });
});
