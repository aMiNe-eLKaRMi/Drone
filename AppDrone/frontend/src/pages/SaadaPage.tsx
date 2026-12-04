import { lazy, Suspense, useEffect, useState } from "react";
import { Building2, Home, Layers3, RotateCcw } from "lucide-react";
import { api, post } from "../api";
import { PageHeader } from "../components";
import { useApp } from "../context";

type Apartment = { id: number; reference: string; code?: string; floor: number; surface: number | null; rooms: number | null };
type Zone = { id: number; reference: string; name: string; floor: number | null; apartment_count?: number };
type Building = { id: number; reference: string; name: string; code?: string; label?: string; center_odom?: number[] | null; apartments: Apartment[]; floors: Zone[]; facades: Zone[] };
type Tree = { imported: boolean; residence: { id: number; name: string; reference: string } | null; buildings: Building[]; floor_count?: number; facade_count?: number; apartment_count?: number };
const ModelViewer = lazy(() => import("./SaadaModelViewer").then((module) => ({ default: module.SaadaModelViewer })));

export function SaadaPage() {
  const { user, toast } = useApp();
  const [tree, setTree] = useState<Tree | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const admin = user?.role === "admin";

  async function load() {
    setError("");
    try { setTree(await api<Tree>("/saada/tree")); }
    catch (e) { setError((e as Error).message); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, []);

  async function importInventory() {
    setBusy(true);
    try {
      const result = await post<any>("/saada/import");
      toast(`Inventaire Saada chargé · ${result.buildings} bâtiments, ${result.floors} étages, ${result.facades} façades, ${result.apartments} appartements.`);
      await load();
    } catch (e) { toast((e as Error).message, true); }
    finally { setBusy(false); }
  }

  const buildings = tree?.buildings || [];
  const floors = tree?.floor_count ?? buildings.reduce((n, b) => n + b.floors.length, 0);
  const facades = tree?.facade_count ?? buildings.reduce((n, b) => n + b.facades.length, 0);
  const apartments = tree?.apartment_count ?? buildings.reduce((n, b) => n + b.apartments.length, 0);

  return <div className="saada-page saada-residence-page">
    <PageHeader title="Résidence Saada" description="Inventaire réel et modèle 3D du simulateur." />
    {error && <div className="panel saada-inline-error" role="alert">{error} <button className="btn btn-secondary" onClick={() => void load()}>Réessayer</button></div>}
    {loading ? <div className="panel saada-empty" role="status">Chargement de l’inventaire Saada…</div> : !tree?.imported ? <section className="panel saada-empty">
      <strong>Inventaire Saada non chargé</strong><p>Les bâtiments, étages, façades et appartements seront importés depuis les métadonnées du simulateur.</p>
      {admin && <button className="btn btn-primary" disabled={busy} onClick={importInventory}>{busy ? "Import en cours…" : "Importer l’inventaire Saada"}</button>}
    </section> : <>
      <section className="saada-inventory-stats" aria-label="Résumé de l’inventaire réel">
        <article><Building2/><strong>{buildings.length}</strong><span>bâtiments</span></article>
        <article><Layers3/><strong>{floors}</strong><span>étages</span></article>
        <article><RotateCcw/><strong>{facades}</strong><span>façades</span></article>
        <article><Home/><strong>{apartments}</strong><span>appartements</span></article>
      </section>
      <Suspense fallback={<div className="panel saada-model-loading">Chargement du modèle 3D…</div>}>
        <ModelViewer position={null} receivedAt={null} acquisitionAt={null} yaw={null} missionActive={false} buildings={buildings}/>
      </Suspense>
      <section className="panel saada-inventory-panel">
        <div className="saada-section-title"><div><span className="eyebrow">INVENTAIRE</span><h2>Bâtiments et appartements</h2><p>Chaque bâtiment porte une lettre et chaque appartement le numéro de sa position dans le bâtiment (A1, A2, …). Survolez un nom pour voir sa référence technique.</p></div></div>
        <div className="saada-building-grid">{buildings.map((building) => {
          const floors = [...new Set(building.apartments.map((a) => a.floor))].sort((a, b) => a - b);
          return <details className="saada-building-card" key={building.reference}>
          <summary title={building.reference}><span><strong>{building.label || building.reference}</strong><small>{building.apartments.length} appartements · {floors.length} étages · {building.facades.length} façades</small></span></summary>
          <div className="saada-building-detail">
            <h3>Appartements par étage</h3>
            {floors.map((floor) => <p key={floor}><strong>Étage {floor}</strong> · {building.apartments.filter((apt) => apt.floor === floor).map((apt) => <span key={apt.id} className="saada-apartment-code" title={apt.reference}>{apt.code || apt.reference}</span>)}</p>)}
            <h3>Façades</h3><p>{building.facades.length ? building.facades.map((facade) => facade.name).join(" · ") : "Aucune façade identifiée dans l’inventaire."}</p>
          </div>
        </details>;})}</div>
      </section>
    </>}
  </div>;
}
