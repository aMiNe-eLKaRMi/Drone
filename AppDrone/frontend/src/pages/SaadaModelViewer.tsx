import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { RotateCcw, RotateCw, ZoomIn, ZoomOut } from "lucide-react";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { MeshoptDecoder } from "three/addons/libs/meshopt_decoder.module.js";

type Props = {
  position: number[] | null;
  receivedAt: number | null;
  acquisitionAt: number | null;
  yaw: number | null;
  missionActive: boolean;
  /** Buildings to label in the scene (« A », « B »…), from /saada/tree. */
  buildings?: { reference: string; code?: string | null; center_odom?: number[] | null }[];
  /** Building references to highlight (current selection or mission targets). */
  highlight?: string[];
};

const HOME = new THREE.Vector3(54, -44, 0.025);
// The asset URL is long cached by nginx. Bump this token when the GLB changes
// so a browser cannot keep rendering an older parapet atlas/material variant.
const MODEL_URL = "/assets/residence_saada_colored_web.glb?v=20261114-parapet-enduit-flat-v2";

/** P9 (4 Dec 2026): GLB textures were kept on the GPU after leaving the page. */
export function releaseMaterial(material: THREE.Material) {
  for (const value of Object.values(material)) if (value instanceof THREE.Texture) value.dispose();
  material.dispose();
}

