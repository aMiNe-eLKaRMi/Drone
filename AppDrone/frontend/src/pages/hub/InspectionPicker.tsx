import { useEffect, useMemo, useState } from "react";
import { Search, X } from "lucide-react";
import { api } from "../../api";
import type { ApartmentRef, BuildingRef } from "../../hub";
import { apartmentList, fmtDate, typeLabel } from "../../hub";
import { EmptyState, Pill, Skeleton } from "./ui";

export type Candidate = {
  id: number; reference: string; title: string; date: string | null; state: string; state_label: string;
  confirmed: number; available: number; buildings: BuildingRef[]; apartments: ApartmentRef[];
  clients: { id: number; name: string }[]; types: string[];
};

/** Modal listing validated inspections whose confirmed anomalies can still receive an intervention. */
export function InspectionPicker({ onClose, onConfirm }: { onClose: () => void; onConfirm: (c: Candidate) => void }) {
  const [rows, setRows] = useState<Candidate[] | null>(null);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");
  const [building, setBuilding] = useState("");
  const [apartment, setApartment] = useState("");
  const [chosen, setChosen] = useState<number | null>(null);

  useEffect(() => {
    api<Candidate[]>("/hub/intervention-candidates")
      .then((r) => setRows(r.filter((c) => c.available > 0)))
      .catch((e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);

  const matches = (c: Candidate, skip?: "building" | "apartment") => {
    const needle = q.trim().toLowerCase();
    if (needle && !`${c.reference} ${c.title}`.toLowerCase().includes(needle)) return false;
    if (skip !== "building" && building && !c.buildings.some((b) => String(b.id) === building)) return false;
    if (skip !== "apartment" && apartment && !c.apartments.some((a) => String(a.id) === apartment)) return false;
    return true;
  };
  const list = useMemo(() => (rows || []).filter((c) => matches(c)), [rows, q, building, apartment]); // eslint-disable-line react-hooks/exhaustive-deps
  // Filter options are built from the candidates that match the other criteria.
  const buildings = useMemo(() => {
    const m = new Map<number, string>();
    (rows || []).filter((c) => matches(c, "building")).forEach((c) => c.buildings.forEach((b) => m.set(b.id, b.code || b.name)));
    return [...m].sort((a, b) => a[1].localeCompare(b[1], "fr", { numeric: true }));
  }, [rows, q, apartment]); // eslint-disable-line react-hooks/exhaustive-deps
  const apartments = useMemo(() => {
    const m = new Map<number, string>();
    (rows || []).filter((c) => matches(c, "apartment")).forEach((c) => c.apartments.forEach((a) => m.set(a.id, `${a.building_code} · ${a.code}`)));
    return [...m].sort((a, b) => a[1].localeCompare(b[1], "fr", { numeric: true }));
  }, [rows, q, building]); // eslint-disable-line react-hooks/exhaustive-deps
  const selected = list.find((c) => c.id === chosen) || null;

  return (
    <div className="hx-modal-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="hx-modal hx-modal-wide hx-picker" role="dialog" aria-modal="true" aria-labelledby="picker-title">
        <header className="hx-modal-head">
          <div>
            <span className="hx-kicker">Nouvelle intervention</span>
            <h2 id="picker-title">Choisir une inspection</h2>
            <p>Inspections validées dont des anomalies confirmées ne sont pas encore traitées.</p>
          </div>
          <button className="icon-btn" aria-label="Fermer" onClick={onClose}><X size={20} /></button>
        </header>
        <div className="hx-picker-filters" role="search">
          <label className="hx-search">
            <Search size={16} aria-hidden />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Rechercher une inspection…" aria-label="Rechercher une inspection" />
          </label>
          <label className="hx-filter"><span>Bâtiment</span>
            <select aria-label="Bâtiment" value={building} onChange={(e) => setBuilding(e.target.value)}>
              <option value="">Tous les bâtiments</option>
              {buildings.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select></label>
          <label className="hx-filter"><span>Appartement</span>
            <select aria-label="Appartement" value={apartment} onChange={(e) => setApartment(e.target.value)}>
              <option value="">Tous les appartements</option>
              {apartments.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select></label>
        </div>
        <div className="hx-modal-body">
          {error && <div className="hx-alert hx-alert-error" role="alert">{error}</div>}
          {!rows ? <Skeleton rows={3} height={70} /> : !list.length ? (
            <EmptyState icon={<Search size={24} />} title="Aucune inspection disponible"
              text={rows.length ? "Aucune inspection ne correspond à la recherche." : "Validez une inspection comportant des anomalies confirmées pour planifier une intervention."} />
          ) : (
            <div className="hx-pick-list" role="radiogroup" aria-label="Inspections disponibles">
              <p className="hx-help" aria-live="polite">{list.length} inspection{list.length > 1 ? "s" : ""} disponible{list.length > 1 ? "s" : ""}</p>
              {list.map((c) => (
                <label key={c.id} className={`hx-pick-row ${chosen === c.id ? "is-on" : ""}`} data-inspection-id={c.id}>
                  <input type="radio" name="inspection" checked={chosen === c.id} onChange={() => setChosen(c.id)} aria-label={`${c.reference} — ${c.title}`} />
                  <span>
                    <strong>{c.title} <Pill tone={c.state === "published" ? "forest" : "green"}>{c.state_label}</Pill></strong>
                    <small>{c.reference}{c.date ? ` · ${fmtDate(c.date)}` : ""} · Bâtiment{c.buildings.length > 1 ? "s" : ""} {c.buildings.map((b) => b.code || b.name).join(", ")}
                      {c.apartments.length ? ` · ${apartmentList(c.apartments)}` : ""}</small>
                    <small>{c.available} anomalie{c.available > 1 ? "s" : ""} à traiter{c.available < c.confirmed ? ` (sur ${c.confirmed} confirmées)` : ""} · {c.types.map(typeLabel).join(", ")}
                      {` · ${c.clients.length} client${c.clients.length > 1 ? "s" : ""}`}</small>
                  </span>
                </label>
              ))}
            </div>
          )}
        </div>
        <footer className="hx-modal-foot">
          <button className="btn btn-ghost" onClick={onClose}>Annuler</button>
          <button className="btn btn-primary" disabled={!selected} onClick={() => selected && onConfirm(selected)}>Confirmer l’inspection</button>
        </footer>
      </div>
    </div>
  );
}
