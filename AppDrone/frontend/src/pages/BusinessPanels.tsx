import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  CalendarDays,
  CheckCircle2,
  ClipboardCheck,
  Clock3,
  LoaderCircle,
  Plus,
  RotateCcw,
} from "lucide-react";
import { api, post } from "../api";
import { Badge, Modal, Panel } from "../components";
import { useApp } from "../context";
import { dateFr, label } from "../labels";
import type { Catalog, Entity } from "../types";
import { EntityForm } from "./EntityForm";

type Field = {
  key: string;
  title: string;
  type?:
    "text" | "textarea" | "select" | "datetime-local" | "date" | "checkbox";
  required?: boolean;
  options?: { value: any; text: string }[];
};
type Action = {
  title: string;
  path: string;
  fields: Field[];
  initial?: Record<string, any>;
  map?: (values: any) => any;
  photo?: boolean;
};
const staffOptions = (c: Catalog) =>
  (c.staff || c.users || [])
    .filter((p) => p.active && p.role !== "client")
    .map((p) => ({ value: p.id, text: p.name }));
const reasonField: Field = {
  key: "reason",
  title: "Motif visible par le client",
  type: "textarea",
  required: true,
};
const timestamp = (s: string) =>
  dateFr(s, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
const localTime = (s?: string) => {
  if (!s) return "";
  const d = new Date(s.endsWith("Z") ? s : s + "Z");
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
};
const utcTime = (s: string) => (s ? new Date(s).toISOString() : null);

function ActionDialog({
  action,
  onClose,
  onSaved,
}: {
  action: Action;
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}) {
  const [values, setValues] = useState<Record<string, any>>(
    action.initial || {},
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [photo, setPhoto] = useState<File | null>(null);
  const [created, setCreated] = useState<Entity | null>(null);
  const { toast } = useApp();
  async function submit() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const result =
        created ||
        (await api<Entity>(action.path, {
          method: action.path.endsWith("/status") ? "PATCH" : "POST",
          body: JSON.stringify(action.map ? action.map(values) : values),
        }));
      if (action.photo && photo) {
        setCreated(result);
        const form = new FormData();
        form.append("resource_type", "reopens");
        form.append("resource_id", String(result.id));
        form.append("file", photo);
        await api("/attachments", { method: "POST", body: form });
      }
      await onSaved();
      toast("La décision a été enregistrée.");
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={action.title}
      onClose={() => {
        if (!busy) onClose();
      }}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <div className="workflow-form">
          {action.fields.map((f) => (
            <label key={f.key}>
              {f.type === "checkbox" ? (
                <span className="checkbox-label">
                  <input
                    type="checkbox"
                    checked={!!values[f.key]}
                    onChange={(e) =>
                      setValues((v) => ({ ...v, [f.key]: e.target.checked }))
                    }
                  />
                  {f.title}
                </span>
              ) : (
                <>
                  {f.title}
                  {f.type === "textarea" ? (
                    <textarea
                      rows={4}
                      required={f.required}
                      value={values[f.key] ?? ""}
                      onChange={(e) =>
                        setValues((v) => ({ ...v, [f.key]: e.target.value }))
                      }
                    />
                  ) : f.type === "select" ? (
                    <select
                      aria-label={f.title}
                      required={f.required}
                      value={values[f.key] ?? ""}
                      onChange={(e) =>
                        setValues((v) => ({ ...v, [f.key]: e.target.value }))
                      }
                    >
                      <option value="">Sélectionner…</option>
                      {f.options?.map((o) => (
                        <option value={o.value} key={o.value}>
                          {o.text}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input
                      type={f.type || "text"}
                      required={f.required}
                      value={values[f.key] ?? ""}
                      onChange={(e) =>
                        setValues((v) => ({ ...v, [f.key]: e.target.value }))
                      }
                    />
                  )}
                </>
              )}
            </label>
          ))}
          {action.photo && (
            <label>
              Photo de la persistance du problème (facultative)
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => setPhoto(e.target.files?.[0] || null)}
              />
            </label>
          )}
        </div>
        {error && (
          <div className="form-error" role="alert">
            {error}
          </div>
        )}
        <div className="modal-footer">
          <button
            type="button"
            className="btn btn-secondary"
            disabled={busy}
            onClick={onClose}
          >
            Annuler
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? (
              <LoaderCircle className="spin" size={16} />
            ) : (
              <CheckCircle2 size={16} />
            )}
            Enregistrer la décision
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function InspectionWorkflow({
  data,
  onChanged,
  onAnomaly,
}: {
  data: Entity;
  onChanged: () => Promise<void>;
  onAnomaly: () => void;
}) {
  const { user, toast, refresh } = useApp();
  const [work, setWork] = useState({
    observations: data.observations || "",
    conclusion: data.conclusion || "",
    status: data.status === "completed" ? "completed" : "in_progress",
    completed_date:
      data.completed_date || new Date().toLocaleDateString("en-CA"),
  });
  const [busy, setBusy] = useState(false);
  const [action, setAction] = useState<Action | null>(null);
  const editable =
    ["draft", "changes_requested"].includes(data.review_status) &&
    !data.published &&
    user!.role !== "client";
  useEffect(
    () =>
      setWork({
        observations: data.observations || "",
        conclusion: data.conclusion || "",
        status: data.status === "completed" ? "completed" : "in_progress",
        completed_date:
          data.completed_date || new Date().toLocaleDateString("en-CA"),
      }),
    [data.id, data.updated_at],
  );
  async function run(path: string, body: any = {}) {
    setBusy(true);
    try {
      await post(path, body);
      await onChanged();
      refresh();
      toast("L’inspection a été mise à jour.");
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  if (user!.role === "client") return null;
  return (
    <Panel
      title="Réalisation et validation de l’inspection"
      subtitle="La réalisation, la validation administrative et la publication sont trois étapes distinctes."
      className="section-spaced"
    >
      <div className="workflow-body">
        <div className="button-row">
          <Badge value={data.status} />
          <Badge value={data.review_status} />
          <Badge value={data.published ? "resolved" : "neutral"}>
            {data.published ? "Résultats publiés" : "Non publié"}
          </Badge>
        </div>
        {data.review_reason && (
          <p className="workflow-notice">
            Retour de validation : {data.review_reason}
          </p>
        )}
        {editable && (
          <form
            className="workflow-form inline-workflow"
            onSubmit={(e) => {
              e.preventDefault();
              run(`/inspections/${data.id}/work`, {
                ...work,
                completed_date:
                  work.status === "completed" ? work.completed_date : null,
              });
            }}
          >
            <label>
              Observations de la visite
              <textarea
                rows={4}
                value={work.observations}
                onChange={(e) =>
                  setWork((w) => ({ ...w, observations: e.target.value }))
                }
              />
            </label>
            <label>
              Conclusion
              <textarea
                rows={3}
                value={work.conclusion}
                onChange={(e) =>
                  setWork((w) => ({ ...w, conclusion: e.target.value }))
                }
              />
            </label>
            <div className="workflow-columns">
              <label>
                Réalisation
                <select
                  aria-label="Réalisation"
                  value={work.status}
                  onChange={(e) =>
                    setWork((w) => ({ ...w, status: e.target.value }))
                  }
                >
                  <option value="in_progress">En cours</option>
                  <option value="completed">Terminée</option>
                </select>
              </label>
              {work.status === "completed" && (
                <label>
                  Date de réalisation
                  <input
                    type="date"
                    required
                    value={work.completed_date}
                    onChange={(e) =>
                      setWork((w) => ({ ...w, completed_date: e.target.value }))
                    }
                  />
                </label>
              )}
            </div>
            <div className="button-row">
              <button type="submit" className="btn btn-primary" disabled={busy}>
                Enregistrer la visite
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={onAnomaly}
              >
                <Plus size={15} />
                Proposer une anomalie
              </button>
            </div>
          </form>
        )}
        <div className="button-row">
          {editable && (
            <button
              className="btn btn-secondary"
              disabled={busy}
              onClick={() => run(`/inspections/${data.id}/submit`)}
            >
              <ClipboardCheck size={16} />
              Soumettre pour validation
            </button>
          )}
          {user!.role === "admin" && data.review_status === "submitted" && (
            <button
              className="btn btn-primary"
              onClick={() =>
                setAction({
                  title: "Valider l’inspection",
                  path: `/inspections/${data.id}/review`,
                  fields: [{ ...reasonField, required: false }],
                  map: (v) => ({ decision: "approve", reason: v.reason || "" }),
                })
              }
            >
              <CheckCircle2 size={16} />
              Valider l’inspection
            </button>
          )}
          {user!.role === "admin" &&
            !data.published &&
            ["submitted", "approved"].includes(data.review_status) && (
              <button
                className="btn btn-secondary"
                onClick={() =>
                  setAction({
                    title: "Demander des corrections",
                    path: `/inspections/${data.id}/review`,
                    fields: [reasonField],
                    map: (v) => ({
                      decision: "request_changes",
                      reason: v.reason,
                    }),
                  })
                }
              >
                Demander des corrections
              </button>
            )}
        </div>
      </div>
      {action && (
        <ActionDialog
          action={action}
          onClose={() => setAction(null)}
          onSaved={async () => {
            await onChanged();
            refresh();
          }}
        />
      )}
    </Panel>
  );
}

export function CaseWorkflow({
  kind,
  data,
  onChanged,
}: {
  kind: string;
  data: Entity;
  onChanged: () => Promise<void>;
}) {
  const { user, toast, refresh } = useApp();
  const admin = user!.role === "admin";
  const client = user!.role === "client";
  const [catalog, setCatalog] = useState<Catalog>({});
  const [action, setAction] = useState<Action | null>(null);
  const [form, setForm] = useState(false);
  useEffect(() => {
    if (!client)
      api<Catalog>("/catalog")
        .then(setCatalog)
        .catch((e) => toast(e.message, true));
  }, [client, data.id]);
  const changed = async () => {
    await onChanged();
    refresh();
  };
  const staff = staffOptions(catalog);
  const actionFor = (
    title: string,
    path: string,
    fields: Field[],
    initial?: any,
    map?: (v: any) => any,
  ) => setAction({ title, path, fields, initial, map });
  const holdFields: Field[] = [
    {
      key: "hold_reason",
      title: "Motif de l’attente",
      type: "select",
      required: true,
      options: [
        "missing_material",
        "access",
        "client_response",
        "internal_decision",
        "other",
      ].map((value) => ({ value, text: label(value) })),
    },
    {
      key: "hold_explanation",
      title: "Explication visible par le client",
      type: "textarea",
      required: true,
    },
    {
      key: "next_actor_id",
      title: "Responsable de la prochaine action",
      type: "select",
      required: true,
      options: [
        ...staff,
        ...Array.from(
          new Map(
            (catalog.apartments || [])
              .filter(
                (a) =>
                  a.owner_id &&
                  (a.id === data.apartment_id ||
                    data.recipient_apartment_ids?.includes(a.id)),
              )
              .map((a) => [
                a.owner_id,
                { value: a.owner_id, text: a.owner_name },
              ]),
          ).values(),
        ),
        ...(catalog.users || [])
          .filter((p) => p.role === "client" && p.id === data.client_id)
          .map((p) => ({ value: p.id, text: p.name })),
      ],
    },
    { key: "next_action", title: "Prochaine action attendue", required: true },
    {
      key: "follow_up_at",
      title: "Suivi ou relance prévu le",
      type: "datetime-local",
      required: true,
    },
  ];
  const closed =
    kind === "interventions"
      ? data.status === "closed"
      : ["resolved", "rejected"].includes(data.status);
  const awaiting = data.resolution_status === "awaiting_confirmation";
  function resolution(decision: string) {
    actionFor(
      decision === "persists"
        ? "Décrire le problème persistant"
        : "Décision de résolution",
      `/${kind}/${data.id}/resolution`,
      [
        reasonField,
        ...(decision === "resolve"
          ? [
              {
                key: "override_client",
                title:
                  "Validation administrative motivée, sans attendre une réponse client",
                type: "checkbox",
              } as Field,
            ]
          : []),
      ],
      {},
      (v) => ({
        decision,
        reason: v.reason,
        override_client: !!v.override_client,
      }),
    );
  }
  function reopen() {
    setAction({
      title: "Le problème persiste — demande de reprise",
      path: `/${kind}/${data.id}/reopen`,
      fields: [reasonField],
      photo: true,
    });
  }
  if (!["tickets", "anomalies", "interventions", "reopens"].includes(kind))
    return null;
  return (
    <>
      {kind === "interventions" && (
        <Panel
          className="section-spaced"
          title="Rendez-vous et accès"
          subtitle="Un créneau proposé reste à confirmer. L’échéance de traitement est indépendante du rendez-vous."
        >
          <div className="workflow-body">
            <div className="button-row">
              <CalendarDays size={19} />
              <Badge value={data.appointment_status} />
            </div>
            {data.scheduled_start ? (
              <p className="workflow-summary">
                Du {timestamp(data.scheduled_start)} au{" "}
                {timestamp(data.scheduled_end)}
              </p>
            ) : (
              <p className="workflow-help">Aucun créneau horaire proposé.</p>
            )}
            {data.due_at && (
              <p className="workflow-summary">
                Échéance de traitement : {timestamp(data.due_at)}
              </p>
            )}
            {data.client_availability && (
              <p className="workflow-help">
                Disponibilités proposées : {data.client_availability}
              </p>
            )}
            {data.access_instructions && (
              <p className="workflow-notice">
                Accès : {data.access_instructions}
              </p>
            )}
            {data.appointment_reason && (
              <p className="workflow-help">
                Dernier motif : {data.appointment_reason}
              </p>
            )}
            {data.cancellation_reason && (
              <p className="workflow-notice">
                Annulation : {data.cancellation_reason}
              </p>
            )}
            <div className="button-row">
              {admin &&
                !["closed", "completed", "cancelled"].includes(data.status) && (
                  <>
                    <button
                      className="btn btn-primary btn-sm"
                      disabled={!catalog.staff}
                      onClick={() =>
                        actionFor(
                          "Proposer ou reporter un rendez-vous",
                          `/interventions/${data.id}/appointment`,
                          [
                            {
                              key: "start",
                              title: "Début du créneau",
                              type: "datetime-local",
                              required: true,
                            },
                            {
                              key: "end",
                              title: "Fin du créneau",
                              type: "datetime-local",
                              required: true,
                            },
                            {
                              key: "technician_id",
                              title: "Technicien",
                              type: "select",
                              required: true,
                              options: staff.filter(
                                (p) =>
                                  catalog.staff?.find((s) => s.id === p.value)
                                    ?.role === "technician",
                              ),
                            },
                            {
                              key: "client_availability",
                              title: "Disponibilités du client",
                              type: "textarea",
                            },
                            {
                              key: "access_instructions",
                              title:
                                "Instructions d’accès communiquées aux personnes autorisées",
                              type: "textarea",
                            },
                            {
                              ...reasonField,
                              required: !!data.scheduled_start,
                            },
                            {
                              key: "allow_conflict",
                              title:
                                "Maintenir un conflit de créneau après justification explicite",
                              type: "checkbox",
                            },
                          ],
                          {
                            start: localTime(data.scheduled_start),
                            end: localTime(data.scheduled_end),
                            technician_id: data.technician_id || "",
                            client_availability: data.client_availability || "",
                            access_instructions: data.access_instructions || "",
                          },
                          (v) => ({
                            ...v,
                            start: utcTime(v.start),
                            end: utcTime(v.end),
                            technician_id: Number(v.technician_id),
                            allow_conflict: !!v.allow_conflict,
                            reason: v.reason || "",
                          }),
                        )
                      }
                    >
                      <Plus size={15} />
                      Proposer un créneau
                    </button>
                    <button
                      className="text-btn danger"
                      onClick={() =>
                        actionFor(
                          "Annuler l’intervention",
                          `/interventions/${data.id}/cancel`,
                          [reasonField],
                        )
                      }
                    >
                      Annuler avec un motif
                    </button>
                  </>
                )}
              {(client || admin) &&
                ["proposed", "change_requested", "confirmed"].includes(
                  data.appointment_status,
                ) && (
                  <>
                    <button
                      className="btn btn-secondary btn-sm"
                      onClick={() =>
                        actionFor(
                          "Confirmer le rendez-vous",
                          `/interventions/${data.id}/appointment-reply`,
                          admin ? [reasonField] : [],
                          {},
                          (v) => ({
                            decision: "confirm",
                            reason: v.reason || "",
                          }),
                        )
                      }
                    >
                      Confirmer ce rendez-vous
                    </button>
                    <button
                      className="btn btn-secondary btn-sm"
                      onClick={() =>
                        actionFor(
                          "Demander un autre créneau",
                          `/interventions/${data.id}/appointment-reply`,
                          [reasonField],
                          {},
                          (v) => ({
                            decision: "request_change",
                            reason: v.reason,
                          }),
                        )
                      }
                    >
                      Demander un autre créneau
                    </button>
                  </>
                )}
            </div>
          </div>
        </Panel>
      )}
      {["tickets", "anomalies", "interventions"].includes(kind) && (
        <Panel
          title={
            kind === "interventions"
              ? "Prochaine action et résultat des travaux"
              : "Suivi du problème et résolution"
          }
          className="section-spaced"
        >
          <div className="workflow-body">
            {kind === "interventions" && data.status === "closed" && (
              <p className="workflow-notice">
                Les travaux sont clôturés. Cela ne prouve pas, à lui seul, que
                le problème est résolu.
              </p>
            )}
            {data.resolution_status && (
              <div className="button-row">
                <Badge value={data.resolution_status} />
              </div>
            )}
            {data.hold_explanation && (
              <p className="workflow-notice">
                {label(data.hold_reason)} : {data.hold_explanation}
              </p>
            )}
            {data.next_action && (
              <p className="workflow-summary">
                À faire : {data.next_action}
                <br />
                Responsable : {data.next_actor_name || "À préciser"}
                {data.follow_up_at && (
                  <> · Suivi le {timestamp(data.follow_up_at)}</>
                )}
              </p>
            )}
            {data.rejection_reason && (
              <p className="workflow-notice">
                Motif du rejet : {data.rejection_reason}
              </p>
            )}
            {awaiting && (
              <p className="workflow-help">
                Merci de confirmer le résultat. Une décision administrative
                motivée reste possible ; le délai de retour normal est de 7
                jours, jusqu’au {timestamp(data.confirmation_due_at)}.
              </p>
            )}
            {data.control_inspection_id && (
              <Link
                className="text-link"
                to={`/app/inspections/${data.control_inspection_id}`}
              >
                Visite de contrôle associée <ClipboardCheck size={15} />
              </Link>
            )}
            <div className="button-row">
              {(admin || (kind === "interventions" && !client)) &&
                ![
                  "closed",
                  "completed",
                  "cancelled",
                  "resolved",
                  "rejected",
                ].includes(data.status) && (
                  <button
                    className="btn btn-secondary btn-sm"
                    disabled={!catalog.staff}
                    onClick={() =>
                      actionFor(
                        "Expliquer une mise en attente",
                        `/${kind}/${data.id}/hold`,
                        holdFields,
                        {},
                        (v) => ({
                          ...v,
                          next_actor_id: Number(v.next_actor_id),
                          follow_up_at: utcTime(v.follow_up_at),
                        }),
                      )
                    }
                  >
                    <Clock3 size={15} />
                    Mettre en attente
                  </button>
                )}
              {data.status === "on_hold" &&
                (admin || (kind === "interventions" && !client)) && (
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() =>
                      actionFor(
                        "Reprendre le traitement",
                        `/${kind}/${data.id}/resume`,
                        [reasonField],
                      )
                    }
                  >
                    Reprendre le traitement
                  </button>
                )}
              {admin && ["tickets", "anomalies"].includes(kind) && (
                <>
                  <button
                    className="btn btn-secondary btn-sm"
                    disabled={!catalog.staff}
                    onClick={() =>
                      actionFor(
                        "Désigner un responsable du dossier",
                        `/${kind}/${data.id}/triage`,
                        [
                          {
                            key: "assignee_id",
                            title: "Responsable",
                            type: "select",
                            required: true,
                            options: staff,
                          },
                        ],
                        {},
                        (v) => ({ assignee_id: Number(v.assignee_id) }),
                      )
                    }
                  >
                    Désigner un responsable
                  </button>
                  {data.status !== "resolved" && (
                    <>
                      <button
                        className="btn btn-secondary btn-sm"
                        onClick={() => resolution("request_confirmation")}
                      >
                        Demander la confirmation du client
                      </button>
                      <button
                        className="btn btn-primary btn-sm"
                        onClick={() => resolution("resolve")}
                      >
                        Confirmer la résolution
                      </button>
                      <button
                        className="btn btn-secondary btn-sm"
                        disabled={!catalog.staff}
                        onClick={() =>
                          actionFor(
                            "Planifier une visite de contrôle",
                            `/${kind}/${data.id}/control-visit`,
                            [
                              {
                                key: "scheduled_date",
                                title: "Date prévue",
                                type: "date",
                                required: true,
                              },
                              {
                                key: "responsible_id",
                                title: "Responsable de la visite",
                                type: "select",
                                required: true,
                                options: staff,
                              },
                              reasonField,
                            ],
                            {},
                            (v) => ({
                              ...v,
                              responsible_id: Number(v.responsible_id),
                            }),
                          )
                        }
                      >
                        Prévoir un contrôle
                      </button>
                    </>
                  )}
                </>
              )}
              {admin &&
                kind === "tickets" &&
                !["resolved", "rejected"].includes(data.status) && (
                  <button
                    className="text-btn danger"
                    onClick={() =>
                      actionFor(
                        "Rejeter le signalement avec une explication",
                        `/tickets/${data.id}/status`,
                        [reasonField],
                        {},
                        (v) => ({ status: "rejected", reason: v.reason }),
                      )
                    }
                  >
                    Rejeter avec un motif
                  </button>
                )}
              {client && awaiting && (
                <>
                  <button
                    className="btn btn-primary btn-sm"
                    onClick={() =>
                      actionFor(
                        "Confirmer que le problème est réglé",
                        `/${kind}/${data.id}/resolution`,
                        [],
                        {},
                        () => ({
                          decision: "confirm",
                          reason: "Le problème est réglé.",
                        }),
                      )
                    }
                  >
                    Le problème est réglé
                  </button>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => resolution("persists")}
                  >
                    Le problème persiste
                  </button>
                </>
              )}
              {client && closed && (
                <button className="btn btn-secondary" onClick={reopen}>
                  <RotateCcw size={16} />
                  Le problème persiste
                </button>
              )}
            </div>
            {data.resolution_decisions?.length > 0 && (
              <div className="decision-list">
                {data.resolution_decisions.map((d: Entity) => (
                  <article key={d.id}>
                    <strong>
                      {label(d.decision)} · {d.actor_name}
                    </strong>
                    <p>{d.reason}</p>
                    <small>{timestamp(d.created_at)}</small>
                  </article>
                ))}
              </div>
            )}
          </div>
        </Panel>
      )}
      {kind === "reopens" && (
        <Panel
          title="Examen de la demande de reprise"
          className="section-spaced"
        >
          <div className="workflow-body">
            <p className="prose-text">{data.reason}</p>
            <Link
              className="text-link"
              to={`/app/${data.parent_kind}/${data.parent_id}`}
            >
              Dossier initial : {data.parent_title}
            </Link>
            {data.decision_reason && (
              <p className="workflow-notice">
                Décision de {data.decided_by_name} le{" "}
                {timestamp(data.decided_at)} : {data.decision_reason}
              </p>
            )}
            {admin && ["pending", "accepted"].includes(data.status) && (
              <div className="button-row">
                <button
                  className="btn btn-secondary"
                  onClick={() =>
                    actionFor(
                      "Décider de la reprise",
                      `/reopens/${data.id}/decision`,
                      [
                        {
                          key: "status",
                          title: "Décision",
                          type: "select",
                          required: true,
                          options: [
                            {
                              value: "accepted",
                              text: "Accepter et organiser la suite",
                            },
                            {
                              value: "rejected",
                              text: "Rejeter avec un motif",
                            },
                            {
                              value: "completed",
                              text: "Terminer le suivi de reprise",
                            },
                          ],
                        },
                        reasonField,
                      ],
                    )
                  }
                >
                  Examiner la demande
                </button>
                {data.status === "accepted" && (
                  <button
                    className="btn btn-primary"
                    onClick={() => setForm(true)}
                  >
                    Programmer les travaux de reprise
                  </button>
                )}
              </div>
            )}
          </div>
        </Panel>
      )}
      {data.events?.length > 0 && (
        <Panel
          title="Historique des décisions et rendez-vous"
          className="section-spaced"
        >
          <div className="decision-list workflow-body">
            {data.events.map((e: Entity) => (
              <article key={e.id}>
                <strong>
                  {e.action}{" "}
                  {e.visibility === "internal" && (
                    <span className="internal-tag">Interne</span>
                  )}
                </strong>
                <p>{e.payload.reason || e.payload.next_action || ""}</p>
                {e.payload.start && (
                  <p>
                    Du {timestamp(e.payload.start)} au{" "}
                    {timestamp(e.payload.end)}
                  </p>
                )}
                <small>
                  {e.actor_name} · {timestamp(e.created_at)}
                </small>
              </article>
            ))}
          </div>
        </Panel>
      )}
      {action && (
        <ActionDialog
          action={action}
          onClose={() => setAction(null)}
          onSaved={changed}
        />
      )}
      {form && (
        <EntityForm
          kind="interventions"
          initial={{
            title: `Reprise : ${data.parent_title}`,
            description: data.reason,
            building_id: data.building_id,
            apartment_id: data.apartment_id,
            zone_id: data.zone_id,
            ticket_id: data.ticket_id,
            anomaly_id: data.anomaly_id,
            reopen_request_id: data.id,
          }}
          onClose={() => setForm(false)}
          onSaved={async () => {
            await changed();
          }}
        />
      )}
    </>
  );
}
