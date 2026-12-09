import { useEffect, useMemo, useState } from "react";
import { Check, ChevronLeft, ChevronRight, X } from "lucide-react";
import { api, post } from "../../api";
import { useApp } from "../../context";
import type { ApartmentRef, BuildingRef, Photo } from "../../hub";
import { apartmentList, fromLocalInput, toLocalInput, typeLabel } from "../../hub";
import { Skeleton, Thumb } from "./ui";

type Options = {
  inspection: {
    id: number; title: string; reference: string; validated: boolean;
    buildings: BuildingRef[]; apartments: ApartmentRef[]; clients: { id: number; name: string }[]; types: string[];
  };
  anomalies: (Photo & { types: string[]; already_in: string | null; client_count: number })[];
  technicians: { id: number; name: string; specialty: string }[];
};
const STEPS = ["Anomalies", "Techniciens", "Rendez-vous", "Vérification"];

export function InterventionWizard({ inspectionId, onClose, onCreated }: {
  inspectionId: number; onClose: () => void; onCreated: (id: number) => void;
}) {
  const { toast, refresh } = useApp();
  const [options, setOptions] = useState<Options | null>(null);
  const [error, setError] = useState("");
  const [step, setStep] = useState(0);
  const [photos, setPhotos] = useState<number[]>([]);
  const [techs, setTechs] = useState<number[]>([]);
  const [start, setStart] = useState(() => {
    const d = new Date(Date.now() + 3 * 86400000);
    d.setHours(9, 0, 0, 0);
    return toLocalInput(d.toISOString());
  });
  const [mode, setMode] = useState<"duration" | "end">("duration");
  const [duration, setDuration] = useState(120);
  const [end, setEnd] = useState("");
  const [instructions, setInstructions] = useState("");
  const [priority, setPriority] = useState("medium");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Options>(`/hub/inspections/${inspectionId}/intervention-options`).then((o) => {
      setOptions(o);
      // Prefill: every confirmed anomaly not yet handled, when they all belong to one building.
      const free = o.anomalies.filter((a) => !a.already_in);
      if (free.length && new Set(free.map((a) => a.building_id)).size === 1) setPhotos(free.map((a) => a.id));
    }).catch((e: Error) => setError(e.message));
  }, [inspectionId]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);

  const chosen = useMemo(() => options?.anomalies.filter((a) => photos.includes(a.id)) || [], [options, photos]);
  const buildings = new Set(chosen.map((a) => a.building_id));
  const apartments = [...new Set(chosen.filter((a) => a.apartment_code).map((a) => `${a.building_code}·${a.apartment_code}`))];
  const clients = chosen.reduce((n, a) => n + a.client_count, 0);
  const valid = [
    !!options?.inspection.validated && photos.length > 0 && buildings.size === 1,
    techs.length > 0,
    !!start && (mode === "duration" ? duration >= 15 : !!end && new Date(end) > new Date(start)) && new Date(start) > new Date(),
    true,
  ];

  async function submit() {
    setBusy(true);
    try {
      const r = await post<{ id: number; reference: string; clients_notified: number }>("/hub/interventions", {
        inspection_id: inspectionId, photo_ids: photos, technician_ids: techs, start: fromLocalInput(start),
        ...(mode === "duration" ? { duration_minutes: duration } : { end: fromLocalInput(end) }),
        instructions, priority,
      });
      toast(`Intervention ${r.reference} créée · ${techs.length} technicien(s) et ${r.clients_notified} client(s) notifiés.`);
      refresh();
      onCreated(r.id);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="hx-modal-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="hx-modal hx-modal-wide" role="dialog" aria-modal="true" aria-labelledby="wizard-title">
        <header className="hx-modal-head">
          <div>
            <span className="hx-kicker">{options?.inspection.reference}</span>
            <h2 id="wizard-title">Créer une intervention</h2>
            <p>{options?.inspection.title}</p>
          </div>
          <button className="icon-btn" aria-label="Fermer" onClick={onClose}><X size={20} /></button>
        </header>
        <ol className="hx-steps">
          {STEPS.map((s, i) => (
            <li key={s} className={i === step ? "is-current" : i < step ? "is-done" : ""}>
              <span>{i < step ? <Check size={14} /> : i + 1}</span>{s}
            </li>
          ))}
        </ol>
        <div className="hx-modal-body">
          {error && <div className="hx-alert hx-alert-error">{error}</div>}
          {!options ? <Skeleton rows={3} height={70} /> : (
            <>
              {step === 0 && (
                <div>
                  <dl className="hx-wizard-scope" aria-label="Inspection sélectionnée">
                    <div><dt>Inspection</dt><dd>{options.inspection.title}</dd></div>
                    <div><dt>Bâtiments concernés</dt><dd>{options.inspection.buildings.map((b) => b.code || b.name).join(", ") || "—"}</dd></div>
                    <div><dt>Appartements concernés</dt><dd>{options.inspection.apartments.length ? apartmentList(options.inspection.apartments) : "Façade / parties communes"}</dd></div>
                    <div><dt>Anomalies confirmées</dt><dd>{options.anomalies.length}{options.inspection.types.length ? ` · ${options.inspection.types.map(typeLabel).join(", ")}` : ""}</dd></div>
                    <div><dt>Clients concernés</dt><dd>{options.inspection.clients.map((c) => c.name).join(", ") || "Aucun"}</dd></div>
                  </dl>
                  {!options.inspection.validated && <div className="hx-alert hx-alert-warning">Validez l’inspection avant de créer une intervention.</div>}
                  <p className="hx-help">Seules les anomalies confirmées par un administrateur sont proposées. Une intervention concerne un seul bâtiment.</p>
                  {!options.anomalies.length && <p className="hx-muted-line">Aucune anomalie confirmée dans cette inspection.</p>}
                  <div className="hx-pick-grid">
                    {options.anomalies.map((a) => {
                      const on = photos.includes(a.id);
                      const otherBuilding = photos.length > 0 && !on && !buildings.has(a.building_id);
                      return (
                        <label key={a.id} className={`hx-pick ${on ? "is-on" : ""} ${otherBuilding || a.already_in ? "is-muted" : ""}`}>
                          <input type="checkbox" checked={on} disabled={!!a.already_in} aria-label={a.business_name} onChange={() => setPhotos((x) => (on ? x.filter((v) => v !== a.id) : [...x, a.id]))} />
                          <Thumb photoId={a.id} alt={a.business_name} />
                          <span>
                            <strong>{a.business_name}</strong>
                            <small>{a.location}</small>
                            <small>{a.types.map(typeLabel).join(", ")}{a.already_in ? ` · déjà dans ${a.already_in}` : ""}</small>
                          </span>
                        </label>
                      );
                    })}
                  </div>
                  {buildings.size > 1 && <div className="hx-alert hx-alert-warning">Sélectionnez des anomalies d’un même bâtiment.</div>}
                </div>
              )}
              {step === 1 && (
                <div className="hx-pick-list">
                  <p className="hx-help">Sélectionnez un ou plusieurs techniciens. Chacun recevra une notification.</p>
                  {options.technicians.map((t) => {
                    const on = techs.includes(t.id);
                    return (
                      <label key={t.id} className={`hx-pick-row ${on ? "is-on" : ""}`}>
                        <input type="checkbox" aria-label={t.name} checked={on} onChange={() => setTechs((x) => (on ? x.filter((v) => v !== t.id) : [...x, t.id]))} />
                        <span><strong>{t.name}</strong><small>{t.specialty || "Technicien"}</small></span>
                      </label>
                    );
                  })}
                </div>
              )}
              {step === 2 && (
                <div className="hx-form-grid">
                  <label className="hx-field"><span>Date et heure de début</span>
                    <input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} required /></label>
                  <label className="hx-field"><span>Fin prévue</span>
                    <select value={mode} onChange={(e) => setMode(e.target.value as typeof mode)}>
                      <option value="duration">Durée prévue</option><option value="end">Heure de fin</option>
                    </select></label>
                  {mode === "duration" ? (
                    <label className="hx-field"><span>Durée (minutes)</span>
                      <input type="number" min={15} step={15} max={1440} value={duration} onChange={(e) => setDuration(Number(e.target.value))} /></label>
                  ) : (
                    <label className="hx-field"><span>Date et heure de fin</span>
                      <input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} /></label>
                  )}
                  <label className="hx-field"><span>Priorité</span>
                    <select value={priority} onChange={(e) => setPriority(e.target.value)}>
                      <option value="low">Faible</option><option value="medium">Moyenne</option><option value="high">Élevée</option><option value="critical">Critique</option>
                    </select></label>
                  <label className="hx-field hx-span-2"><span>Instructions pour les techniciens</span>
                    <textarea rows={4} maxLength={4000} value={instructions} onChange={(e) => setInstructions(e.target.value)}
                      placeholder="Accès, matériel, précautions…" /></label>
                  {new Date(start) <= new Date() && <div className="hx-alert hx-alert-warning hx-span-2">Le créneau doit être dans le futur.</div>}
                </div>
              )}
              {step === 3 && (
                <dl className="hx-facts">
                  <div><dt>Anomalies</dt><dd>{chosen.map((a) => a.business_name).join(", ")}</dd></div>
                  <div><dt>Bâtiment</dt><dd>{chosen[0] ? `Bâtiment ${chosen[0].building_code}` : "—"}</dd></div>
                  <div><dt>Appartements</dt><dd>{apartments.join(", ") || "Façade / parties communes"}</dd></div>
                  <div><dt>Techniciens</dt><dd>{options.technicians.filter((t) => techs.includes(t.id)).map((t) => t.name).join(", ")}</dd></div>
                  <div><dt>Créneau</dt><dd>{new Date(start).toLocaleString("fr-FR")} · {mode === "duration" ? `${duration} min` : `jusqu’à ${new Date(end).toLocaleString("fr-FR")}`}</dd></div>
                  <div><dt>Clients notifiés</dt><dd>{clients ? `Clients des appartements concernés (une seule proposition par client)` : "Aucun client concerné (façade)"}</dd></div>
                </dl>
              )}
            </>
          )}
        </div>
        <footer className="hx-modal-foot">
          <button className="btn btn-ghost" onClick={step ? () => setStep(step - 1) : onClose}>{step ? <><ChevronLeft size={16} /> Retour</> : "Annuler"}</button>
          {step < 3 ? (
            <button className="btn btn-primary" disabled={!valid[step]} onClick={() => setStep(step + 1)}>Continuer <ChevronRight size={16} /></button>
          ) : (
            <button className="btn btn-primary" disabled={busy || !valid.every(Boolean)} onClick={submit}>{busy ? "Envoi…" : "Enregistrer et envoyer la proposition"}</button>
          )}
        </footer>
      </div>
    </div>
  );
}
