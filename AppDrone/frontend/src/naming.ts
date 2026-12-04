import { useEffect, useState } from "react";
import { api } from "./api";

// Short display names for Saada places. Stable references (SAADA-PREVIEW-42-…)
// stay the identifiers sent to the API and the simulator; only the text shown
// to users changes: « Bâtiment J · Façade 2 · Étage 1 », « J5 ».

type Names = {
  building: Map<string, string>;   // building reference -> code (J)
  apartment: Map<string, string>;  // apartment reference -> code (J5)
  facade: Map<string, string>;     // facade zone reference -> "Façade 2"
};

let names: Names = { building: new Map(), apartment: new Map(), facade: new Map() };
let loading: Promise<void> | null = null;
const listeners = new Set<() => void>();

export function setSaadaTree(tree: any) {
  if (!tree?.buildings) return;
  const next: Names = { building: new Map(), apartment: new Map(), facade: new Map() };
  for (const b of tree.buildings) {
    if (b.code) next.building.set(b.reference, b.code);
    for (const a of b.apartments || []) if (a.code) next.apartment.set(a.reference, a.code);
    for (const f of b.facades || []) next.facade.set(f.reference, f.name || f.reference);
  }
  // Keep entries learned earlier (a client sees only part of the tree).
  for (const key of ["building", "apartment", "facade"] as const)
    for (const [k, v] of names[key]) if (!next[key].has(k)) next[key].set(k, v);
  names = next;
  listeners.forEach((fn) => fn());
}

function ensureLoaded() {
  if (!loading) loading = api<any>("/saada/tree").then(setSaadaTree).catch(() => undefined);
  return loading;
}

/** Re-render when the Saada inventory names become available. */
export function useSaadaNames() {
  const [, setVersion] = useState(0);
  useEffect(() => {
    const fn = () => setVersion((v) => v + 1);
    listeners.add(fn);
    void ensureLoaded();
    return () => { listeners.delete(fn); };
  }, []);
}

const SAADA = /^(.*-B(\d{2}))(?:-(FAC(\d+)|TOIT|E(\d{2}))(?:-A(\d{2}))?)?$/;

function fallbackBuildingCode(number: number) {
  // Same rule as migration dd0105 for Saada: B01 -> A, B02 -> B, …
  return number >= 1 && number <= 26 ? String.fromCharCode(64 + number) : `B${number}`;
}

export function buildingCode(ref?: string | null) {
  if (!ref) return null;
  const known = names.building.get(ref);
  if (known) return known;
  const m = SAADA.exec(ref);
  return m ? fallbackBuildingCode(Number(m[2])) : null;
}

/** « Bâtiment J », « Bâtiment J · Façade 2 », « Bâtiment J · Étage 1 », or « J5 ». */
export function placeLabel(ref?: string | null, fallback = "") {
  if (!ref) return fallback;
  const apt = names.apartment.get(ref);
  if (apt) return apt;
  const m = SAADA.exec(ref);
  if (!m) return ref;
  const code = buildingCode(m[1]) || m[1];
  if (m[6]) {
    // Apartment reference not in the visible tree: building + position.
    const floor = Number(m[5] ?? 0), index = Number(m[6]);
    return `${code}${floor * 4 + index}`;
  }
  if (m[4]) return `Bâtiment ${code} · ${names.facade.get(ref) || `Façade ${Number(m[4])}`}`;
  if (m[3] === "TOIT") return `Bâtiment ${code} · Toiture`;
  if (m[5] !== undefined) return `Bâtiment ${code} · Étage ${Number(m[5])}`;
  return `Bâtiment ${code}`;
}

/** Facade or floor alone, without repeating the building. */
export function partLabel(ref?: string | null, fallback = "") {
  const full = placeLabel(ref, fallback);
  return full.includes(" · ") ? full.split(" · ").slice(1).join(" · ") : full;
}
