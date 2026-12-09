import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, CalendarClock, CalendarX2, CheckCircle2, Clock3, Play, Users, Wrench, XCircle } from "lucide-react";
import { api, post } from "../../api";
import { useApp } from "../../context";
import type { InterventionSummary, Photo, ResponseRow } from "../../hub";
import { INTERVENTION_STATUS, apartmentList, fmtDateTime, fmtSlot, fromLocalInput, toLocalInput, typeLabel } from "../../hub";
import { EmptyState, Pill, Section, Skeleton, Thumb } from "./ui";
import { InspectionPicker } from "./InspectionPicker";
import { InterventionWizard } from "./InterventionWizard";

export const STATUS_TONE: Record<string, string> = {
  pending_confirmation: "amber", postpone_requested: "amber", planned: "blue", in_progress: "blue",
  completed: "green", cancelled: "neutral",
};
const RESPONSE_LABEL: Record<string, string> = { pending: "En attente", accepted: "Accepté", postpone_requested: "Report demandé" };
const RESPONSE_TONE: Record<string, string> = { pending: "neutral", accepted: "green", postpone_requested: "amber" };

export function StatusPill({ iv }: { iv: Pick<InterventionSummary, "status" | "late" | "status_label"> }) {
  return (
    <span className="hx-inline">
      <Pill tone={STATUS_TONE[iv.status] || "neutral"}>{INTERVENTION_STATUS[iv.status] || iv.status_label}</Pill>
      {iv.late && <Pill tone="red">En retard</Pill>}
    </span>
  );
}

