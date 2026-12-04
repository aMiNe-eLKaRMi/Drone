import { describe, expect, it, vi } from "vitest";

// naming.ts imports the API client; the tree is injected with setSaadaTree.
vi.mock("../api", () => ({ api: vi.fn(() => Promise.resolve({ buildings: [] })) }));
import { buildingCode, partLabel, placeLabel, setSaadaTree } from "../naming";

const REF = "SAADA-PREVIEW-42";

describe("Saada short names (display only; references never change)", () => {
  it("falls back to the migration rule B01 -> A when the tree is not loaded", () => {
    expect(buildingCode(`${REF}-B01`)).toBe("A");
    expect(buildingCode(`${REF}-B16`)).toBe("P");
    expect(buildingCode("not-a-saada-ref")).toBeNull();
    expect(buildingCode(null)).toBeNull();
  });

  it("derives the apartment code as floor x 4 + index", () => {
    expect(placeLabel(`${REF}-B03-E00-A01`)).toBe("C1");
    expect(placeLabel(`${REF}-B03-E01-A02`)).toBe("C6");
    expect(placeLabel(`${REF}-B01-E03-A04`)).toBe("A16");
  });

  it("labels buildings, facades, floors and the roof", () => {
    expect(placeLabel(`${REF}-B03`)).toBe("Bâtiment C");
    expect(placeLabel(`${REF}-B03-FAC2`)).toBe("Bâtiment C · Façade 2");
    expect(placeLabel(`${REF}-B03-E01`)).toBe("Bâtiment C · Étage 1");
    expect(placeLabel(`${REF}-B03-TOIT`)).toBe("Bâtiment C · Toiture");
    expect(partLabel(`${REF}-B03-FAC2`)).toBe("Façade 2");
    expect(placeLabel("", "à confirmer")).toBe("à confirmer");
    expect(placeLabel("free text")).toBe("free text");
  });

  it("prefers codes from the loaded tree and keeps earlier entries", () => {
    setSaadaTree({ buildings: [{ reference: `${REF}-B03`, code: "Z", apartments: [{ reference: `${REF}-B03-E01-A01`, code: "Z9" }],
      facades: [{ reference: `${REF}-B03-FAC1`, name: "Façade Nord" }] }] });
    expect(buildingCode(`${REF}-B03`)).toBe("Z");
    expect(placeLabel(`${REF}-B03-E01-A01`)).toBe("Z9");
    expect(placeLabel(`${REF}-B03-FAC1`)).toBe("Bâtiment Z · Façade Nord");
    setSaadaTree({ buildings: [] });           // a client sees only part of the tree
    expect(placeLabel(`${REF}-B03-E01-A01`)).toBe("Z9");
    setSaadaTree(undefined);                   // ignored, no crash
    expect(buildingCode(`${REF}-B03`)).toBe("Z");
  });
});
