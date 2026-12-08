import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  ArrowUpRight,
  Building2,
  ChevronLeft,
  ChevronRight,
  FileText,
  LoaderCircle,
  SearchX,
  X,
} from "lucide-react";
import { label } from "./labels";
import { api, download } from "./api";
import { placeLabel, partLabel } from "./naming";
import { useApp } from "./context";
import type { Entity } from "./types";

export function Brand({ light = false }: { light?: boolean }) {
  return (
    <div className={`brand ${light ? "brand-light" : ""}`}>
      <span className="brand-mark">
        <Building2 size={22} strokeWidth={1.65} />
      </span>
      <span>
        résidia<span className="brand-dot">.</span>
      </span>
    </div>
  );
}
export function Badge({
  value,
  children,
}: {
  value?: string;
  children?: ReactNode;
}) {
  return (
    <span className={`badge badge-${value || "neutral"}`}>
      <i />
      {children || label(value || "")}
    </span>
  );
}
export function Loading({
  text = "Chargement de votre espace…",
}: {
  text?: string;
}) {
  return (
    <div className="loading" role="status">
      <LoaderCircle className="spin" size={24} />
      <span>{text}</span>
    </div>
  );
}
export function ErrorState({
  message,
  retry,
}: {
  message: string;
  retry?: () => void;
}) {
  return (
    <div className="error-state" role="alert">
      <p>{message}</p>
      {retry && (
        <button className="btn btn-secondary" onClick={retry}>
          Réessayer
        </button>
      )}
    </div>
  );
}
export function Empty({
  title = "Aucun résultat",
  description = "Les éléments apparaîtront ici dès leur création.",
  action,
}: {
  title?: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <span className="empty-icon">
        <SearchX size={27} />
      </span>
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}
export function PageHeader({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow?: string;
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      <div className="page-actions">{children}</div>
    </div>
  );
}
export function Panel({
  title,
  subtitle,
  action,
  children,
  className = "",
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      <div className="panel-heading">
        <div>
          <h2>{title}</h2>
          {subtitle && <p>{subtitle}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
export function Modal({
  title,
  subtitle,
  children,
  onClose,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
    return () => ref.current?.close();
  }, []);
  return (
    <dialog
      className="modal"
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-heading">
        <div>
          <h2>{title}</h2>
          {subtitle && <p>{subtitle}</p>}
        </div>
        <button className="icon-btn" aria-label="Fermer" onClick={onClose}>
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function Pagination({
  page,
  total,
  pageSize = 12,
  onChange,
}: {
  page: number;
  total: number;
  pageSize?: number;
  onChange: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="pagination">
      <span>
        {total
          ? `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)}`
          : "0"}{" "}
        sur {total} résultat{total > 1 ? "s" : ""}
      </span>
      <div>
        <button
          className="icon-btn"
          aria-label="Page précédente"
          disabled={page === 1}
          onClick={() => onChange(page - 1)}
        >
          <ChevronLeft size={17} />
        </button>
        <span>
          Page {page} sur {pages}
        </span>
        <button
          className="icon-btn"
          aria-label="Page suivante"
          disabled={page >= pages}
          onClick={() => onChange(page + 1)}
        >
          <ChevronRight size={17} />
        </button>
      </div>
    </div>
  );
}
export function PrivateFile({
  file,
  onRefresh,
  canSelect = false,
  canDelete = false,
}: {
  file: Entity;
  onRefresh?: () => void;
  canSelect?: boolean;
  canDelete?: boolean;
}) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { toast } = useApp();
  const missing = file.file_available === false; // A-16: record kept, file lost
  useEffect(() => {
    if (missing || !file.content_type.startsWith("image/")) return;
    const controller = new AbortController();
    let objectUrl = "";
    api<Blob>(`/attachments/${file.id}`, {
      headers: { Accept: "application/octet-stream" },
      signal: controller.signal,
    })
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch((e) => {
        if (e.name !== "AbortError") setError(e.message);
      });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [file.id, file.content_type, missing]);
  async function remove() {
    if (!window.confirm("Supprimer définitivement cette pièce jointe ?"))
      return;
    setBusy(true);
    try {
      await api(`/attachments/${file.id}`, { method: "DELETE" });
      toast("Pièce jointe supprimée.");
      onRefresh?.();
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="file-card">
      <button
        className="file-preview"
        disabled={missing}
        title={missing ? "Fichier indisponible : il a été perdu et n’est pas recréé." : undefined}
        onClick={() =>
          download(`/attachments/${file.id}`, file.filename).catch((e) =>
            toast(e.message, true),
          )
        }
        aria-label={missing ? `${file.filename} : fichier indisponible` : `Télécharger ${file.filename}`}
      >
        {url ? <img src={url} alt={file.filename} /> : <FileText size={30} />}
        <span className="file-download">
          <ArrowUpRight size={19} />
        </span>
      </button>
      <div className="file-caption">
        {file.visibility === "internal" && (
          <span className="internal-tag">Interne</span>
        )}
        <strong title={file.filename}>{file.filename}</strong>
        {missing && <span className="internal-tag">Fichier indisponible</span>}
        <span>
          {label(file.phase)} · {Math.ceil(file.size / 1024)} Ko
        </span>
        {file.source_metadata?.run_id && <small>{file.source_metadata.run_id} · waypoint {file.source_metadata.waypoint ?? "?"} · {partLabel(file.source_metadata.facade_ref, "façade à établir")}</small>}
        {file.source_metadata?.apartment_ref
          ? <small data-testid="photo-apartment" title="Secteur présumé : la source ne fournit ni cloisons ni lien fenêtres-logement">Secteur présumé de {placeLabel(file.source_metadata.apartment_ref)} · {file.source_metadata.apartment_association === "exclusive" ? "image entièrement dans le secteur" : `image à ${Math.round((file.source_metadata.apartment_shares?.[file.source_metadata.apartment_ref] ?? 0) * 100)} % dans le secteur`} · calculé sur la pose réelle</small>
          : file.source_metadata?.apartment_candidates?.length > 0 && <small>Appartements candidats : {file.source_metadata.apartment_candidates.map((r: string) => placeLabel(r)).join(", ")} · attribution à confirmer</small>}
        {error && <small role="alert">{error}</small>}
        {canSelect && (
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={file.include_in_report}
              onChange={async (e) => {
                try {
                  await api(
                    `/attachments/${file.id}/report-selection?selected=${e.target.checked}`,
                    { method: "PATCH" },
                  );
                  onRefresh?.();
                } catch (err) {
                  toast((err as Error).message, true);
                }
              }}
            />
            Inclure au rapport
          </label>
        )}
        {canDelete && (
          <button className="text-btn danger" disabled={busy} onClick={remove}>
            Supprimer
          </button>
        )}
      </div>
    </div>
  );
}
