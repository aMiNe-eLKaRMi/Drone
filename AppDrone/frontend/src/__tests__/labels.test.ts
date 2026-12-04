import { describe, expect, it } from "vitest";
import { dateFr, initials, label, labels, numberFr, statusOptions } from "../labels";

describe("labels", () => {
  it("translates known values and keeps unknown ones verbatim", () => {
    expect(label("to_review")).toBe("À examiner");
    expect(label("valeur_inconnue")).toBe("valeur_inconnue");
  });

  it("has a French label for every status the UI offers", () => {
    for (const [resource, values] of Object.entries(statusOptions))
      for (const value of values)
        expect(labels[value], `${resource}.${value}`).toBeTruthy();
  });

  it("formats dates in UTC for timestamps and at noon for plain dates", () => {
    // A plain date must not shift to the previous day in any time zone.
    expect(dateFr("2026-11-30", { day: "2-digit", month: "2-digit", year: "numeric" })).toBe("30/11/2026");
    // A naive backend timestamp is UTC, an explicit offset is kept.
    expect(dateFr("2026-11-30T12:00:00", { timeZone: "UTC", hour: "2-digit" })).toContain("12");
    expect(dateFr("2026-11-30T12:00:00+02:00", { timeZone: "UTC", hour: "2-digit" })).toContain("10");
    expect(dateFr(null)).toBe("À définir");
  });

  it("builds initials and French numbers", () => {
    expect(initials("nora  el amrani")).toBe("NE");
    expect(initials()).toBe("");
    expect(numberFr(1234567).replace(/\s/g, " ")).toBe("1 234 567");
  });
});