export function SaadaModelViewer({ position, receivedAt, acquisitionAt, yaw, missionActive, buildings = [], highlight = [] }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const droneMarker = useRef<THREE.Group | null>(null);
  const requestRenderRef = useRef<() => void>(() => {});
  const sceneRef = useRef<THREE.Scene | null>(null);
  const viewRef = useRef<{ zoom: (factor: number) => void; rotate: (angle: number) => void } | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [loadProgress, setLoadProgress] = useState(0);
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    let disposed = false;
    let frame = 0;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#edf2ed");
    scene.add(new THREE.HemisphereLight(0xffffff, 0x68776a, 2.1));
    const key = new THREE.DirectionalLight(0xffffff, 2.2);
    key.position.set(80, -100, 140);
    scene.add(key);

    const width = Math.max(1, element.clientWidth);
    const height = Math.max(1, element.clientHeight);
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 1200);
    camera.up.set(0, 0, 1);
    camera.position.set(132, -164, 132);
    camera.lookAt(0, 0, 0);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    renderer.setSize(width, height);
    // The model viewer is intentionally shadow-free. This also makes its
    // appearance comparable with albedo-only inspection assets.
    renderer.shadowMap.enabled = false;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    element.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 0, 0);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.minDistance = 10;
    controls.maxDistance = 500;
    controls.maxPolarAngle = Math.PI * 0.49;
    const initialCamera = camera.position.clone();
    const initialTarget = controls.target.clone();
    const resetView = () => {
      camera.position.copy(initialCamera);
      controls.target.copy(initialTarget);
      controls.update();
      requestRender();
    };
    window.addEventListener("saada-view-reset", resetView);
    // Buttons and keyboard: same moves as the mouse, for touch and keyboard users.
    viewRef.current = {
      zoom: (factor) => {
        const offset = camera.position.clone().sub(controls.target);
        const length = THREE.MathUtils.clamp(offset.length() * factor, controls.minDistance, controls.maxDistance);
        camera.position.copy(controls.target).add(offset.setLength(length));
        controls.update();
        requestRender();
      },
      rotate: (angle) => {
        const offset = camera.position.clone().sub(controls.target);
        offset.applyAxisAngle(new THREE.Vector3(0, 0, 1), angle);
        camera.position.copy(controls.target).add(offset);
        controls.update();
        requestRender();
      },
    };
    controls.listenToKeyEvents(element);
    controls.keyPanSpeed = 18;

    const ground = new THREE.GridHelper(180, 36, 0x9aa99d, 0xcbd5cc);
    ground.rotation.x = Math.PI / 2;
    ground.position.z = -0.42;
    scene.add(ground);

    const homeMarker = new THREE.Group();
    homeMarker.position.copy(HOME);
    const pad = new THREE.Mesh(
      new THREE.CylinderGeometry(1.15, 1.15, 0.12, 48),
      new THREE.MeshStandardMaterial({ color: 0xf3bd43, roughness: 0.72 }),
    );
    pad.rotation.x = Math.PI / 2;
    homeMarker.add(pad);
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(1.3, 0.12, 10, 48),
      new THREE.MeshStandardMaterial({ color: 0xffc342, emissive: 0x382500, roughness: 0.5 }),
    );
    ring.position.z = 0.34;
    homeMarker.add(ring);
    const homeLabel = makeLabel("H · DÉPART", "#8b5c00");
    homeLabel.position.set(0, 0, 2.4);
    homeMarker.add(homeLabel);
    scene.add(homeMarker);
    sceneRef.current = scene;

    const marker = new THREE.Group();
    const droneMaterial = new THREE.MeshStandardMaterial({ color: 0xc53932, emissive: 0x51100c, roughness: 0.42 });
    const rotorMaterial = new THREE.MeshStandardMaterial({ color: 0x263a35, roughness: 0.5 });
    const body = new THREE.Mesh(new THREE.BoxGeometry(1.05, 0.58, 0.3), droneMaterial);
    marker.add(body);
    // Lightweight quad silhouette: the nose points along local +X (yaw=0).
    for (const x of [-0.78, 0.78]) for (const y of [-0.68, 0.68]) {
      const arm = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.12, 0.1), rotorMaterial);
      arm.position.set(x * 0.48, y * 0.48, 0);
      arm.rotation.z = Math.atan2(y, x);
      marker.add(arm);
      const rotor = new THREE.Mesh(new THREE.TorusGeometry(0.3, 0.055, 6, 18), droneMaterial);
      rotor.position.set(x, y, 0.1);
      marker.add(rotor);
      const prop = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.045, 0.035), rotorMaterial);
      prop.position.set(x, y, 0.14);
      marker.add(prop);
    }
    const droneLabel = makeLabel("DRONE", "#9f2522");
    droneLabel.position.set(0, 0, 2.4);
    marker.add(droneLabel);
    marker.visible = false;
    scene.add(marker);
    droneMarker.current = marker;

    const loader = new GLTFLoader();
    loader.setMeshoptDecoder(MeshoptDecoder);
    loader.load(
      MODEL_URL,
      (gltf) => {
        if (disposed) return;
        // Gazebo applies the configured +90° X map_pose to glTF Y-up.
        // This reproduces that transform so model coordinates match odom/world.
        const model = gltf.scene;
        model.rotation.x = Math.PI / 2;
        model.traverse((object) => {
          const mesh = object as THREE.Mesh;
          if (mesh.isMesh) {
            mesh.castShadow = false;
            mesh.receiveShadow = false;
            const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
            materials.forEach((material) => {
              if (material instanceof THREE.MeshStandardMaterial) material.roughness = 0.82;
            });
          }
        });
        scene.add(model);
        // ISS-34: observable scene state, so a browser test can tell a real
        // render from a silent failure (e.g. textures blocked by the CSP).
        let meshes = 0;
        const texturedMaterials = new Set<string>();
        model.traverse((object) => {
          const mesh = object as THREE.Mesh;
          if (!mesh.isMesh) return;
          meshes += 1;
          (Array.isArray(mesh.material) ? mesh.material : [mesh.material]).forEach((material) => {
            const map = (material as THREE.MeshStandardMaterial).map;
            if (map?.image) texturedMaterials.add(material.uuid);
          });
        });
        element.dataset.modelState = "loaded";
        element.dataset.meshes = String(meshes);
        element.dataset.texturedMaterials = String(texturedMaterials.size);
        setLoading(false);
        requestRender();
      },
      (event) => {
        if (event.total > 0) setLoadProgress(Math.min(99, Math.round(100 * event.loaded / event.total)));
      },
      (error) => {
        if (!disposed) {
          console.error("Saada 3D model load failed", error);
          element.dataset.modelState = "error";
          setLoading(false);
          setLoadError("Le modèle 3D n’a pas pu être chargé.");
        }
      },
    );

    const resize = new ResizeObserver(() => {
      if (!element.clientWidth || !element.clientHeight) return;
      camera.aspect = element.clientWidth / element.clientHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(element.clientWidth, element.clientHeight);
      requestRender();
    });
    resize.observe(element);
    const render = () => {
      frame = 0;
      if (disposed) return;
      // OrbitControls returns true while damping still moves the camera. Keep
      // rendering only for that short settling period; an idle model should
      // not consume a core at display refresh rate during an inspection.
      const moving = controls.update();
      renderer.render(scene, camera);
      element.dataset.framesRendered = String(Number(element.dataset.framesRendered || 0) + 1);
      if (moving) requestRender();
    };
    const requestRender = () => {
      if (!disposed && !frame) frame = requestAnimationFrame(render);
    };
    const controlsChanged = () => requestRender();
    controls.addEventListener("change", controlsChanged);
    requestRenderRef.current = requestRender;
    requestRender();

    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      resize.disconnect();
      controls.removeEventListener("change", controlsChanged);
      controls.dispose();
      window.removeEventListener("saada-view-reset", resetView);
      scene.traverse((object) => {
        const mesh = object as THREE.Mesh;
        if (mesh.geometry) mesh.geometry.dispose();
        const material = mesh.material;
        if (Array.isArray(material)) material.forEach(releaseMaterial);
        else if (material) releaseMaterial(material);
      });
      renderer.dispose();
      // Browsers keep ~16 live WebGL contexts: give this one back now.
      renderer.forceContextLoss();
      renderer.domElement.remove();
      droneMarker.current = null;
      sceneRef.current = null;
      viewRef.current = null;
      requestRenderRef.current = () => {};
    };
  }, []);

  const highlightKey = highlight.join("|");
  const buildingKey = buildings.map((b) => `${b.reference}:${b.code}`).join("|");
  useEffect(() => {
    const scene = sceneRef.current;
    if (!scene) return;
    const group = new THREE.Group();
    group.name = "building-labels";
    const selected = new Set(highlight);
    for (const building of buildings) {
      const c = building.center_odom;
      if (!building.code || !c || c.length < 3 || !c.every(Number.isFinite)) continue;
      const on = selected.has(building.reference);
      const sprite = makeLabel(on ? `▶ ${building.code}` : building.code, on ? "#b4500f" : "#1f5a45", 160);
      sprite.position.set(c[0], c[1], c[2] + 6);
      // Constant on-screen size, readable at any zoom level.
      sprite.material.sizeAttenuation = false;
      sprite.material.toneMapped = false;
      sprite.scale.set(on ? 0.085 : 0.06, on ? 0.042 : 0.03, 1);
      group.add(sprite);
    }
    scene.add(group);
    if (host.current) {
      host.current.dataset.buildingLabels = String(group.children.length);
      host.current.dataset.highlightedBuildings = String(buildings.filter((b) => selected.has(b.reference) && b.code && b.center_odom).length);
    }
    requestRenderRef.current();
    return () => {
      scene.remove(group);
      group.traverse((object) => {
        const sprite = object as THREE.Sprite;
        if (sprite.isSprite) { sprite.material.map?.dispose(); sprite.material.dispose(); }
      });
      requestRenderRef.current();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [buildingKey, highlightKey]);

  useEffect(() => {
    const marker = droneMarker.current;
    if (!marker || !position || position.length < 3 || !position.every(Number.isFinite)) return;
    marker.position.set(position[0], position[1], position[2]);
    if (yaw !== null && Number.isFinite(yaw)) marker.rotation.z = yaw;
    marker.visible = true;
    if (host.current) host.current.dataset.droneVisible = "true";
    requestRenderRef.current();
  }, [position, yaw]);

  const ageSeconds = receivedAt ? Math.max(0, now / 1000 - receivedAt) : null;
  const fresh = ageSeconds !== null && ageSeconds <= 5 && !!position?.every(Number.isFinite);
  const known = !!position?.every(Number.isFinite);
  const measuredAt = receivedAt
    ? new Date(receivedAt * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" })
    : acquisitionAt
      ? `horodatage de réception indisponible · acquisition ${acquisitionAt.toFixed(2)} s`
      : "heure de mesure indisponible";
  const positionState = !missionActive
    ? known ? `Aucune mission en cours · dernière position connue à ${measuredAt}` : "Aucune mission en cours"
    : fresh
      ? ""
      : known ? `Dernière position connue à ${measuredAt}` : "En attente de télémétrie";

  return (
    <section className="saada-viewer" aria-label="Vue 3D de la résidence et position du drone">
      <div className="saada-viewer-heading">
        <div><strong>Résidence Saada · vue 3D</strong><span>Glisser ou boutons pour tourner · molette ou +/− pour zoomer · flèches du clavier pour déplacer</span></div>
        <div className="saada-view-tools" role="group" aria-label="Commandes de la vue 3D">
          <button type="button" className="btn btn-secondary" aria-label="Zoomer" title="Zoomer" onClick={() => viewRef.current?.zoom(0.8)}><ZoomIn size={18} aria-hidden="true"/></button>
          <button type="button" className="btn btn-secondary" aria-label="Dézoomer" title="Dézoomer" onClick={() => viewRef.current?.zoom(1.25)}><ZoomOut size={18} aria-hidden="true"/></button>
          <button type="button" className="btn btn-secondary" aria-label="Tourner à gauche" title="Tourner à gauche" onClick={() => viewRef.current?.rotate(-Math.PI / 12)}><RotateCcw size={18} aria-hidden="true"/></button>
          <button type="button" className="btn btn-secondary" aria-label="Tourner à droite" title="Tourner à droite" onClick={() => viewRef.current?.rotate(Math.PI / 12)}><RotateCw size={18} aria-hidden="true"/></button>
          <button type="button" className="btn btn-secondary saada-view-reset" onClick={() => window.dispatchEvent(new Event("saada-view-reset"))}>Vue initiale</button>
        </div>
      </div>
      <div className="saada-view-canvas" ref={host} data-model-state="loading" tabIndex={0} aria-label="Scène 3D : flèches pour déplacer la vue">
        {loading && <div className="saada-model-loading" role="status">Chargement du modèle 3D… {loadProgress ? `${loadProgress} %` : ""}</div>}
        {loadError && <div className="saada-model-loading saada-inline-error" role="alert">{loadError}</div>}
        {positionState && <div className="saada-position-state" role="status">{positionState}</div>}
      </div>
      <div className="saada-viewer-legend">
        <span><i className="saada-legend-home" /> H · point de départ</span>
        {buildings.some((b) => b.center_odom) && <span><i className="saada-legend-building" aria-hidden="true" /> Lettre = bâtiment{highlight.length ? ` · ▶ = sélection (${highlight.length})` : ""}</span>}
        <span><i className="saada-legend-drone" aria-hidden="true" /> {fresh ? "Drone · position réelle" : known ? "Drone · dernière position connue" : missionActive ? "Drone · en attente de télémétrie" : "Aucune mission en cours"}</span>
        {position && <span>{position.map((v) => v.toFixed(1)).join(" · ")} m</span>}
        {acquisitionAt !== null && <span>Horloge d’acquisition ROS simulée : {acquisitionAt.toFixed(2)} s</span>}
        {ageSeconds !== null && <span>Reçue il y a {ageSeconds.toFixed(1)} s</span>}
      </div>
    </section>
  );
}

function makeLabel(text: string, color: string, width = 320) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = 80;
  const context = canvas.getContext("2d")!;
  context.fillStyle = "rgba(255,255,255,.94)";
  context.beginPath();
  context.roundRect(3, 3, width - 6, 74, 20);
  context.fill();
  context.strokeStyle = color;
  context.lineWidth = 5;
  context.stroke();
  context.fillStyle = color;
  context.font = "bold 34px sans-serif";
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.font = width < 320 ? "bold 44px sans-serif" : context.font;
  context.fillText(text, width / 2, 41);
  const texture = new THREE.CanvasTexture(canvas);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, depthTest: false }));
  sprite.scale.set(4.2, 1.05, 1);
  return sprite;
}
