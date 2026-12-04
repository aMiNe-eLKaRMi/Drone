import { useState } from "react";
import { post } from "../api";

// ISS-48: a simulation session kept after an unconfirmed landing. The panel
// shows what is known NOW (PX4 presence, fresh armed/landed state, running
// controllers, last landing evidence) and offers one action: stop the kept
// session, which the executor allows only if PX4 is gone or reports, with
// fresh messages, "disarmed and on the ground". It never confirms a landing.
type Check = { name: string; passed: boolean; detail: string };
type Probe = {
  allowed: boolean; reason: string | null; checks: Check[]; vehicle: any; run_id: string | null;
  last_landing_result: any; last_disarm_confirmed: boolean | null; probed_at: number;
};

const landingText = (result: any) => {
  const status = result?.status;
  if (status === "landed_on_H") return `posé sur le H (${Number(result.horizontal_error_m || 0).toFixed(2)} m)`;
  if (status === "outside_H") return `posé hors du H (${Number(result.horizontal_error_m || 0).toFixed(1)} m)`;
  return "non confirmé";
};

export function KeptSessionPanel({ missionId, onStopped }: { missionId: string; onStopped: (value: any) => void }) {
  const [probe, setProbe] = useState<Probe | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState(""), [done, setDone] = useState("");
  const check = async () => {
    setBusy(true); setError(""); setDone("");
    try { setProbe(await post<Probe>(`/saada/missions/${missionId}/kept-session-check`)); }
    catch (e: any) { setError(e.message); } finally { setBusy(false); }
  };
  const stop = async () => {
    if (!probe?.allowed || busy) return;
    if (!window.confirm("Arrêter la session de simulation conservée ? L’exécuteur revérifie d’abord l’état du drone. L’atterrissage restera NON confirmé et la mission restera en vérification ; les preuves sont conservées.")) return;
    setBusy(true); setError("");
    try {
      const value = await post<any>(`/saada/missions/${missionId}/kept-session-stop`);
      setDone("Session arrêtée. L’atterrissage reste non confirmé ; la procédure de perte de session (ci-dessus) peut maintenant être vérifiée.");
      setProbe(null); onStopped(value);
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  };
  const vehicle = probe?.vehicle || {};
  return <section className="panel saada-recovery-review" aria-labelledby="kept-session-title" data-testid="kept-session-panel">
    <strong id="kept-session-title">Session de simulation conservée</strong>
    <p>Après un atterrissage non confirmé, PX4, Gazebo et MAVROS peuvent rester actifs pour permettre une récupération. Vérifiez leur état réel avant toute action.</p>
    <button type="button" className="btn btn-secondary" data-testid="kept-session-check" disabled={busy} onClick={check}>{busy && !probe ? "Lecture de l’état du drone…" : "Lire l’état actuel du drone"}</button>
    {error && <p className="saada-inline-error" role="alert">{error}</p>}
    {done && <p role="status">{done}</p>}
    {probe && <>
      <dl className="saada-archive-meta" data-testid="kept-session-state">
        <dt>Dernier run</dt><dd><code>{probe.run_id || "inconnu"}</code></dd>
        <dt>Atterrissage enregistré</dt><dd>{landingText(probe.last_landing_result)}</dd>
        <dt>Désarmement enregistré</dt><dd>{probe.last_disarm_confirmed === true ? "confirmé" : "non confirmé"}</dd>
        <dt>Communication PX4</dt><dd>{vehicle.state_received ? `messages reçus il y a ${vehicle.state_age_s} s${vehicle.connected ? ", connecté" : ", non connecté"}` : probe.reason === "px4_absent" ? "PX4 ne tourne plus" : "aucun message reçu"}</dd>
        <dt>Armement maintenant</dt><dd>{vehicle.armed === false ? "désarmé" : vehicle.armed === true ? "ARMÉ" : "inconnu"}</dd>
        <dt>Détecteur d’atterrissage</dt><dd>{vehicle.landed_state || "inconnu"}</dd>
        <dt>Lu à</dt><dd>{new Date(probe.probed_at * 1000).toLocaleTimeString("fr-FR")}</dd>
      </dl>
      <ul className="saada-recovery-checks">{probe.checks.map(c => <li key={c.name} data-passed={c.passed}>{c.passed ? "✓" : "⚠"} {c.detail}</li>)}</ul>
      <p><strong>Action possible :</strong> {probe.allowed
        ? (probe.reason === "px4_absent" ? "arrêter la session (PX4 ne tourne plus, aucun véhicule à protéger)." : "arrêter la session (PX4 confirme maintenant : désarmé et au sol).")
        : "aucune. Le simulateur reste verrouillé tant que l’état du drone est incertain, armé ou en vol."}</p>
      <p className="muted">Conséquence : l’arrêt coupe PX4, Gazebo et MAVROS. Il ne confirme jamais un atterrissage ; la mission reste en vérification, puis la procédure de perte de session permet de la clore ou de la reprendre.</p>
      <button type="button" className="btn btn-danger" data-testid="kept-session-stop" disabled={busy || !probe.allowed} onClick={stop}>{busy ? "Arrêt en cours…" : "Arrêter la session conservée"}</button>
    </>}
  </section>;
}