export function InterventionsList() {
  const { user, version } = useApp();
  const [rows, setRows] = useState<InterventionSummary[] | null>(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("active");
  const [picking, setPicking] = useState(false);
  const [inspectionId, setInspectionId] = useState<number | null>(null);
  const navigate = useNavigate();
  useEffect(() => {
    api<InterventionSummary[]>("/hub/interventions").then(setRows).catch((e: Error) => setError(e.message));
  }, [version]);
  const list = useMemo(() => (rows || []).filter((iv) =>
    filter === "all" ? true : filter === "active" ? !["completed", "cancelled"].includes(iv.status)
      : filter === "late" ? iv.late : iv.status === filter), [rows, filter]);
  const counts = useMemo(() => {
    const c: Record<string, number> = { active: 0, late: 0, all: rows?.length || 0 };
    (rows || []).forEach((iv) => {
      c[iv.status] = (c[iv.status] || 0) + 1;
      if (!["completed", "cancelled"].includes(iv.status)) c.active += 1;
      if (iv.late) c.late += 1;
    });
    return c;
  }, [rows]);
  const tech = user?.role === "technician";
  const client = user?.role === "client";
  const tabs: [string, string][] = [["active", "En cours et à venir"], ["late", "En retard"], ["completed", "Terminées"], ["cancelled", "Annulées"], ["all", "Toutes"]];
  return (
    <div className="hx-page">
      <header className="hx-page-head">
        <div>
          <span className="hx-kicker">{tech ? "Mon activité" : client ? "Mon logement" : "Maintenance"}</span>
          <h1>{tech ? "Mes interventions" : "Interventions"}</h1>
          <p>{tech ? "Les interventions auxquelles vous êtes affecté." : client ? "Les rendez-vous proposés pour vos biens et leur historique."
            : "Chaque intervention est créée depuis une inspection validée (action « Créer une intervention »)."}</p>
        </div>
        {user?.role === "admin" && <button className="btn btn-secondary" onClick={() => setPicking(true)}><Wrench size={16} /> Choisir une inspection</button>}
      </header>
      <div className="hx-tabs" role="tablist" aria-label="Filtrer les interventions">
        {tabs.map(([key, text]) => (
          <button key={key} role="tab" aria-selected={filter === key} className={filter === key ? "is-active" : ""} onClick={() => setFilter(key)}>
            {text} <span>{counts[key] || 0}</span>
          </button>
        ))}
      </div>
      {error && <div className="hx-alert hx-alert-error" role="alert">{error}</div>}
      {!rows ? <Skeleton rows={4} height={92} /> : !list.length ? (
        <EmptyState icon={<CalendarClock size={26} />} title="Aucune intervention" text={filter === "active" ? "Aucune intervention en cours ou à venir." : "Aucune intervention dans cette catégorie."} />
      ) : (
        <div className="hx-card-grid hx-card-grid-wide">
          {list.map((iv) => (
            <Link key={iv.id} to={`/app/interventions/${iv.id}`} className="hx-card hx-iv-card">
              <div className="hx-card-top">
                <span className="hx-card-kicker">{iv.reference}</span>
                <StatusPill iv={iv} />
              </div>
              <h3>{iv.title}</h3>
              <dl className="hx-card-facts">
                <div><dt><CalendarClock size={14} /> Créneau</dt><dd>{fmtSlot(iv.start, iv.end, iv.date)}</dd></div>
                <div><dt>Lieu</dt><dd>Bâtiment {iv.building.code}{iv.apartments.length ? ` · ${apartmentList(iv.apartments)}` : ""}</dd></div>
                {!client && <div><dt><Users size={14} /> Techniciens</dt><dd>{iv.technicians.map((t) => t.name).join(", ") || "—"}</dd></div>}
              </dl>
              {iv.responses && iv.responses.total > 0 && (
                <p className="hx-card-note">Réponses clients : {iv.responses.accepted}/{iv.responses.total} acceptées{iv.responses.postpone ? ` · ${iv.responses.postpone} report(s) demandé(s)` : ""}</p>
              )}
              {client && iv.my_response && <p className="hx-card-note">Ma réponse : {RESPONSE_LABEL[iv.my_response.response]}</p>}
            </Link>
          ))}
        </div>
      )}
      {picking && <InspectionPicker onClose={() => setPicking(false)} onConfirm={(c) => { setPicking(false); setInspectionId(c.id); }} />}
      {inspectionId !== null && <InterventionWizard inspectionId={inspectionId} onClose={() => setInspectionId(null)}
        onCreated={(id) => { setInspectionId(null); void navigate(`/app/interventions/${id}`); }} />}
    </div>
  );
}

type Detail = InterventionSummary & {
  instructions: string;
  cancellation_reason: string;
  started_at: string | null;
  finished_at: string | null;
  anomalies: (Photo & { types: string[] })[];
  slots: { id: number; start: string; end: string; active: boolean; reason: string; created_at: string; responses: ResponseRow[] }[];
  history: { at: string; actor: string | null; previous: string | null; new: string; reason: string }[];
  can: { respond: boolean; reschedule: boolean; start: boolean; complete: boolean; cancel: boolean };
};

export function InterventionDetail() {
  const { id = "" } = useParams();
  const { user, toast, refresh } = useApp();
  const [data, setData] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [modal, setModal] = useState<"" | "cancel" | "reschedule" | "postpone">("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => {
    api<Detail>(`/hub/interventions/${id}`).then((d) => (setData(d), setError(""))).catch((e: Error) => setError(e.message));
  }, [id]);
  useEffect(load, [load]);
  if (error) return <div className="hx-page"><div className="hx-alert hx-alert-error" role="alert">{error} <Link to="/app/interventions">Retour</Link></div></div>;
  if (!data) return <div className="hx-page"><Skeleton rows={3} height={140} /></div>;

  async function act(path: string, body: object, message: string) {
    setBusy(true);
    try {
      setData(await post<Detail>(`/hub/interventions/${data!.id}/${path}`, body));
      toast(message);
      setModal("");
      refresh();
    } catch (e) {
      toast((e as Error).message, true);
      load();
    } finally {
      setBusy(false);
    }
  }
  const role = user?.role;
  const active = data.slots.find((s) => s.active);
  const mine = active?.responses.find((r) => r.client_id === user?.id);
  return (
    <div className="hx-page">
      <Link to="/app/interventions" className="hx-back"><ArrowLeft size={16} /> {role === "technician" ? "Mes interventions" : "Interventions"}</Link>
      <header className="hx-hero">
        <div className="hx-hero-text">
          <span className="hx-kicker">{data.reference}</span>
          <h1>{data.title}</h1>
          <div className="hx-hero-pills"><StatusPill iv={data} /></div>
        </div>
        <div className="hx-hero-actions">
          {data.can.start && <button className="btn btn-primary" disabled={busy} onClick={() => act("status", { action: "start", lock_version: data.lock_version }, "Intervention démarrée.")}><Play size={16} /> Démarrer</button>}
          {data.can.complete && <button className="btn btn-primary" disabled={busy} onClick={() => act("status", { action: "complete", lock_version: data.lock_version }, "Intervention terminée.")}><CheckCircle2 size={16} /> Marquer comme terminée</button>}
          {data.can.reschedule && <button className="btn btn-secondary" disabled={busy} onClick={() => setModal("reschedule")}><CalendarClock size={16} /> Modifier le rendez-vous</button>}
          {data.can.cancel && role !== "client" && <button className="btn btn-ghost-danger" disabled={busy} onClick={() => setModal("cancel")}><XCircle size={16} /> Annuler</button>}
          {data.can.respond && mine && mine.response !== "accepted" && (
            <button className="btn btn-primary" disabled={busy} onClick={() => act("respond", { response: "accept" }, "Créneau accepté. Merci !")}><CheckCircle2 size={16} /> Accepter le rendez-vous</button>
          )}
          {data.can.respond && mine && <button className="btn btn-secondary" disabled={busy} onClick={() => setModal("postpone")}><CalendarX2 size={16} /> Demander un report</button>}
        </div>
      </header>

      {role === "technician" && data.status === "pending_confirmation" && (
        <div className="hx-alert hx-alert-info"><Clock3 size={16} /> En attente de la confirmation des clients : l’intervention pourra être démarrée une fois le créneau confirmé.</div>
      )}
      {data.status === "cancelled" && <div className="hx-alert hx-alert-warning">Intervention annulée. Motif : {data.cancellation_reason || "—"}</div>}

      <div className="hx-two-col">
        <Section title="Rendez-vous">
          <dl className="hx-facts">
            <div><dt>Créneau</dt><dd>{fmtSlot(data.start, data.end, data.date)}</dd></div>
            <div><dt>Bâtiment</dt><dd>Bâtiment {data.building.code}</dd></div>
            <div><dt>Appartements</dt><dd>{data.apartments.length ? apartmentList(data.apartments) : "Façade / parties communes"}</dd></div>
            {data.inspection && <div><dt>Inspection</dt><dd>{role === "technician" ? data.inspection.title : <Link to={`/app/inspections/${data.inspection.id}`}>{data.inspection.title}</Link>}</dd></div>}
            {role !== "client" && <div><dt>Techniciens</dt><dd>{data.technicians.map((t) => t.name).join(", ")}</dd></div>}
            {data.started_at && <div><dt>Démarrée</dt><dd>{fmtDateTime(data.started_at)}</dd></div>}
            {data.finished_at && <div><dt>Terminée</dt><dd>{fmtDateTime(data.finished_at)}</dd></div>}
          </dl>
          {role === "client" && mine && (
            <div className={`hx-response hx-response-${mine.response}`}>
              <strong>Ma réponse : {RESPONSE_LABEL[mine.response]}</strong>
              {mine.reason && <span>Motif : {mine.reason}</span>}
              {mine.proposed_start && <span>Créneau souhaité : {fmtSlot(mine.proposed_start, mine.proposed_end)}</span>}
            </div>
          )}
        </Section>
        {role !== "client" && (
          <Section title="Instructions">
            <p className="hx-prose">{data.instructions || "Aucune instruction particulière."}</p>
          </Section>
        )}
      </div>

      <Section title={`Anomalies à traiter (${data.anomalies.length})`}>
        {!data.anomalies.length ? <p className="hx-muted-line">Aucune anomalie visible pour vous.</p> : (
          <div className="hx-photo-grid">
            {data.anomalies.map((a) => (
              <article key={a.id} className="hx-photo">
                <div className="hx-photo-open"><Thumb photoId={a.id} alt={a.business_name} /></div>
                <div className="hx-photo-body">
                  <strong>{a.business_name}</strong>
                  <span className="hx-photo-loc">{a.location}</span>
                  <div className="hx-photo-tags">{(a.types || a.effective_types).map((t) => <span key={t} className="hx-tag hx-tag-red">{typeLabel(t)}</span>)}</div>
                </div>
              </article>
            ))}
          </div>
        )}
      </Section>

      {role === "admin" && (
        <Section title="Réponses des clients" subtitle="Les réponses d’un créneau précédent sont conservées mais ne valent pas pour le nouveau créneau.">
          {!data.slots.length ? <p className="hx-muted-line">Aucun créneau.</p> : data.slots.map((slot) => (
            <div key={slot.id} className={`hx-slot ${slot.active ? "is-active" : ""}`}>
              <div className="hx-slot-head">
                <strong>{fmtSlot(slot.start, slot.end)}</strong>
                <Pill tone={slot.active ? "blue" : "neutral"}>{slot.active ? "Créneau actuel" : "Créneau précédent"}</Pill>
              </div>
              {slot.reason && <small>{slot.reason} · proposé le {fmtDateTime(slot.created_at)}</small>}
              {!slot.responses.length ? <p className="hx-muted-line">Aucun client concerné (façade ou parties communes).</p> : (
                <ul className="hx-response-list">
                  {slot.responses.map((r) => (
                    <li key={r.id}>
                      <span><strong>{r.client}</strong>{r.reason && <small>Motif : {r.reason}</small>}
                        {r.proposed_start && <small>Souhaite : {fmtSlot(r.proposed_start, r.proposed_end)}</small>}</span>
                      <Pill tone={RESPONSE_TONE[r.response]}>{RESPONSE_LABEL[r.response]}</Pill>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </Section>
      )}

      {role !== "client" && (
        <Section title="Historique">
          <ol className="hx-timeline">
            {data.history.map((h, i) => (
              <li key={i}>
                <span className="hx-dot" />
                <div><strong>{h.previous ? `${INTERVENTION_STATUS[h.previous] || h.previous} → ` : ""}{INTERVENTION_STATUS[h.new] || h.new}</strong>
                  <small>{h.actor || "Système"} · {fmtDateTime(h.at)}{h.reason ? ` · ${h.reason}` : ""}</small></div>
              </li>
            ))}
          </ol>
        </Section>
      )}

      {modal === "cancel" && (
        <ReasonModal title="Annuler l’intervention" label="Motif de l’annulation (obligatoire)" confirm="Confirmer l’annulation" danger busy={busy}
          onClose={() => setModal("")} onSubmit={(reason) => act("status", { action: "cancel", reason, lock_version: data.lock_version }, "Intervention annulée.")} />
      )}
      {modal === "reschedule" && (
        <SlotModal title="Modifier le rendez-vous" initial={data.start} busy={busy} needReason={false}
          hint="Les clients concernés recevront une nouvelle proposition ; leurs réponses au créneau précédent restent dans l’historique."
          onClose={() => setModal("")}
          onSubmit={(s, e, reason) => act("reschedule", { start: s, end: e, reason, lock_version: data.lock_version }, "Nouveau créneau envoyé.")} />
      )}
      {modal === "postpone" && (
        <SlotModal title="Demander un report" initial={null} busy={busy} needReason optionalSlot
          hint="Votre demande est transmise à l’administrateur ; le rendez-vous n’est pas modifié tant qu’il n’a pas proposé un nouveau créneau."
          onClose={() => setModal("")}
          onSubmit={(s, e, reason) => act("respond", { response: "postpone", reason, proposed_start: s, proposed_end: e }, "Demande de report envoyée.")} />
      )}
    </div>
  );
}

function ReasonModal({ title, label, confirm, danger, busy, onClose, onSubmit }: {
  title: string; label: string; confirm: string; danger?: boolean; busy: boolean; onClose: () => void; onSubmit: (r: string) => void;
}) {
  const [reason, setReason] = useState("");
  return (
    <div className="hx-modal-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="hx-modal" role="dialog" aria-modal="true" aria-label={title}>
        <header className="hx-modal-head"><h2>{title}</h2></header>
        <div className="hx-modal-body">
          <label className="hx-field"><span>{label}</span>
            <textarea rows={4} value={reason} maxLength={1000} onChange={(e) => setReason(e.target.value)} autoFocus /></label>
        </div>
        <footer className="hx-modal-foot">
          <button className="btn btn-ghost" onClick={onClose}>Retour</button>
          <button className={danger ? "btn btn-danger" : "btn btn-primary"} disabled={busy || reason.trim().length < 5} onClick={() => onSubmit(reason.trim())}>{confirm}</button>
        </footer>
      </div>
    </div>
  );
}

function SlotModal({ title, initial, hint, busy, needReason, optionalSlot, onClose, onSubmit }: {
  title: string; initial: string | null; hint: string; busy: boolean; needReason: boolean; optionalSlot?: boolean;
  onClose: () => void; onSubmit: (start: string | null, end: string | null, reason: string) => void;
}) {
  const [start, setStart] = useState(optionalSlot ? "" : toLocalInput(initial));
  const [duration, setDuration] = useState(120);
  const [reason, setReason] = useState("");
  const startOk = optionalSlot ? !start || new Date(start) > new Date() : !!start && new Date(start) > new Date();
  const ok = startOk && (!needReason || reason.trim().length >= 3);
  return (
    <div className="hx-modal-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="hx-modal" role="dialog" aria-modal="true" aria-label={title}>
        <header className="hx-modal-head"><div><h2>{title}</h2><p>{hint}</p></div></header>
        <div className="hx-modal-body hx-form-grid">
          {needReason && <label className="hx-field hx-span-2"><span>Motif du report</span>
            <textarea rows={3} value={reason} maxLength={1000} onChange={(e) => setReason(e.target.value)} autoFocus /></label>}
          <label className="hx-field"><span>{optionalSlot ? "Date et heure souhaitées (facultatif)" : "Nouvelle date et heure"}</span>
            <input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} /></label>
          <label className="hx-field"><span>Durée (minutes)</span>
            <input type="number" min={15} step={15} value={duration} onChange={(e) => setDuration(Number(e.target.value))} /></label>
          {!needReason && <label className="hx-field hx-span-2"><span>Raison du changement (facultatif)</span>
            <input value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} placeholder="Ex. : report demandé par le client" /></label>}
          {!startOk && start && <div className="hx-alert hx-alert-warning hx-span-2">Choisissez une date future.</div>}
        </div>
        <footer className="hx-modal-foot">
          <button className="btn btn-ghost" onClick={onClose}>Retour</button>
          <button className="btn btn-primary" disabled={busy || !ok} onClick={() => {
            const s = start ? fromLocalInput(start) : null;
            const e = start ? new Date(new Date(start).getTime() + duration * 60000).toISOString() : null;
            onSubmit(s, e, reason.trim());
          }}>Envoyer</button>
        </footer>
      </div>
    </div>
  );
}
