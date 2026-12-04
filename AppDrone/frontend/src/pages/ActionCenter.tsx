import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowUpRight,
  CalendarDays,
  ClipboardCheck,
  MapPin,
} from "lucide-react";
import { api } from "../api";
import { Badge, ErrorState, Panel } from "../components";
import { useApp } from "../context";
import { dateFr, label } from "../labels";
import type { Entity } from "../types";

const when = (v: string) =>
  dateFr(v, {
    day: "numeric",
    month: "long",
    hour: "2-digit",
    minute: "2-digit",
  });
export function ActionCenter() {
  const { user, version } = useApp();
  const [data, setData] = useState<Record<string, Entity[]>>({});
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    api("/action-center", { signal: c.signal })
      .then((v) => {
        setData(v);
        setError("");
      })
      .catch((e) => {
        if (e.name !== "AbortError") setError(e.message);
      });
    return () => c.abort();
  }, [version, attempt]);
  if (error)
    return (
      <ErrorState message={error} retry={() => setAttempt((a) => a + 1)} />
    );
  if (user!.role === "admin") {
    // Only what needs doing: empty queues are summarised in one line.
    const pending = (data.cards || []).filter((c: any) => Number(c.count) > 0);
    const done = (data.cards || []).length - pending.length;
    return (
      <section className="action-center" aria-labelledby="actions-title">
        <h2 id="actions-title">Les actions à réaliser</h2>
        {!pending.length && <p className="action-center-empty" role="status">Rien à traiter pour le moment.</p>}
        <div className="action-cards">
          {pending.map((c: any) => (
            <Link to={c.href} key={c.href}>
              <span>{c.title}</span>
              <strong>
                {c.count}
                <ArrowUpRight size={17} />
              </strong>
            </Link>
          ))}
        </div>
        {pending.length > 0 && done > 0 && <p className="action-center-note">{done} autre{done > 1 ? "s" : ""} file{done > 1 ? "s" : ""} sans action en attente.</p>}
      </section>
    );
  }
  const tech = user!.role === "technician";
  const appointments = tech ? data.today : data.appointments;
  return (
    <section className="action-center personal-actions">
      <div className="dashboard-bottom-grid">
        <Panel
          title={tech ? "Mes rendez-vous du jour" : "Mon prochain rendez-vous"}
          subtitle={
            tech
              ? "Adresse, zone et accès nécessaires à vos missions"
              : "Une proposition reste à confirmer avant le rendez-vous."
          }
        >
          {appointments?.length ? (
            appointments.slice(0, tech ? 8 : 1).map((row) => (
              <article className="action-dossier" key={row.id}>
                <Link to={`/app/interventions/${row.id}`}>
                  <strong>
                    {row.title}
                    <ArrowUpRight size={16} />
                  </strong>
                </Link>
                <p>
                  <CalendarDays size={14} />
                  {when(row.scheduled_start)} — {when(row.scheduled_end)}
                </p>
                <Badge value={row.appointment_status} />
                <p>
                  <MapPin size={14} />
                  {row.address} · {row.zone_name || row.apartment_code || row.apartment_reference}
                </p>
                {tech && (
                  <>
                    <p>Travaux : {row.description}</p>
                    <p>
                      Accès :{" "}
                      {row.access_instructions || "À préciser avec la société"}
                    </p>
                  </>
                )}
                {!tech &&
                  ["proposed", "change_requested"].includes(
                    row.appointment_status,
                  ) && (
                    <Link
                      className="btn btn-secondary btn-sm"
                      to={`/app/interventions/${row.id}`}
                    >
                      Répondre à la proposition
                    </Link>
                  )}
              </article>
            ))
          ) : (
            <p className="inline-empty">
              Aucun rendez-vous {tech ? "aujourd’hui" : "proposé"}.
            </p>
          )}
        </Panel>
        <Panel
          title={tech ? "Inspections à renseigner" : "Mes demandes ouvertes"}
          subtitle={
            tech
              ? "Enregistrez vos constats, puis soumettez-les à validation"
              : "Dernières nouvelles et prochaine action attendue"
          }
        >
          {(tech ? data.inspections : data.tickets)?.length ? (
            (tech ? data.inspections : data.tickets).map((row) => (
              <article className="action-dossier" key={row.id}>
                <Link to={`/app/${tech ? "inspections" : "tickets"}/${row.id}`}>
                  <strong>
                    {row.title}
                    <ArrowUpRight size={16} />
                  </strong>
                </Link>
                <Badge value={tech ? row.review_status : row.status} />
                <p>
                  {row.hold_explanation ||
                    row.next_action ||
                    (tech
                      ? "Vos observations et photos sont attendues."
                      : row.status === "new"
                        ? "La société doit examiner votre demande."
                        : row.status === "reviewed"
                          ? "La demande a été examinée ; la prise en charge est à organiser."
                          : "La prise en charge est engagée. Consultez les interventions et rendez-vous du dossier.")}
                </p>
                {row.next_action && (
                  <p>
                    Prochaine action : {row.next_action} ·{" "}
                    {row.next_actor_name || "Responsable à préciser"}
                  </p>
                )}
                <small>
                  Dernière mise à jour :{" "}
                  {when(row.updated_at || row.created_at)}
                </small>
                {row.resolution_status === "awaiting_confirmation" && (
                  <Link
                    className="btn btn-primary btn-sm"
                    to={`/app/tickets/${row.id}`}
                  >
                    Confirmer le résultat
                  </Link>
                )}
              </article>
            ))
          ) : (
            <p className="inline-empty">
              Aucun dossier en attente de votre part.
            </p>
          )}
        </Panel>
      </div>
      {!tech && data.anomaly_confirmations?.length > 0 && (
        <Panel
          title="Votre avis sur les travaux communs"
          subtitle="La société attend votre retour avant de décider de la résolution."
        >
          {data.anomaly_confirmations.map((row) => (
            <article className="action-dossier" key={row.id}>
              <Link className="text-link" to={`/app/anomalies/${row.id}`}>
                {row.title} · Confirmer le résultat <ArrowUpRight size={15} />
              </Link>
            </article>
          ))}
        </Panel>
      )}
      {tech && data.reports?.length > 0 && (
        <div className="work-report-reminder">
          <ClipboardCheck size={18} />
          <span>{data.reports.length} compte(s) rendu(s) à compléter.</span>
          <Link className="text-link" to="/app/interventions?action=reports">
            Compléter mes comptes rendus
            <ArrowUpRight size={15} />
          </Link>
        </div>
      )}
      {!tech && data.reopens?.length > 0 && (
        <div className="work-report-reminder">
          <span>{data.reopens.length} demande(s) de reprise suivie(s).</span>
          <Link className="text-link" to="/app/reopens?action=open">
            Suivre les décisions
            <ArrowUpRight size={15} />
          </Link>
        </div>
      )}
    </section>
  );
}
