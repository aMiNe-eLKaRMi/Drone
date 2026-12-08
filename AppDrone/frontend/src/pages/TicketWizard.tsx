import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  LoaderCircle,
  Upload,
  X,
} from "lucide-react";
import { api, post } from "../api";
import { Modal, Loading, ErrorState } from "../components";
import { useApp } from "../context";
import { label } from "../labels";
import type { Catalog, Entity } from "../types";

export function TicketWizard({
  initial,
  onClose,
  onSaved,
}: {
  initial?: Partial<Entity>;
  onClose: () => void;
  onSaved?: (row: Entity) => void;
}) {
  const { user, refresh, toast } = useApp();
  const navigate = useNavigate();
  const key = `residia.ticket-draft.${user!.id}.${initial?.apartment_id || "all"}`;
  const [draft, setDraft] = useState<Record<string, any>>(() => {
    try {
      return (
        JSON.parse(sessionStorage.getItem(key) || "null") || {
          target: "apartment",
          apartment_id: initial?.apartment_id || "",
          zone_id: "",
          title: "",
          category: "other",
          description: "",
          availability: "",
          submission_key: crypto.randomUUID(),
        }
      );
    } catch {
      return {
        target: "apartment",
        apartment_id: initial?.apartment_id || "",
        submission_key: crypto.randomUUID(),
      };
    }
  });
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [step, setStep] = useState(1);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const created = useRef<Entity | null>(null);
  const uploaded = useRef(0);
  useEffect(() => {
    const c = new AbortController();
    api<Catalog>("/catalog", { signal: c.signal })
      .then(setCatalog)
      .catch((e) => {
        if (e.name !== "AbortError") setError(e.message);
      });
    return () => c.abort();
  }, []);
  useEffect(() => {
    sessionStorage.setItem(key, JSON.stringify(draft));
  }, [draft, key]);
  const change = (name: string, value: any) =>
    setDraft((d) => ({ ...d, [name]: value }));
  function next() {
    setError("");
    if (
      step === 1 &&
      !draft[draft.target === "zone" ? "zone_id" : "apartment_id"]
    ) {
      setError("Choisissez le bien ou la partie commune concernée.");
      return;
    }
    if (step === 2 && String(draft.title || "").trim().length < 3) {
      setError("Précisez un titre de trois caractères minimum.");
      return;
    }
    if (step === 3 && String(draft.description || "").trim().length < 10) {
      setError("Décrivez la situation en dix caractères minimum.");
      return;
    }
    setStep((s) => s + 1);
  }
  async function send() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      if (!created.current)
        created.current = await post<Entity>("/tickets", {
          apartment_id:
            draft.target === "apartment" ? Number(draft.apartment_id) : null,
          zone_id: draft.target === "zone" ? Number(draft.zone_id) : null,
          title: draft.title,
          category: draft.category || "other",
          description: draft.description,
          availability: draft.availability || "",
          submission_key: draft.submission_key,
        });
      for (let i = uploaded.current; i < files.length; i++) {
        const body = new FormData();
        body.append("resource_type", "tickets");
        body.append("resource_id", String(created.current.id));
        body.append("file", files[i]);
        await api("/attachments", { method: "POST", body });
        uploaded.current = i + 1;
      }
      const row = created.current;
      sessionStorage.removeItem(key);
      toast(`Signalement ${row.reference} enregistré.`);
      refresh();
      onSaved?.(row);
      onClose();
      navigate(`/app/tickets/${row.id}`);
    } catch (e) {
      setError(
        `${created.current ? `Le dossier ${created.current.reference} est créé. Réessayez l’envoi des pièces restantes : ` : ""}${(e as Error).message}`,
      );
    } finally {
      setBusy(false);
    }
  }
  const place =
    draft.target === "zone"
      ? catalog?.zones?.find((z) => z.id === Number(draft.zone_id))
      : catalog?.apartments?.find((a) => a.id === Number(draft.apartment_id));
  return (
    <Modal
      title="Signaler un problème"
      subtitle="Quelques étapes pour préparer une demande précise."
      onClose={() => {
        if (!busy) onClose();
      }}
    >
      <div className="wizard-steps" aria-label={`Étape ${step} sur 4`}>
        {["Le lieu", "Le problème", "Les détails", "Vérification"].map(
          (name, i) => (
            <span className={step >= i + 1 ? "current" : ""} key={name}>
              <b>{i + 1}</b>
              {name}
            </span>
          ),
        )}
      </div>
      {!catalog ? (
        error ? (
          <ErrorState message={error} />
        ) : (
          <Loading />
        )
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            step < 4 ? next() : send();
          }}
        >
          <div className="workflow-form wizard-body">
            {step === 1 && (
              <>
                <label>
                  Lieu concerné
                  <select
                    value={draft.target}
                    onChange={(e) => change("target", e.target.value)}
                  >
                    <option value="apartment">Un de mes appartements</option>
                    <option value="zone">Une partie commune autorisée</option>
                  </select>
                </label>
                {draft.target === "apartment" ? (
                  <label>
                    Appartement concerné
                    <select
                      required
                      value={draft.apartment_id || ""}
                      onChange={(e) => change("apartment_id", e.target.value)}
                    >
                      <option value="">Choisir mon bien…</option>
                      {catalog.apartments.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.code || a.reference} · {a.building_name} · {a.residence_name}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : (
                  <label>
                    Partie commune
                    <select
                      required
                      value={draft.zone_id || ""}
                      onChange={(e) => change("zone_id", e.target.value)}
                    >
                      <option value="">Choisir une partie commune…</option>
                      {catalog.zones?.map((z) => (
                        <option key={z.id} value={z.id}>
                          {z.name} · {z.building_name} · {z.residence_name}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <p className="workflow-help">
                  Seuls vos biens et les parties communes des bâtiments où vous êtes
                  propriétaire sont proposés.
                </p>
              </>
            )}
            {step === 2 && (
              <>
                <label>
                  Quel problème rencontrez-vous ?
                  <input
                    value={draft.title || ""}
                    required
                    minLength={3}
                    maxLength={200}
                    onChange={(e) => change("title", e.target.value)}
                  />
                </label>
                <label>
                  Catégorie
                  <select
                    aria-label="Catégorie"
                    value={draft.category || "other"}
                    onChange={(e) => change("category", e.target.value)}
                  >
                    {[
                      "crack",
                      "humidity",
                      "corrosion",
                      "detachment",
                      "erosion",
                      "other",
                    ].map((v) => (
                      <option key={v} value={v}>
                        {label(v)}
                      </option>
                    ))}
                  </select>
                </label>
              </>
            )}
            {step === 3 && (
              <>
                <label>
                  Décrivez le problème
                  <textarea
                    rows={5}
                    value={draft.description || ""}
                    required
                    minLength={10}
                    maxLength={20000}
                    onChange={(e) => change("description", e.target.value)}
                  />
                </label>
                <label>
                  Vos disponibilités
                  <input
                    value={draft.availability || ""}
                    maxLength={400}
                    placeholder="Par exemple : mardi après 15 h"
                    onChange={(e) => change("availability", e.target.value)}
                  />
                </label>
                <label className="upload-picker">
                  <Upload size={18} />
                  Ajouter des photos ou documents
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp,application/pdf"
                    multiple
                    onChange={(e) => {
                      const selected = Array.from(e.target.files || []);
                      if (selected.some((f) => f.size > 10 * 1024 * 1024)) {
                        setError("Chaque fichier doit faire au plus 10 Mo.");
                        return;
                      }
                      setFiles((f) => [...f, ...selected]);
                      setError("");
                      e.target.value = "";
                    }}
                  />
                </label>
                <ul className="wizard-files">
                  {files.map((f, i) => (
                    <li key={i}>
                      {f.name}
                      <button
                        type="button"
                        aria-label={`Retirer ${f.name}`}
                        onClick={() =>
                          setFiles((old) => old.filter((_, n) => n !== i))
                        }
                      >
                        <X size={15} />
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
            {step === 4 && (
              <div className="wizard-summary">
                <h3>Vérifiez votre demande</h3>
                <dl>
                  <dt>Lieu</dt>
                  <dd>
                    {place?.code || place?.reference || place?.name} · {place?.residence_name}
                  </dd>
                  <dt>Problème</dt>
                  <dd>
                    {draft.title} — {label(draft.category)}
                  </dd>
                  <dt>Description</dt>
                  <dd>{draft.description}</dd>
                  <dt>Disponibilités</dt>
                  <dd>{draft.availability || "Non précisées"}</dd>
                  <dt>Pièces jointes</dt>
                  <dd>{files.length} fichier(s)</dd>
                </dl>
                <p>
                  Votre brouillon est conservé dans cet onglet si une validation
                  échoue. L’envoi est identifié pour éviter la création de
                  doublons.
                </p>
              </div>
            )}
          </div>
          {error && (
            <div className="form-error" role="alert">
              {error}
            </div>
          )}
          <div className="modal-footer">
            {step > 1 && (
              <button
                className="btn btn-secondary"
                type="button"
                disabled={busy || !!created.current}
                onClick={() => setStep((s) => s - 1)}
              >
                <ArrowLeft size={16} />
                Retour
              </button>
            )}
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? (
                <LoaderCircle size={16} className="spin" />
              ) : step === 4 ? (
                <CheckCircle2 size={16} />
              ) : (
                <ArrowRight size={16} />
              )}{" "}
              {step === 4 ? "Envoyer mon signalement" : "Continuer"}
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}
