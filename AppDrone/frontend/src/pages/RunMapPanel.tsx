import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { api } from "../api";

// Phase 4: what the DRONE'S SENSORS reconstructed during one run, shown apart
// from the architectural model of the Résidence Saada (which is a design file,
// not a scan). Layers: OctoMap occupied voxels, planned waypoints, flown path,
// EKF2 estimated positions. All in the run's navigation frame (odom).
type RunMap = {
  run_id: string; frame: string;
  octomap: { available: boolean; voxels?: number; shown?: number; points?: number[][]; reason?: string; resolution_m?: number };
  planned: number[][]; flown: number[][]; estimated: number[][]; flown_source: string | null;
};

const COLORS = { map: 0x5b7f9e, planned: 0xe08a1e, flown: 0x2f8f5b, estimated: 0x8a4fbf };

export function RunMapPanel({ missionId, runs }: { missionId: string; runs: { run_id: string }[] }) {
  const [runId, setRunId] = useState(runs.at(-1)?.run_id || ""), [data, setData] = useState<RunMap | null>(null), [error, setError] = useState("");
  const holder = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!runId) return; let active = true; setData(null); setError("");
    api<RunMap>(`/saada/missions/${missionId}/runs/${runId}/map`).then(v => { if (active) setData(v); }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [missionId, runId]);
  useEffect(() => {
    const node = holder.current; if (!node || !data) return;
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer.setSize(node.clientWidth, node.clientHeight);
    node.appendChild(renderer.domElement);
    const scene = new THREE.Scene(); scene.background = new THREE.Color(0xf3f6f2);
    // odom is ENU (z up); three.js is y up: (x, y, z) -> (x, z, -y).
    const v = (p: number[]) => new THREE.Vector3(p[0], p[2], -p[1]);
    const all: THREE.Vector3[] = [];
    const add = (obj: THREE.Object3D) => scene.add(obj);
    if (data.octomap.available && data.octomap.points?.length) {
      const g = new THREE.BufferGeometry().setFromPoints(data.octomap.points.map(v));
      add(new THREE.Points(g, new THREE.PointsMaterial({ color: COLORS.map, size: 0.35 })));
      data.octomap.points.forEach(p => all.push(v(p)));
    }
    const line = (pts: number[][], color: number, dashed = false) => {
      if (pts.length < 2) return;
      const g = new THREE.BufferGeometry().setFromPoints(pts.map(v));
      const m = dashed ? new THREE.LineDashedMaterial({ color, dashSize: 0.6, gapSize: 0.4 }) : new THREE.LineBasicMaterial({ color });
      const l = new THREE.Line(g, m); if (dashed) l.computeLineDistances(); add(l); pts.forEach(p => all.push(v(p)));
    };
    line(data.flown, COLORS.flown); line(data.estimated, COLORS.estimated, true);
    data.planned.forEach(p => { const s = new THREE.Mesh(new THREE.SphereGeometry(0.35), new THREE.MeshBasicMaterial({ color: COLORS.planned })); s.position.copy(v(p)); add(s); all.push(v(p)); });
    add(new THREE.AxesHelper(2));
    const box = new THREE.Box3().setFromPoints(all.length ? all : [new THREE.Vector3()]);
    const centre = box.getCenter(new THREE.Vector3()), size = Math.max(5, box.getSize(new THREE.Vector3()).length());
    const camera = new THREE.PerspectiveCamera(50, node.clientWidth / node.clientHeight, 0.1, size * 10);
    camera.position.copy(centre.clone().add(new THREE.Vector3(size * 0.6, size * 0.5, size * 0.6)));
    const controls = new OrbitControls(camera, renderer.domElement); controls.target.copy(centre); controls.update();
    let frame = 0; const loop = () => { frame = requestAnimationFrame(loop); controls.update(); renderer.render(scene, camera); }; loop();
    const resize = () => { renderer.setSize(node.clientWidth, node.clientHeight); camera.aspect = node.clientWidth / node.clientHeight; camera.updateProjectionMatrix(); };
    window.addEventListener("resize", resize);
    return () => { cancelAnimationFrame(frame); window.removeEventListener("resize", resize); controls.dispose(); renderer.dispose(); scene.traverse(o => { const m = o as THREE.Mesh; m.geometry?.dispose(); (m.material as THREE.Material | undefined)?.dispose?.(); }); node.removeChild(renderer.domElement); };
  }, [data]);
  if (!runs.length) return null;
  return <section className="saada-runmap" aria-labelledby="runmap-title" data-testid="run-map">
    <h3 id="runmap-title">Carte reconstruite par les capteurs du drone</h3>
    <p className="muted">Ceci n’est <strong>pas</strong> le modèle architectural de la résidence : ce sont les voxels occupés (OctoMap, 0,2 m) mesurés en vol par la caméra de profondeur, dans le repère de navigation du run.</p>
    <label>Sortie <select value={runId} onChange={e => setRunId(e.target.value)}>{runs.map(r => <option key={r.run_id} value={r.run_id}>{r.run_id}</option>)}</select></label>
    {error && <p className="saada-inline-error" role="alert">{error}</p>}
    {!data && !error && <p role="status">Chargement de la carte…</p>}
    {data && <>
      <div className="saada-runmap-legend">
        <span><i style={{ background: "#5b7f9e" }} />Carte capteurs {data.octomap.available ? `(${data.octomap.voxels} voxels, ${data.octomap.shown} affichés)` : `— indisponible : ${data.octomap.reason}`}</span>
        <span><i style={{ background: "#e08a1e" }} />Points planifiés ({data.planned.length})</span>
        <span><i style={{ background: "#2f8f5b" }} />Trajectoire parcourue {data.flown.length ? `(${data.flown_source})` : "— indisponible"}</span>
        <span><i style={{ background: "#8a4fbf" }} />Positions estimées EKF2 {data.estimated.length ? "(pointillés)" : "— indisponibles"}</span>
      </div>
      <div ref={holder} className="saada-runmap-canvas" data-voxels={data.octomap.voxels || 0} data-planned={data.planned.length} data-flown={data.flown.length} />
    </>}
  </section>;
}
