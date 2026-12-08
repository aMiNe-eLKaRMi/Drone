import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { ImageOff } from "lucide-react";
import { useHubImage } from "../../hub";

export function Skeleton({ rows = 3, height = 96 }: { rows?: number; height?: number }) {
  return (
    <div className="hx-skeleton-list" aria-busy="true" aria-label="Chargement">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="hx-skeleton" style={{ height }} />
      ))}
    </div>
  );
}

export function Pill({ tone, children }: { tone: string; children: ReactNode }) {
  return <span className={`hx-pill hx-pill-${tone}`}>{children}</span>;
}

export function Stat({ label, value, hint, tone = "neutral" }: { label: string; value: ReactNode; hint?: string; tone?: string }) {
  return (
    <div className={`hx-stat hx-stat-${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      {hint && <small>{hint}</small>}
    </div>
  );
}

export function Section({ id, title, subtitle, action, children }: {
  id?: string; title: string; subtitle?: string; action?: ReactNode; children: ReactNode;
}) {
  return (
    <section className="hx-section" id={id} aria-labelledby={id ? `${id}-title` : undefined}>
      <header className="hx-section-head">
        <div>
          <h2 id={id ? `${id}-title` : undefined}>{title}</h2>
          {subtitle && <p>{subtitle}</p>}
        </div>
        {action && <div className="hx-section-action">{action}</div>}
      </header>
      {children}
    </section>
  );
}

/** Thumbnail loaded only when it scrolls into view. */
export function Thumb({ photoId, alt, size = "thumb" }: { photoId: number; alt: string; size?: "thumb" | "full" }) {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (!("IntersectionObserver" in window)) {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        setVisible(true);
        observer.disconnect();
      }
    }, { rootMargin: "200px" });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  const { url, error } = useHubImage(visible ? `/hub/photos/${photoId}/image?size=${size}` : null);
  return (
    <div ref={ref} className="hx-thumb">
      {url ? <img src={url} alt={alt} loading="lazy" /> : error ? (
        <span className="hx-thumb-empty"><ImageOff size={20} /> Image indisponible</span>
      ) : <span className="hx-thumb-loading" />}
    </div>
  );
}

export function ProgressBar({ value, total, label }: { value: number; total: number; label: string }) {
  const pct = total ? Math.round((value / total) * 100) : 0;
  return (
    <div className="hx-progress" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={value} aria-label={label}>
      <div className="hx-progress-head">
        <span>{label}</span>
        <strong>{value} sur {total} · {pct} %</strong>
      </div>
      <div className="hx-progress-track"><span style={{ width: `${pct}%` }} /></div>
    </div>
  );
}

export function EmptyState({ title, text, action, icon }: { title: string; text: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="hx-empty">
      {icon && <span className="hx-empty-icon">{icon}</span>}
      <strong>{title}</strong>
      <p>{text}</p>
      {action}
    </div>
  );
}
