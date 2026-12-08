import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { api, post } from "../api";
import { placeLabel, partLabel, setSaadaTree } from "../naming";
import { PageHeader } from "../components";
import { KeptSessionPanel } from "./KeptSessionPanel";
import { RunMapPanel } from "./RunMapPanel";
import { useApp } from "../context";

type Apartment = {
  id: number;
  reference: string;
  code?: string;
  floor: number;
  surface: number | null;
  rooms: number | null;
};
type Building = {
  id: number;
  reference: string;
  name: string;
  code?: string;
  label?: string;
  center_odom?: number[] | null;
  apartments: Apartment[];
};
type Tree = {
  imported: boolean;
  residence: { id: number; name: string; reference: string } | null;
  buildings: Building[];
};
type Plan = {
  mission_id: string;
  idempotency_key: string;
  scope: string;
  target_references: string[];
  inspection_points: number;
  transit_segments: number;
  building_count: number;
  unavailable_views: any[];
  unavailable_targets: any[];
  shared_surfaces: number;
  executor_busy?: boolean;
  busy_mission_id?: string | null;
  validation_limit?: {
    limit: number;
    points_before_limit: number;
    points_in_short_mission: number;
  } | null;
  waypoints: any[];
  apartment_targets?: any[];
};
type Mission = {
  mission_id: string;
  scope: string;
  target_references: string[];
  plan: Plan;
  status: string;
  executor: any;
  error: string;
  /** Detail endpoint: past failed sorties (history); list endpoint: their count. */
  incidents?: MissionIncident[] | number;
};
type MissionIncident = {
  run_id: string;
  stage?: string;
  error: string;
  mission?: string;
  landing?: string;
  horizontal_error_m?: number | null;
};
const statusLabel: Record<string, string> = {
  planning: "Calcul du plan",
  plan_failed: "Échec du calcul du plan",
  planned: "Plan prêt",
  queued: "En attente",
  running: "Inspection en cours",
  stop_requested: "Arrêt demandé",
  RETURN_HOME: "Retour au H",
  LANDING: "Atterrissage",
  finished: "Mission terminée",
  failed: "Inspection échouée",
  recovery_required: "Vérification nécessaire",
  interrupted_sitl: "Interrompu — session SITL perdue",
  PREFLIGHT_FAILED: "Prévol refusé",
  MISSION_COMPLETE: "Inspection terminée",
  MISSION_INCOMPLETE: "Inspection interrompue",
  OPERATOR_STOPPED_GROUNDED: "Arrêt au sol",
};
const phaseLabel: Record<string, string> = {
  TAKEOFF: "Décollage",
  NAVIGATING: "Navigation",
  COVERAGE_ACTIVE: "Inspection",
  DETECTING: "Analyse de l’image",
  RETURN_HOME: "Retour au H",
  LANDING: "Atterrissage",
  COMPLETE: "Terminé",
  EMERGENCY: "Interruption de sécurité",
  BATTERY_RETURN_LANDED: "Retour batterie terminé · posé au H (sortie suivante prévue)",
  INCOMPLETE: "Sortie incomplète · posé au H",
  LANDED_OUTSIDE_H: "Atterrissage de sécurité hors du H",
};
const SaadaModelViewer = lazy(() =>
  import("./SaadaModelViewer").then((module) => ({
    default: module.SaadaModelViewer,
  })),
);
const SELECTED_MISSION_KEY = "residia.saada.selectedMissionId";

export function InspectionsPage() {
  const { user, refresh, toast } = useApp();
  const [tree, setTree] = useState<Tree | null>(null),
    [busy, setBusy] = useState(false),
    [stopPending, setStopPending] = useState(false),
    [recoveryBusy, setRecoveryBusy] = useState(false),
    [stopError, setStopError] = useState(""),
    [recoveryError, setRecoveryError] = useState(""),
    [sitlRecovery, setSitlRecovery] = useState<any | null>(null),
    [sitlRecoveryError, setSitlRecoveryError] = useState(""),
    [outsideHRecovery, setOutsideHRecovery] = useState<any | null>(null),
    [outsideHRecoveryError, setOutsideHRecoveryError] = useState(""),
    [planProgress, setPlanProgress] = useState(""),
    [executorOnline, setExecutorOnline] = useState<boolean | null>(null);
  const [scope, setScope] = useState<"residence" | "buildings" | "apartments">(
      "residence",
    ),
    [selectedBuildings, setSelectedBuildings] = useState<string[]>([]),
    [selectedApartments, setSelectedApartments] = useState<string[]>([]);
  const [search, setSearch] = useState(""),
    [buildingFilter, setBuildingFilter] = useState(""),
    [floorFilter, setFloorFilter] = useState(""),
    [plan, setPlan] = useState<Plan | null>(null),
    [mission, setMission] = useState<Mission | null>(null),
    [history, setHistory] = useState<any[]>([]),
    [selectedFrame, setSelectedFrame] = useState<any | null>(null),
    [frameUrl, setFrameUrl] = useState(""),
    [frameBuilding, setFrameBuilding] = useState(""),
    [frameFloor, setFrameFloor] = useState(""),
    [frameAnomaly, setFrameAnomaly] = useState("all");
  const GALLERY_PAGE = 60;
  const [galleryLimit, setGalleryLimit] = useState(GALLERY_PAGE);
  useEffect(() => {
    setGalleryLimit(GALLERY_PAGE);
  }, [frameBuilding, frameFloor, frameAnomaly]);
  const admin = user?.role === "admin";
  const [sitlRefresh, setSitlRefresh] = useState(0);
  const apartments = useMemo(
    () =>
      tree?.buildings.flatMap((b) =>
        b.apartments.map((a) => ({ ...a, building: b.reference })),
      ) || [],
    [tree],
  );
  const filteredApartments = useMemo(
    () =>
      apartments.filter(
        (a) =>
          (!buildingFilter || a.building === buildingFilter) &&
          (!floorFilter || String(a.floor) === floorFilter) &&
          (!search ||
            `${a.code || ""} ${a.reference} ${a.building} ${placeLabel(a.building)}`
              .toLowerCase()
              .includes(search.toLowerCase())),
      ),
    [apartments, buildingFilter, floorFilter, search],
  );
  // The executor lists runs in filesystem order; "latest run" logic below
  // needs chronological order (run_id embeds the start timestamp).
  const runs = [...(mission?.executor?.runs || [])].sort((a: any, b: any) =>
    String(a.run_id).localeCompare(String(b.run_id)),
  );
  const failedRun = [...runs]
    .reverse()
    .find(
      (run: any) =>
        ["startup_failed", "navigation_failed", "runtime_failed"].includes(
          run.run_status?.mission,
        ) && run.first_error,
    );
  const recoveryRun = [...runs].reverse()[0];
  const confirmedOutsideHTerminal =
    recoveryRun?.run_status?.landing_result?.status === "outside_H" &&
    recoveryRun?.run_status?.landing_result_source ===
      "verified_exit_trap_contact" &&
    recoveryRun?.run_status?.disarm_confirmed === true;
  const frames = runs.flatMap((run: any) =>
    (run.frames || []).map((frame: any) => ({
      ...frame,
      run_id: run.run_id,
      report: run.inspection_report || {},
    })),
  );
  const detections = runs.flatMap((run: any) => {
    const imported =
      mission?.executor?.imports?.find(
        (item: any) => item.run_id === run.run_id,
      )?.detections || [];
    return (run.inspection_report?.anomalies || []).map((d: any) => ({
      ...d,
      run_id: run.run_id,
      mission_id: mission?.mission_id,
      imported: imported.find((item: any) => item.detection_id === d.id),
    }));
  });
  const selectedFrameDetections = selectedFrame
    ? detections.filter(
        (d: any) =>
          d.run_id === selectedFrame.run_id &&
          d.imported?.coverage_key &&
          d.imported.coverage_key === selectedFrame.context?.coverage_key,
      )
    : [];
  const visibleFrames = frames.filter(
    (f: any) =>
      (!frameBuilding ||
        f.context?.mission_target_references?.building_ref === frameBuilding) &&
      (!frameFloor ||
        String(f.context?.mission_target_references?.floor_ref || "").includes(
          frameFloor,
        )) &&
      (frameAnomaly === "all" ||
        (f.report?.raw_detections || 0) > 0 === (frameAnomaly === "detected")),
  );

  async function load() {
    const value = await api<Tree>("/saada/tree");
    setSaadaTree(value);
    setTree(value);
  }
  async function checkExecutor() {
    try {
      await api("/saada/executor");
      setExecutorOnline(true);
    } catch {
      setExecutorOnline(false);
    }
  }
  async function loadHistory() {
    if (admin)
      try {
        const rows = await api<any[]>("/saada/missions");
        setHistory(rows);
        return rows;
      } catch {
        /* historique indisponible : liste vide */
      }
    return [];
  }
  useEffect(() => {
    if (
      !admin ||
      !mission?.mission_id ||
      mission.status !== "recovery_required"
    )
      return;
    let live = true;
    setOutsideHRecovery(null);
    setOutsideHRecoveryError("");
    post<any>(`/saada/missions/${mission.mission_id}/outside-h-restart-check`)
      .then((value) => {
        if (live) setOutsideHRecovery(value);
      })
      .catch((e) => {
        if (live) setOutsideHRecoveryError((e as Error).message);
      });
    return () => {
      live = false;
    };
  }, [admin, mission?.mission_id, mission?.status]);
  useEffect(() => {
    let live = true;
    load().catch((e) => toast(e.message, true));
    if (admin) {
      checkExecutor();
      (async () => {
        const rows = await loadHistory();
        if (!live) return;
        const savedId = window.localStorage.getItem(SELECTED_MISSION_KEY);
        const activeId = rows.find((item: any) =>
          [
            "planning",
            "running",
            "queued",
            "stop_requested",
            "recovery_required",
            "interrupted_sitl",
          ].includes(item.status),
        )?.mission_id;
        const restoreId = activeId || savedId;
        if (!restoreId) return;
        try {
          const value = await api<Mission>(`/saada/missions/${restoreId}`);
          if (live) {
            setMission(value);
            window.localStorage.setItem(SELECTED_MISSION_KEY, restoreId);
          }
        } catch {
          if (savedId) window.localStorage.removeItem(SELECTED_MISSION_KEY);
        }
      })();
    }
    return () => {
      live = false;
    };
  }, []);
  useEffect(() => {
    if (confirmedOutsideHTerminal) return;
    if (
      !admin ||
      !mission?.mission_id ||
      !["recovery_required", "interrupted_sitl"].includes(mission.status)
    )
      return;
    let live = true;
    setSitlRecovery(null);
    setSitlRecoveryError("");
    post<any>(`/saada/missions/${mission.mission_id}/sitl-loss-check`)
      .then((value) => {
        if (live) setSitlRecovery(value);
      })
      .catch((e) => {
        if (live) setSitlRecoveryError((e as Error).message);
      });
    return () => {
      live = false;
    };
  }, [
    admin,
    mission?.mission_id,
    mission?.status,
    confirmedOutsideHTerminal,
    sitlRefresh,
  ]);
  useEffect(() => {
    if (!mission?.mission_id) return;
    let live = true;
    const tick = async () => {
      try {
        const value = await api<Mission>(
          `/saada/missions/${mission.mission_id}`,
        );
        if (live) {
          setMission(value);
          setExecutorOnline(!value.executor?.stale);
          loadHistory();
          if (["finished", "recovery_required"].includes(value.status))
            refresh();
        }
      } catch {
        if (live)
          setMission((m) =>
            m ? { ...m, executor: { ...m.executor, stale: true } } : m,
          );
      }
    };
    tick();
    const id = window.setInterval(tick, 2000);
    return () => {
      live = false;
      window.clearInterval(id);
    };
  }, [mission?.mission_id]);
  useEffect(() => {
    let active = true;
    let url = "";
    if (selectedFrame) {
      api<Blob>(
        `/saada/missions/${selectedFrame.mission_id}/runs/${selectedFrame.run_id}/frames/${encodeURIComponent(selectedFrame.name)}`,
        { headers: { Accept: "application/octet-stream" } },
      )
        .then((blob) => {
          url = URL.createObjectURL(blob);
          if (active) setFrameUrl(url);
        })
        .catch((e) => toast(e.message, true));
    }
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
      setFrameUrl("");
    };
  }, [selectedFrame]);
  function toggle(list: string[], ref: string, setter: (v: string[]) => void) {
    setter(list.includes(ref) ? list.filter((x) => x !== ref) : [...list, ref]);
    setPlan(null);
  }
  async function prepare() {
    setBusy(true);
    setPlan(null);
    setPlanProgress("Envoi du calcul au planificateur…");
    try {
      const target_references =
        scope === "residence"
          ? []
          : scope === "buildings"
            ? selectedBuildings
            : selectedApartments;
      const request = await post<{
        mission_id: string;
        idempotency_key: string;
        status: string;
      }>("/saada/missions/plan", { scope, target_references });
      const deadline = Date.now() + 15 * 60 * 1000;
      let result: any = null;
      while (Date.now() < deadline) {
        try {
          result = await api<any>(`/saada/missions/${request.mission_id}/plan`);
          if (result.status === "planned" || result.status === "plan_failed")
            break;
          setPlanProgress("Calcul des routes et vérification du retour au H…");
        } catch {
          setPlanProgress("Calcul en cours ; reconnexion au planificateur…");
        }
        await new Promise((resolve) => window.setTimeout(resolve, 1500));
      }
      if (!result || result.status === "planning")
        throw new Error(
          "Le calcul du plan dépasse 15 minutes. Aucun vol n’a été lancé ; vérifiez les journaux du planificateur.",
        );
      if (result.status === "plan_failed")
        throw new Error(
          result.error ||
            "Le simulateur n’a pas trouvé de plan sûr pour cette sélection.",
        );
      const value: Plan = {
        ...result.plan,
        mission_id: request.mission_id,
        idempotency_key: request.idempotency_key,
        scope,
        target_references,
      };
      setPlan(value);
      if (value.executor_busy)
        toast("L’exécuteur indique qu’une autre mission est active.", true);
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
      setPlanProgress("");
    }
  }
  async function launch() {
    if (!plan || busy || executorOnline !== true) return;
    setBusy(true);
    try {
      await post(`/saada/missions/${plan.mission_id}/start`);
      setMission({
        mission_id: plan.mission_id,
        scope: plan.scope,
        target_references: plan.target_references,
        plan,
        status: "running",
        executor: {},
        error: "",
      });
      window.localStorage.setItem(SELECTED_MISSION_KEY, plan.mission_id);
      setPlan(null);
      loadHistory();
    } catch (e) {
      toast((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  async function stop() {
    if (!mission || stopPending || mission.status === "stop_requested") return;
    if (
      !window.confirm(
        "Le drone interrompra l’inspection en cours, puis engagera son retour au H. Le simulateur conservera les captures et terminera l’export avant de clore la mission.",
      )
    )
      return;
    setStopPending(true);
    setStopError("");
    try {
      const value = await post<any>(
        `/saada/missions/${mission.mission_id}/stop`,
      );
      setMission((m) =>
        m ? { ...m, status: value.status, executor: value.executor } : m,
      );
      if (value.status === "stop_requested")
        toast("Arrêt demandé. En attente de la confirmation du contrôleur.");
    } catch (e) {
      const message = (e as Error).message;
      setStopError(message);
      toast(message, true);
    } finally {
      setStopPending(false);
    }
  }
  async function refreshPlanAvailability() {
    if (!plan) return;
    try {
      const previous = plan;
      const result = await api<any>(
        `/saada/missions/${previous.mission_id}/plan`,
      );
      if (result.status === "planned")
        setPlan({
          ...result.plan,
          mission_id: previous.mission_id,
          idempotency_key: previous.idempotency_key,
          scope: previous.scope,
          target_references: previous.target_references,
        });
    } catch (e) {
      toast(
        `Disponibilité du simulateur non actualisée : ${(e as Error).message}`,
        true,
      );
    }
  }
  async function acknowledgeRecovery() {
    if (!mission || recoveryBusy) return;
    if (
      !window.confirm(
        "Vérifier la fin du vol ? Le serveur ne libérera le simulateur que si les preuves confirment un drone désarmé et un atterrissage terminal. Les captures et le checkpoint restent conservés.",
      )
    )
      return;
    setRecoveryBusy(true);
    setRecoveryError("");
    try {
      const value = await post<any>(
        `/saada/missions/${mission.mission_id}/acknowledge-recovery`,
      );
      setMission((m) =>
        m
          ? {
              ...m,
              status: value.status,
              executor: value.executor,
              error: value.executor?.error || m.error,
            }
          : m,
      );
      toast(
        "État terminal vérifié. Le résultat et le checkpoint restent conservés.",
      );
      await checkExecutor();
      loadHistory();
      await refreshPlanAvailability();
    } catch (e) {
      const message = (e as Error).message;
      setRecoveryError(message);
      toast(message, true);
    } finally {
      setRecoveryBusy(false);
    }
  }
  async function confirmSitlLoss() {
    if (!mission || recoveryBusy) return;
    if (
      !window.confirm(
        "Confirmer la perte de la session Gazebo/PX4 SITL ? L’ancien run sera marqué interrompu, son atterrissage restera non confirmé, et les captures ainsi que le checkpoint seront conservés. Cette confirmation ne lance aucun vol.",
      )
    )
      return;
    setRecoveryBusy(true);
    setRecoveryError("");
    try {
      const value = await post<any>(
        `/saada/missions/${mission.mission_id}/confirm-sitl-loss`,
      );
      setMission((m) =>
        m
          ? {
              ...m,
              status: value.status,
              executor: value.executor,
              error: m.error,
            }
          : m,
      );
      setSitlRecovery(value.executor?.sitl_recovery || null);
      toast("Session SITL perdue enregistrée. Aucun vol n’a été lancé.");
      loadHistory();
    } catch (e) {
      const message = (e as Error).message;
      setRecoveryError(message);
      toast(message, true);
    } finally {
      setRecoveryBusy(false);
    }
  }
  async function closeAfterSitlLoss() {
    if (!mission || recoveryBusy) return;
    if (
      !window.confirm(
        "Clore cette mission sans nouveau vol ? Elle restera en échec, l’atterrissage restera non confirmé, et les captures, le checkpoint et les journaux seront conservés. L’exécuteur sera libéré pour d’autres missions.",
      )
    )
      return;
    setRecoveryBusy(true);
    setRecoveryError("");
    try {
      const value = await post<any>(
        `/saada/missions/${mission.mission_id}/close-after-sitl-loss`,
      );
      setMission((m) =>
        m
          ? {
              ...m,
              status: value.status,
              executor: value.executor,
              error:
                "Clôturée sans nouveau vol après perte de session SITL ; atterrissage non confirmé.",
            }
          : m,
      );
      toast("Mission clôturée sans nouveau vol. Atterrissage non confirmé.");
      loadHistory();
    } catch (e) {
      setRecoveryError((e as Error).message);
    } finally {
      setRecoveryBusy(false);
    }
  }
  async function resumeSitlLoss() {
    if (!mission || recoveryBusy) return;
    if (
      !window.confirm(
        `Reprendre cette mission sous le même ID ? Le checkpoint vérifié (${sitlRecovery?.checkpoint_summary || "preuves conservées"}) sera réutilisé, un nouveau run démarrera au H et le prévol habituel devra réussir. Aucun décollage ne se produit avant cette action.`,
      )
    )
      return;
    setRecoveryBusy(true);
    setRecoveryError("");
    try {
      const value = await post<any>(
        `/saada/missions/${mission.mission_id}/resume-sitl-loss`,
      );
      setMission((m) =>
        m
          ? { ...m, status: value.status, executor: value.executor, error: "" }
          : m,
      );
      setSitlRecovery(null);
      toast(
        "Reprise demandée explicitement. Initialisation au H et prévol en cours.",
      );
      loadHistory();
    } catch (e) {
      const message = (e as Error).message;
      setRecoveryError(message);
      toast(message, true);
    } finally {
      setRecoveryBusy(false);
    }
  }
  async function retrySafeStartup() {
    if (!mission || recoveryBusy) return;
    if (
      !window.confirm(
        "Le dernier run n’a validé aucune photo. L’exécuteur vérifiera l’intégrité du checkpoint et l’absence de processus de vol. Si la session SITL a été perdue pendant le prévol, le bag doit aussi prouver qu’aucun état armé n’a été observé. L’ancien atterrissage restera non confirmé; cette action crée un nouveau run et relance le prévol.",
      )
    )
      return;
    setRecoveryBusy(true);
    setRecoveryError("");
    try {
      const value = await post<any>(
        `/saada/missions/${mission.mission_id}/retry-safe-startup`,
      );
      setMission((m) =>
        m
          ? { ...m, status: value.status, executor: value.executor, error: "" }
          : m,
      );
      toast(
        "Nouvelle tentative autorisée après vérification des preuves; prévol en cours.",
      );
      loadHistory();
    } catch (e) {
      const message = (e as Error).message;
      setRecoveryError(message);
      toast(message, true);
    } finally {
      setRecoveryBusy(false);
    }
  }
  async function resumeAfterSafeLanding() {
    if (!mission || recoveryBusy) return;
    if (
      !window.confirm(
        "Le dernier run a confirmé son retour au H et son atterrissage à moins de 0,5 m. Reprendre sous le même ID utilisera uniquement les captures déjà validées et démarrera une nouvelle sortie après le prévol.",
      )
    )
      return;
    setRecoveryBusy(true);
    setRecoveryError("");
    try {
      const value = await post<any>(
        `/saada/missions/${mission.mission_id}/resume-after-safe-landing`,
      );
      setMission((m) =>
        m
          ? { ...m, status: value.status, executor: value.executor, error: "" }
          : m,
      );
      toast("Reprise autorisée après retour au H; nouveau prévol en cours.");
      loadHistory();
    } catch (e) {
      const message = (e as Error).message;
      setRecoveryError(message);
      toast(message, true);
    } finally {
      setRecoveryBusy(false);
    }
  }
  async function resumeAfterOutsideH() {
    if (!mission || recoveryBusy) return;
    if (
      !window.confirm(
        `Le dernier vol est resté en échec après un atterrissage confirmé à ${Number(outsideHRecovery?.last_landing_error_m || 22.77).toFixed(2)} m du H. L’ancien run restera en échec. Une nouvelle session Gazebo/PX4 sera réinitialisée au H, reprendra le checkpoint (${outsideHRecovery?.checkpoint_summary || "vérification en cours"}) et devra réussir le prévol normal. Confirmer le nouveau lancement ?`,
      )
    )
      return;
    setRecoveryBusy(true);
    setRecoveryError("");
    try {
      const value = await post<any>(
        `/saada/missions/${mission.mission_id}/resume-after-outside-h`,
      );
      setMission((m) =>
        m
          ? { ...m, status: value.status, executor: value.executor, error: "" }
          : m,
      );
      setOutsideHRecovery(null);
      toast(
        "Nouvelle session demandée après confirmation explicite; initialisation au H et prévol normal.",
      );
      loadHistory();
    } catch (e) {
      const message = (e as Error).message;
      setRecoveryError(message);
      toast(message, true);
    } finally {
      setRecoveryBusy(false);
    }
  }
  async function openMission(id: string, preservePreparedPlan = false) {
    try {
      const value = await api<Mission>(`/saada/missions/${id}`);
      setMission(value);
      window.localStorage.setItem(SELECTED_MISSION_KEY, id);
      setScope(value.scope as any);
      setSelectedBuildings(
        value.scope === "buildings" ? value.target_references : [],
      );
      setSelectedApartments(
        value.scope === "apartments" ? value.target_references : [],
      );
      if (value.status === "planned") setPlan(value.plan);
      else if (!preservePreparedPlan) setPlan(null);
    } catch (e) {
      toast((e as Error).message, true);
    }
  }
  const active =
    mission && ["queued", "running", "stop_requested"].includes(mission.status);
  // Buildings to highlight in 3D: the running mission's targets, else the current selection.
  const highlightRefs =
    active && mission
      ? mission.target_references
      : scope === "buildings"
        ? selectedBuildings
        : scope === "apartments"
          ? selectedApartments
          : [];
  const highlightBuildings = [
    ...new Set(
      (highlightRefs || []).map((r: string) =>
        r.replace(/-(E\d{2}|FAC\d+|TOIT).*$/, ""),
      ),
    ),
  ];
  const captured = new Set(
    frames
      .map((frame: any) => frame.context?.coverage_key)
      .filter(
        (key: any): key is string => typeof key === "string" && key.length > 0,
      ),
  ).size;
  const latestRun = runs.at(-1);
  const currentFlightCandidate = mission?.executor?.flight || latestRun?.flight;
  const liveBelongsToLatestRun =
    !latestRun?.started_at ||
    !Number.isFinite(currentFlightCandidate?.updated_at) ||
    Number(currentFlightCandidate.updated_at) >= Number(latestRun.started_at);
  const currentFlight = liveBelongsToLatestRun ? currentFlightCandidate : null;
  const missionSummary = latestRun?.mission_summary;
  const landingResult = confirmedOutsideHTerminal
    ? latestRun?.run_status?.landing_result
    : currentFlight?.return_result ||
      missionSummary?.landing_result ||
      latestRun?.run_status?.landing_result;
  const notFlown =
    latestRun?.run_status?.mission === "startup_failed" ||
    latestRun?.run_status?.flight_attempted === false;
  const landingFinalized =
    !!landingResult &&
    !["pending", "in_progress"].includes(landingResult.status);
  const telemetryPosition = Array.isArray(currentFlight?.position_world)
    ? currentFlight.position_world
    : Array.isArray(landingResult?.position_world)
      ? landingResult.position_world
      : null;
  const telemetryReceivedAt = Number.isFinite(
    currentFlight?.position_received_at,
  )
    ? currentFlight.position_received_at
    : null;
  const telemetryAcquiredAt = Number.isFinite(currentFlight?.pose_acquired_at)
    ? currentFlight.pose_acquired_at
    : null;
  const telemetryYaw = Number.isFinite(currentFlight?.yaw_world)
    ? currentFlight.yaw_world
    : null;
  const operatorReturn =
    currentFlight?.stop_reason === "operator_requested_return_to_H" ||
    missionSummary?.stop_reason === "operator_requested_return_to_H";
  const phaseText =
    mission?.status === "planned"
      ? "Vol non lancé"
      : mission?.status === "stop_requested" && !operatorReturn
        ? "Arrêt demandé"
        : operatorReturn
          ? landingResult
            ? landingResult.status === "landed_on_H"
              ? missionSummary?.inspection_completed
                ? "Atterrissage au H confirmé"
                : "Atterrissage de repli au H confirmé"
              : "Retour terminé"
            : "Retour au H"
          : !currentFlight && active
            ? "En attente de télémétrie"
            : currentFlight?.phase === "EMERGENCY" &&
                currentFlight?.armed === false &&
                currentFlight?.return_result?.status === "landed_on_H"
              ? "Posé au H, désarmé (fin de sortie)"
              : phaseLabel[currentFlight?.phase] ||
                statusLabel[currentFlight?.status] ||
                currentFlight?.status ||
                "En attente";
  const landingText =
    mission?.status === "planned"
      ? "Non lancé"
      : notFlown && !currentFlight
        ? landingResult?.status === "landed_on_H"
          ? "Aucun décollage · drone resté sur le H"
          : "Aucun décollage"
        : mission?.status === "interrupted_sitl"
          ? "Non confirmé — session SITL perdue"
          : mission?.status === "recovery_required" &&
              landingResult?.status === "outside_H"
            ? `Hors du H · ${Number(landingResult.horizontal_error_m || 0).toFixed(2)} m`
            : mission?.status === "recovery_required" && !landingResult
              ? "Atterrissage non confirmé"
              : landingResult
                ? landingResult.status === "landed_on_H"
                  ? (missionSummary?.inspection_completed
                      ? "Sur le H · "
                      : "Repli au H · ") +
                    Number(landingResult.horizontal_error_m || 0).toFixed(2) +
                    " m du centre"
                  : (landingResult.status || "Atterrissage enregistré") +
                    (Number.isFinite(landingResult.horizontal_error_m)
                      ? " · " +
                        Number(landingResult.horizontal_error_m).toFixed(2) +
                        " m du centre"
                      : "")
                : "En attente";
  const missionPointTotal =
    mission?.plan?.inspection_points ||
    mission?.plan?.waypoints?.length ||
    currentFlight?.planned ||
    0;
  const captureProgress = `${captured} / ${missionPointTotal} point(s) photo validé(s)`;

  return (
    <div className="saada-page">
      <PageHeader
        title="Inspections Saada"
        description="Préparez le périmètre, suivez le vol, puis consultez les sorties et les preuves de capture."
      />
      {!tree?.imported ? (
        <section className="panel saada-empty">
          <h2>Inventaire Saada indisponible</h2>
          <p className="muted">
            Chargez ou réessayez l’inventaire depuis{" "}
            <a href="/app/saada">la page Résidence Saada</a> avant de préparer
            un plan.
          </p>
        </section>
      ) : (
        <>
          {admin && (
            <section className="saada-statusline">
              <span
                className={`status-dot ${executorOnline === true ? "online" : executorOnline === false ? "offline" : "unknown"}`}
              />{" "}
              <strong>Exécuteur WSL</strong>
              <span>
                {executorOnline === true
                  ? "Disponible"
                  : executorOnline === false
                    ? "Hors ligne"
                    : "Vérification…"}
              </span>
              <span className="muted">
                · {tree.buildings.length} bâtiments · {apartments.length}{" "}
                appartements
              </span>
            </section>
          )}
          {admin && (
            <section
              className="panel saada-section"
              aria-labelledby="prepare-title"
            >
              <div className="saada-section-title">
                <div>
                  <span className="eyebrow">01 · PRÉPARER</span>
                  <h2 id="prepare-title">
                    Choisir le périmètre de l’inspection
                  </h2>
                  <p>
                    Le plan affiche les points réellement accessibles avant tout
                    décollage.
                  </p>
                </div>
              </div>
              <div
                className="saada-scope-grid"
                role="radiogroup"
                aria-label="Périmètre d’inspection"
              >
                {[
                  {
                    key: "residence",
                    title: "Toute la résidence",
                    detail: `${tree.buildings.length} bâtiments`,
                  },
                  {
                    key: "buildings",
                    title: "Bâtiments",
                    detail: "Un ou plusieurs bâtiments",
                  },
                  {
                    key: "apartments",
                    title: "Appartements",
                    detail: "Logements filtrés par étage",
                  },
                ].map((x) => (
                  <button
                    type="button"
                    key={x.key}
                    role="radio"
                    aria-checked={scope === x.key}
                    className={`saada-scope-card ${scope === x.key ? "selected" : ""}`}
                    onClick={() => {
                      setScope(x.key as any);
                      setPlan(null);
                    }}
                  >
                    <strong>{x.title}</strong>
                    <span>{x.detail}</span>
                  </button>
                ))}
              </div>
              {scope === "buildings" && (
                <div className="saada-target-list">
                  {tree.buildings.map((b) => (
                    <label
                      className="checkbox-label saada-target"
                      key={b.reference}
                    >
                      <input
                        type="checkbox"
                        checked={selectedBuildings.includes(b.reference)}
                        onChange={() =>
                          toggle(
                            selectedBuildings,
                            b.reference,
                            setSelectedBuildings,
                          )
                        }
                      />
                      <span>
                        <strong>{b.label || b.reference}</strong>
                        <small>{b.apartments.length} appartements</small>
                      </span>
                    </label>
                  ))}
                </div>
              )}
              {scope === "apartments" && (
                <>
                  <div className="saada-filters">
                    <label>
                      Rechercher
                      <input
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        placeholder="Code (ex. C5) ou référence"
                      />
                    </label>
                    <label>
                      Bâtiment
                      <select
                        value={buildingFilter}
                        onChange={(e) => setBuildingFilter(e.target.value)}
                      >
                        <option value="">Tous les bâtiments</option>
                        {tree.buildings.map((b) => (
                          <option key={b.reference} value={b.reference}>
                            {b.label || b.reference}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Étage
                      <select
                        value={floorFilter}
                        onChange={(e) => setFloorFilter(e.target.value)}
                      >
                        <option value="">Tous les étages</option>
                        {[...new Set(apartments.map((a) => a.floor))]
                          .sort((a, b) => a - b)
                          .map((f) => (
                            <option key={f}>{f}</option>
                          ))}
                      </select>
                    </label>
                  </div>
                  <div className="saada-apartment-list">
                    {filteredApartments.map((a) => (
                      <label
                        key={a.reference}
                        className="checkbox-label saada-target"
                      >
                        <input
                          type="checkbox"
                          checked={selectedApartments.includes(a.reference)}
                          onChange={() =>
                            toggle(
                              selectedApartments,
                              a.reference,
                              setSelectedApartments,
                            )
                          }
                        />
                        <span>
                          <strong>{a.code || a.reference}</strong>
                          <small>
                            {placeLabel(a.building)} · étage {a.floor}
                          </small>
                        </span>
                      </label>
                    ))}
                    {!filteredApartments.length && (
                      <p className="muted">
                        Aucun appartement ne correspond à ces filtres.
                      </p>
                    )}
                  </div>
                  {selectedApartments.length > 0 && (
                    <p
                      className="saada-scope-note"
                      role="status"
                      data-testid="apartment-scope-notice"
                    >
                      <strong>Portée de la sélection :</strong>{" "}
                      {selectedApartments.length} appartement(s) (
                      {selectedApartments
                        .map((r: string) => placeLabel(r))
                        .join(", ")}
                      ). Seules les surfaces extérieures de chaque logement
                      choisi sont planifiées, jamais l’étage entier : son
                      secteur présumé (partie de façade la plus proche de son
                      repère). La source ne fournit ni cloisons ni lien
                      fenêtres-logement : ce secteur sert à cadrer et à mesurer
                      la couverture, pas à attribuer un défaut au client. Les
                      limites entre logements et les parties communes (entrée,
                      acrotère) sont exclues.
                    </p>
                  )}
                </>
              )}
              <div className="saada-launchbar">
                <div>
                  <strong>
                    {scope === "residence"
                      ? "Résidence entière"
                      : scope === "buildings"
                        ? `${selectedBuildings.length} bâtiment(s) sélectionné(s)`
                        : `${selectedApartments.length} appartement(s) sélectionné(s)`}
                  </strong>
                  <p>
                    {plan
                      ? `${plan.inspection_points} points photo · ${plan.transit_segments} segments de transit`
                      : busy
                        ? planProgress
                        : "Le plan et les indisponibilités seront calculés sur le simulateur."}
                  </p>
                </div>
                <button
                  className="btn btn-primary"
                  disabled={
                    busy ||
                    active ||
                    executorOnline !== true ||
                    (scope === "buildings" && !selectedBuildings.length) ||
                    (scope === "apartments" && !selectedApartments.length)
                  }
                  onClick={prepare}
                >
                  {busy ? "Calcul du plan…" : "Calculer le plan"}
                </button>
              </div>
              {executorOnline === false && (
                <p className="saada-inline-error" role="status">
                  L’exécuteur WSL est hors ligne. L’inspection ne peut pas être
                  lancée.
                </p>
              )}
              {plan && (
                <div className="saada-plan-summary">
                  <div className="saada-plan-count">
                    <strong>{plan.inspection_points}</strong>
                    <span>points photo</span>
                  </div>
                  <div className="saada-plan-count">
                    <strong>{plan.transit_segments}</strong>
                    <span>segments de transit</span>
                  </div>
                  <div className="saada-plan-count">
                    <strong>{plan.building_count}</strong>
                    <span>bâtiments</span>
                  </div>
                  <div className="saada-plan-notes">
                    {plan.validation_limit && (
                      <p className="saada-inline-warning">
                        Essai court :{" "}
                        {plan.validation_limit.points_in_short_mission} point(s)
                        retenu(s) sur{" "}
                        {plan.validation_limit.points_before_limit} du périmètre
                        cible.
                      </p>
                    )}
                    {plan.executor_busy && (
                      <p className="saada-inline-warning" role="status">
                        Lancement indisponible : le simulateur est occupé par la
                        mission{" "}
                        <code>{plan.busy_mission_id || "en cours"}</code>.
                        Vérifiez son retour ou sa récupération avant de lancer
                        une nouvelle sortie.{" "}
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() =>
                            plan.busy_mission_id &&
                            openMission(plan.busy_mission_id, true)
                          }
                        >
                          Ouvrir la mission active
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={refreshPlanAvailability}
                        >
                          Vérifier à nouveau
                        </button>
                      </p>
                    )}
                    {plan.shared_surfaces > 0 && (
                      <p>
                        Certains points couvrent des surfaces communes ou
                        plusieurs appartements. Une anomalie restera «
                        Attribution à confirmer » si les métadonnées ne
                        permettent pas de la localiser.
                      </p>
                    )}
                    {plan.unavailable_targets?.map((x: any) => (
                      <p key={x.reference} className="saada-inline-error">
                        {x.reference} · {x.reason}
                      </p>
                    ))}
                    {(plan.apartment_targets?.length ?? 0) > 0 && (
                      <div
                        className="saada-apartment-scope"
                        data-testid="apartment-plan-scope"
                      >
                        <strong>Surfaces planifiées par appartement</strong>
                        <ul>
                          {(plan.apartment_targets || []).map((t: any) => (
                            <li key={t.reference}>
                              <span>
                                <b>{placeLabel(t.reference)}</b> · {t.points}{" "}
                                point(s) ·{" "}
                                {t.facades.length
                                  ? t.facades
                                      .map((f: string) => partLabel(f))
                                      .join(" + ")
                                  : "aucune façade accessible"}
                              </span>
                              {t.surfaces.map((x: any) => (
                                <small key={x.surface_id}>
                                  {partLabel(x.facade_ref)} : {x.points}{" "}
                                  point(s), secteur présumé couvert à{" "}
                                  {Math.round(
                                    (x.horizontal_coverage || 0) * 100,
                                  )}{" "}
                                  % en largeur ×{" "}
                                  {Math.round((x.vertical_coverage || 0) * 100)}{" "}
                                  % en hauteur
                                  {x.horizontal_coverage < 0.99 ||
                                  x.vertical_coverage < 0.99
                                    ? " — couverture incomplète"
                                    : ""}
                                  {x.planned_associations?.includes(
                                    "to_confirm",
                                  )
                                    ? " · image partagée avec un logement voisin : attribution à confirmer"
                                    : x.planned_associations?.includes(
                                          "primary",
                                        )
                                      ? " · image principalement dans le secteur"
                                      : " · image entièrement dans le secteur"}
                                  {x.unavailable
                                    ? " · vue sûre indisponible"
                                    : ""}
                                </small>
                              ))}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {plan.unavailable_views?.length > 0 && (
                      <details>
                        <summary>
                          {plan.unavailable_views.length} vue(s) indisponible(s)
                        </summary>
                        <ul>
                          {plan.unavailable_views
                            .slice(0, 30)
                            .map((v: any, i: number) => (
                              <li key={i}>
                                {v.building_id} · {v.facade_id} · {v.reason}
                              </li>
                            ))}
                        </ul>
                      </details>
                    )}
                  </div>
                  <button
                    className="btn btn-primary"
                    disabled={
                      busy ||
                      active ||
                      executorOnline !== true ||
                      plan.executor_busy ||
                      plan.inspection_points === 0 ||
                      plan.unavailable_targets?.length > 0
                    }
                    onClick={launch}
                  >
                    {busy ? "Envoi…" : "Lancer l’inspection"}
                  </button>
                </div>
              )}
            </section>
          )}
          {admin && (
            <section
              className="panel saada-section"
              aria-labelledby="follow-title"
            >
              <div className="saada-section-title">
                <div>
                  <span className="eyebrow">02 · SUIVRE</span>
                  <h2 id="follow-title">Mission en cours</h2>
                  <p>
                    Les statuts proviennent du contrôleur de vol et des exports
                    du simulateur.
                  </p>
                </div>
                {active && (
                  <button
                    className="btn btn-danger"
                    onClick={stop}
                    disabled={
                      stopPending || mission?.status === "stop_requested"
                    }
                  >
                    {stopPending
                      ? "Envoi de la demande…"
                      : "Arrêter et revenir au H"}
                  </button>
                )}
              </div>
              {mission ? (
                <>
                  {mission.status === "recovery_required" && (
                    <>
                      <section
                        className="panel saada-recovery-review"
                        role="status"
                      >
                        <strong>
                          Le résultat précédent attend une vérification de
                          récupération.
                        </strong>
                        <p>
                          {landingResult?.status === "outside_H"
                            ? "Un atterrissage hors H est indiqué dans les preuves."
                            : landingResult?.status === "landed_on_H"
                              ? "Un atterrissage au H est indiqué dans les preuves."
                              : "Aucune preuve d’atterrissage final n’est disponible."}{" "}
                          {landingResult?.status === "outside_H"
                            ? "L’atterrissage hors H et le désarmement terminal sont enregistrés; cette mission reste incomplète."
                            : "L’atterrissage et le désarmement restent non confirmés."}{" "}
                          Les preuves de capture et le checkpoint sont
                          conservés.
                        </p>
                        {recoveryError && (
                          <p className="saada-inline-error" role="alert">
                            Vérification de récupération refusée :{" "}
                            {recoveryError}
                          </p>
                        )}
                        {(landingResult?.status === "landed_on_H" ||
                          landingResult?.status === "outside_H") && (
                          <button
                            className="btn btn-secondary"
                            disabled={recoveryBusy}
                            onClick={acknowledgeRecovery}
                          >
                            {recoveryBusy
                              ? "Vérification…"
                              : "Vérifier une fin de vol terminale"}
                          </button>
                        )}
                        {admin && (
                          <div className="saada-close-without-flight">
                            <p>
                              Clore sans nouveau vol : possible seulement si le
                              dernier démarrage n’a jamais décollé, ou si le
                              contact au sol et le désarmement ont été vérifiés
                              en fin de run, et si aucun processus Gazebo/PX4,
                              aucune session ni aucun verrou ne reste actif. La
                              mission restera en échec et l’atterrissage au H
                              non confirmé ; les preuves sont conservées.
                            </p>
                            <button
                              data-testid="close-sitl-mission"
                              className="btn btn-secondary"
                              disabled={recoveryBusy}
                              onClick={closeAfterSitlLoss}
                            >
                              Clore sans nouveau vol
                            </button>
                          </div>
                        )}
                      </section>
                      {mission.status === "recovery_required" &&
                        admin &&
                        failedRun?.run_status?.mission === "runtime_failed" &&
                        failedRun.run_status.inspection_result
                          ?.completed_points === 0 &&
                        !failedRun.frames?.length && (
                          <section
                            className="panel saada-recovery-review"
                            aria-labelledby="ground-abort-retry-title"
                          >
                            <strong id="ground-abort-retry-title">
                              Échec au sol sans capture
                            </strong>
                            <p>
                              Run {failedRun.run_id} · {failedRun.first_error}.
                              Les preuves terminales seront revérifiées côté
                              exécuteur. Une nouvelle tentative conservera les{" "}
                              {captured} points déjà validés; l’ancien run
                              restera en échec.
                            </p>
                            <button
                              data-testid="retry-safe-ground-abort"
                              className="btn btn-primary"
                              disabled={recoveryBusy}
                              onClick={retrySafeStartup}
                            >
                              {recoveryBusy
                                ? "Vérification des preuves…"
                                : "Réessayer après vérification au sol"}
                            </button>
                            {recoveryError && (
                              <p className="saada-inline-error" role="alert">
                                Nouvelle tentative refusée : {recoveryError}
                              </p>
                            )}
                          </section>
                        )}
                      {!confirmedOutsideHTerminal && (
                        <section
                          className="panel saada-recovery-review"
                          aria-labelledby="sitl-loss-title"
                        >
                          <strong id="sitl-loss-title">
                            Récupération après perte de session Gazebo/PX4 SITL
                          </strong>
                          <p>
                            Cette procédure ne confirme aucun atterrissage. Elle
                            ne s’applique qu’après disparition du lanceur, des
                            processus de vol et de toute autre mission. Le
                            simulateur reste verrouillé jusqu’à une reprise
                            explicite.
                          </p>
                          {sitlRecoveryError && (
                            <p className="saada-inline-error" role="alert">
                              Vérification SITL indisponible :{" "}
                              {sitlRecoveryError}
                            </p>
                          )}
                          {!sitlRecovery && (
                            <p role="status">
                              Vérification des processus et des preuves du
                              checkpoint…
                            </p>
                          )}
                          {sitlRecovery && (
                            <>
                              <p>
                                <strong>
                                  {sitlRecovery.checkpoint_summary}
                                </strong>
                              </p>
                              <ul className="saada-recovery-checks">
                                {sitlRecovery.checks?.map((check: any) => (
                                  <li
                                    key={check.name}
                                    data-passed={check.passed}
                                  >
                                    {check.passed ? "✓" : "⚠"} {check.detail}
                                  </li>
                                ))}
                              </ul>
                              <button
                                data-testid="confirm-sitl-loss"
                                className="btn btn-danger"
                                disabled={
                                  recoveryBusy || !sitlRecovery.recoverable
                                }
                                onClick={confirmSitlLoss}
                              >
                                {recoveryBusy
                                  ? "Enregistrement…"
                                  : "Confirmer la perte de la session SITL"}
                              </button>
                            </>
                          )}
                        </section>
                      )}
                    </>
                  )}
                  {mission.status === "recovery_required" &&
                    admin &&
                    !confirmedOutsideHTerminal && (
                      <KeptSessionPanel
                        missionId={mission.mission_id}
                        onStopped={() => setSitlRefresh((n) => n + 1)}
                      />
                    )}
                  {mission.status === "interrupted_sitl" && (
                    <section
                      className="panel saada-recovery-review"
                      role="status"
                    >
                      <strong>Interrompu — session de simulation perdue</strong>
                      <p>
                        L’ancien run est conservé. Atterrissage :{" "}
                        <strong>non confirmé</strong>. Le checkpoint vérifié
                        indique{" "}
                        <strong>
                          {sitlRecovery?.checkpoint_summary ||
                            "preuves conservées"}
                        </strong>
                        . Cette étape n’a démarré aucun vol.
                      </p>
                      {sitlRecoveryError && (
                        <p className="saada-inline-error" role="alert">
                          Contrôles avant reprise refusés : {sitlRecoveryError}
                        </p>
                      )}
                      {sitlRecovery && (
                        <>
                          <ul className="saada-recovery-checks">
                            {sitlRecovery.checks?.map((check: any) => (
                              <li key={check.name} data-passed={check.passed}>
                                {check.passed ? "✓" : "⚠"} {check.detail}
                              </li>
                            ))}
                          </ul>
                          <p>
                            La reprise gardera l’ID de mission, créera un
                            nouveau run, repartira du H et exécutera le prévol
                            normal. Les {sitlRecovery.verified_points} preuves
                            vérifiées sur {sitlRecovery.total_points} seront
                            réutilisées; le premier point sans photo reste à
                            traiter.
                          </p>
                          <button
                            data-testid="resume-sitl-mission"
                            className="btn btn-primary"
                            disabled={recoveryBusy || !sitlRecovery.recoverable}
                            onClick={resumeSitlLoss}
                          >
                            {recoveryBusy
                              ? "Préparation de la reprise…"
                              : `Reprendre l’inspection (${sitlRecovery.verified_points}/${sitlRecovery.total_points})`}
                          </button>{" "}
                          <button
                            data-testid="close-sitl-mission"
                            className="btn btn-secondary"
                            disabled={recoveryBusy || !sitlRecovery.recoverable}
                            onClick={closeAfterSitlLoss}
                          >
                            Clore sans nouveau vol
                          </button>
                        </>
                      )}
                      {!sitlRecovery && !sitlRecoveryError && (
                        <p role="status">
                          Vérification qu’aucun vol n’est actif avant
                          d’autoriser la reprise…
                        </p>
                      )}
                      {recoveryError && (
                        <p className="saada-inline-error" role="alert">
                          Reprise refusée : {recoveryError}
                        </p>
                      )}
                    </section>
                  )}
                  {mission.status === "recovery_required" &&
                    outsideHRecovery &&
                    outsideHRecovery.checks?.some(
                      (check: any) =>
                        check.name === "latest_run_confirmed_outside_H" &&
                        check.passed,
                    ) && (
                      <section
                        className="panel saada-recovery-review"
                        aria-labelledby="outside-h-restart-title"
                      >
                        <strong id="outside-h-restart-title">
                          La sortie précédente a atterri hors du H
                        </strong>
                        <p>
                          Run {outsideHRecovery.run_id} · écart mesuré{" "}
                          {Number(
                            outsideHRecovery.last_landing_error_m || 0,
                          ).toFixed(2)}{" "}
                          m. L’ancien run restera en échec. Une reprise
                          explicite créera un nouveau run dans une nouvelle
                          session SITL au H, conservera le checkpoint et exigera
                          le prévol normal.
                        </p>
                        <p>
                          {outsideHRecovery.recoverable
                            ? "Les contrôles permettent une reprise explicite."
                            : "Reprise bloquée : corrigez les contrôles en échec avant tout nouveau vol."}
                        </p>
                        <ul className="saada-recovery-checks">
                          {outsideHRecovery.checks?.map((check: any) => (
                            <li key={check.name} data-passed={check.passed}>
                              {check.passed ? "✓" : "⚠"} {check.detail}
                            </li>
                          ))}
                        </ul>
                        <p>
                          Progression vérifiée :{" "}
                          <strong>{outsideHRecovery.checkpoint_summary}</strong>
                        </p>
                        <button
                          data-testid="resume-outside-h"
                          className="btn btn-primary"
                          disabled={
                            recoveryBusy || !outsideHRecovery.recoverable
                          }
                          onClick={resumeAfterOutsideH}
                        >
                          {recoveryBusy
                            ? "Nouvelle session…"
                            : "Reprendre dans une nouvelle session SITL au H"}
                        </button>
                        {outsideHRecoveryError && (
                          <p className="saada-inline-error" role="alert">
                            Vérification indisponible : {outsideHRecoveryError}
                          </p>
                        )}
                      </section>
                    )}
                  <div className="saada-mission-overview">
                    <div>
                      <span className="muted">État de la mission</span>
                      <strong className="saada-status-pill">
                        {missionStatusLabel(mission)}
                      </strong>
                    </div>
                    <div>
                      <span className="muted">Périmètre</span>
                      <strong>
                        {mission.scope === "residence"
                          ? "Toute la résidence"
                          : `${mission.target_references.length} cible(s)`}
                      </strong>
                    </div>
                    <div>
                      <span className="muted">Sorties / captures</span>
                      <strong>
                        {runs.length} sortie(s) · {captureProgress}
                      </strong>
                    </div>
                    <div>
                      <span className="muted">Phase de vol</span>
                      <strong>{phaseText}</strong>
                      {operatorReturn && (
                        <small>
                          Arrêt demandé ·{" "}
                          {landingResult?.status === "landed_on_H"
                            ? "Retour au H confirmé"
                            : "Retour au H en cours"}
                        </small>
                      )}
                    </div>
                    <div>
                      <span className="muted">Résultat de l’inspection</span>
                      <strong>
                        {active
                          ? mission.status === "queued"
                            ? "En attente de démarrage"
                            : "Inspection en cours"
                          : mission.status === "planned"
                            ? "Prête à lancer"
                            : [
                                  "recovery_required",
                                  "interrupted_sitl",
                                  "failed",
                                ].includes(mission.status)
                              ? "Inspection interrompue"
                              : missionSummary
                                ? missionSummary.inspection_completed
                                  ? "Inspection terminée"
                                  : "Inspection interrompue"
                                : "En cours"}
                      </strong>
                    </div>
                    <div>
                      <span className="muted">Atterrissage</span>
                      <strong>{landingText}</strong>
                    </div>
                  </div>
                  {mission.status !== "failed" &&
                    mission.status !== "recovery_required" &&
                    Array.isArray(mission.incidents) &&
                    mission.incidents.length > 0 && (
                      <div className="saada-inline-warning">
                        <strong>
                          Incidents de sécurité antérieurs (historique, résolus
                          par reprise)
                        </strong>
                        {mission.incidents.map((incident) => (
                          <p key={incident.run_id} className="ai-small">
                            Run <code>{incident.run_id}</code> ·{" "}
                            {incident.stage || "vol"} : {incident.error}
                            {incident.landing === "landed_on_H"
                              ? " · posé sur le H"
                              : incident.landing
                                ? ` · atterrissage de sécurité hors du H (${incident.landing})`
                                : ""}
                          </p>
                        ))}
                      </div>
                    )}
                  {mission.status === "failed" && (
                    <div className="saada-inline-error" role="alert">
                      <strong>
                        {failedRun?.run_status?.mission === "startup_failed"
                          ? "Échec avant décollage"
                          : "Inspection interrompue"}
                      </strong>
                      {failedRun && (
                        <>
                          <br />
                          Étape :{" "}
                          {failedRun.failure_stage || "démarrage du simulateur"}
                          <br />
                          Motif : <code>{failedRun.first_error}</code>
                          <br />
                          Run : {failedRun.run_id}
                        </>
                      )}
                      {!failedRun && mission.error && (
                        <>
                          <br />
                          Motif : {mission.error}
                        </>
                      )}
                      {admin &&
                        ["navigation_failed", "runtime_failed"].includes(
                          failedRun?.run_status?.mission,
                        ) &&
                        failedRun?.run_status?.return_result?.status ===
                          "returned" &&
                        failedRun?.run_status?.landing_result?.status ===
                          "landed_on_H" &&
                        Number(
                          failedRun?.run_status?.landing_result
                            ?.horizontal_error_m,
                        ) <= 0.5 && (
                          <p>
                            <button
                              data-testid="resume-safe-landing"
                              className="btn btn-primary"
                              disabled={recoveryBusy}
                              onClick={resumeAfterSafeLanding}
                            >
                              {recoveryBusy
                                ? "Vérification…"
                                : "Reprendre après retour confirmé au H"}
                            </button>
                          </p>
                        )}
                      {admin &&
                        failedRun?.run_status?.mission === "startup_failed" && (
                          <p>
                            <button
                              className="btn btn-secondary"
                              disabled={recoveryBusy}
                              onClick={retrySafeStartup}
                            >
                              {recoveryBusy
                                ? "Vérification…"
                                : "Réessayer après échec de démarrage"}
                            </button>
                          </p>
                        )}
                      {admin &&
                        failedRun?.run_status?.mission !== "startup_failed" &&
                        failedRun?.run_status?.flight_attempted === false &&
                        !failedRun?.frames?.length && (
                          <p>
                            <button
                              data-testid="retry-unarmed-startup"
                              className="btn btn-secondary"
                              disabled={recoveryBusy}
                              onClick={retrySafeStartup}
                            >
                              {recoveryBusy
                                ? "Vérification…"
                                : "Réessayer après échec avant armement"}
                            </button>
                          </p>
                        )}
                      {recoveryError && (
                        <p role="alert">Reprise refusée : {recoveryError}</p>
                      )}
                    </div>
                  )}
                  {stopError && (
                    <p className="saada-inline-error" role="alert">
                      Demande d’arrêt non transmise : {stopError}
                    </p>
                  )}
                  <div
                    className="saada-progress"
                    role="progressbar"
                    aria-label="Progression cumulée des points photo distincts avec capture valide"
                    aria-valuemin={0}
                    aria-valuemax={Math.max(1, missionPointTotal)}
                    aria-valuenow={captured}
                  >
                    <span
                      style={{
                        width: `${Math.min(100, (100 * captured) / Math.max(1, missionPointTotal))}%`,
                      }}
                    />
                  </div>
                  {landingFinalized &&
                    latestRun &&
                    !notFlown &&
                    !mission.executor?.imports?.some(
                      (item: any) => item.run_id === latestRun.run_id,
                    ) && (
                      <p className="saada-inline-warning" role="status">
                        Import des résultats en cours…
                      </p>
                    )}
                  {mission.executor?.imports?.some(
                    (item: any) => item.import_error,
                  ) && (
                    <p className="saada-inline-error" role="alert">
                      Import des résultats incomplet :{" "}
                      {
                        mission.executor.imports.find(
                          (item: any) => item.import_error,
                        )?.import_error
                      }
                    </p>
                  )}
                  {mission.executor?.stale && (
                    <p className="saada-inline-warning">
                      Connexion à l’exécuteur interrompue. L’état affiché peut
                      être ancien.
                    </p>
                  )}
                  <Suspense
                    fallback={
                      <div className="saada-model-loading">
                        Préparation de la vue 3D…
                      </div>
                    }
                  >
                    <SaadaModelViewer
                      position={telemetryPosition}
                      receivedAt={telemetryReceivedAt}
                      acquisitionAt={telemetryAcquiredAt}
                      yaw={telemetryYaw}
                      missionActive={!!active}
                      buildings={tree?.buildings || []}
                      highlight={highlightBuildings}
                    />
                  </Suspense>
                  <details className="saada-tech">
                    <summary>Détails techniques et journaux</summary>
                    <p>
                      Mission : <code>{mission.mission_id}</code>
                    </p>
                    {currentFlight && (
                      <pre>{JSON.stringify(currentFlight, null, 2)}</pre>
                    )}
                    {runs.map((r: any) => (
                      <p key={r.run_id}>
                        Run <code>{r.run_id}</code> · {r.path} ·{" "}
                        {r.mission_summary?.stop_reason || "en cours"}
                      </p>
                    ))}
                    {mission.executor?.error &&
                      (["failed", "recovery_required"].includes(mission.status) ? (
                        <p className="saada-inline-error">
                          {mission.executor.error}
                        </p>
                      ) : (
                        <p className="muted">
                          Dernier message de l’exécuteur (historique) :{" "}
                          {mission.executor.error}
                        </p>
                      ))}
                  </details>
                </>
              ) : (
                <div className="saada-empty">
                  <strong>Aucune mission en cours</strong>
                  <p>
                    Calculez un plan puis lancez une inspection pour suivre les
                    mesures du drone.
                  </p>
                </div>
              )}
            </section>
          )}
          {admin && (
            <section
              className="panel saada-section"
              aria-labelledby="results-title"
            >
              <div className="saada-section-title">
                <div>
                  <span className="eyebrow">03 · RÉSULTATS</span>
                  <h2 id="results-title">Captures et détections</h2>
                  <p>
                    Une capture valide prouve une photo. Le score YOLO ne
                    confirme pas à lui seul une anomalie.
                  </p>
                </div>
              </div>
              {detections.length > 0 && (
                <div
                  className="saada-detection-list"
                  aria-label="Anomalies candidates issues de YOLO"
                >
                  <h3>Anomalies détectées</h3>
                  {detections.map((d: any) => (
                    <article
                      className="saada-detection-card"
                      key={`${d.run_id}:${d.id}`}
                    >
                      <DetectionImage
                        missionId={d.mission_id}
                        runId={d.run_id}
                        detectionId={d.id}
                      />
                      <div>
                        <strong>
                          {d.class_name || "Classe YOLO inconnue"} ·{" "}
                          {d.imported?.status === "confirmed"
                            ? "confirmée par revue"
                            : "candidate à vérifier"}
                        </strong>
                        <p>
                          Score :{" "}
                          {typeof d.confidence === "number"
                            ? `${(d.confidence * 100).toFixed(1)} %`
                            : "non renseigné"}{" "}
                          · Run {d.run_id}
                        </p>
                        <p>
                          {placeLabel(
                            d.imported?.building_ref,
                            "Bâtiment à confirmer",
                          )}{" "}
                          ·{" "}
                          {partLabel(
                            d.imported?.facade_ref,
                            "façade à confirmer",
                          )}{" "}
                          ·{" "}
                          {partLabel(
                            d.imported?.floor_ref,
                            "étage à confirmer",
                          )}
                        </p>
                        <p>
                          {d.imported?.apartment_reference
                            ? `Appartement ${placeLabel(d.imported.apartment_reference)}`
                            : "Appartement à confirmer"}
                          {d.imported?.attribution_reason
                            ? ` · ${d.imported.attribution_reason}`
                            : ""}
                        </p>
                        {d.bbox && (
                          <small>
                            Zone détectée : {JSON.stringify(d.bbox)}
                          </small>
                        )}
                        {d.imported?.anomaly_id && (
                          <a
                            className="btn btn-secondary"
                            href={`/app/anomalies/${d.imported.anomaly_id}`}
                          >
                            Ouvrir et examiner
                          </a>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              )}
              {admin &&
                mission &&
                !active &&
                (mission.executor?.runs || []).length > 0 && (
                  <RunMapPanel
                    missionId={mission.mission_id}
                    runs={mission.executor.runs}
                  />
                )}
              {(mission?.executor?.runs || []).length > 0 && (
                <div className="saada-videos" aria-label="Vidéos des vols">
                  <h3>Vidéos des vols</h3>
                  {(mission!.executor.runs as any[]).map(
                    (r: any, i: number, all: any[]) => (
                      <RunVideo
                        key={r.run_id}
                        missionId={mission!.mission_id}
                        run={r}
                        active={
                          i === all.length - 1 &&
                          ["queued", "running", "stop_requested"].includes(
                            mission!.status,
                          )
                        }
                      />
                    ),
                  )}
                </div>
              )}
              {frames.length > 0 ? (
                <>
                  <div className="saada-gallery-filters">
                    <label>
                      Bâtiment
                      <select
                        value={frameBuilding}
                        onChange={(e) => setFrameBuilding(e.target.value)}
                      >
                        <option value="">Tous</option>
                        {tree.buildings.map((b) => (
                          <option key={b.reference} value={b.reference}>
                            {b.label || b.reference}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Étage
                      <input
                        value={frameFloor}
                        onChange={(e) => setFrameFloor(e.target.value)}
                        placeholder="Tous"
                      />
                    </label>
                    <label>
                      Détections
                      <select
                        value={frameAnomaly}
                        onChange={(e) => setFrameAnomaly(e.target.value)}
                      >
                        <option value="all">Tous les runs</option>
                        <option value="detected">
                          Runs avec détection brute
                        </option>
                        <option value="none">Runs sans détection brute</option>
                      </select>
                    </label>
                  </div>
                  <div className="saada-gallery">
                    {visibleFrames.slice(0, galleryLimit).map((f: any) => (
                      <button
                        className="saada-photo-card"
                        key={`${f.run_id}:${f.request_id}`}
                        data-run-id={f.run_id}
                        data-capture-name={f.name}
                        onClick={() =>
                          setSelectedFrame({
                            ...f,
                            mission_id: mission?.mission_id,
                          })
                        }
                      >
                        <MissionThumbnail
                          missionId={mission!.mission_id}
                          runId={f.run_id}
                          name={f.name}
                        />
                        <span>
                          <strong>
                            {f.context?.waypoint || f.waypoint || f.name}
                          </strong>
                          <small>
                            {placeLabel(
                              f.context?.mission_target_references
                                ?.building_ref,
                              "Bâtiment à confirmer",
                            )}{" "}
                            ·{" "}
                            {partLabel(
                              f.context?.mission_target_references?.floor_ref,
                              "étage à confirmer",
                            )}
                          </small>
                          <small>
                            Run : {f.report?.raw_detections || 0} détection(s)
                            brute(s) · {f.report?.candidate_anomalies || 0}{" "}
                            candidate(s) ·{" "}
                            {f.report?.unique_confirmed_anomalies || 0}{" "}
                            confirmée(s)
                          </small>
                        </span>
                      </button>
                    ))}
                  </div>
                  {visibleFrames.length > galleryLimit && (
                    <p className="saada-gallery-more">
                      <span className="muted">
                        {galleryLimit} / {visibleFrames.length} captures
                        affichées
                      </span>{" "}
                      <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => setGalleryLimit((n) => n + GALLERY_PAGE)}
                      >
                        Afficher{" "}
                        {Math.min(
                          GALLERY_PAGE,
                          visibleFrames.length - galleryLimit,
                        )}{" "}
                        de plus
                      </button>
                    </p>
                  )}
                  {!visibleFrames.length && (
                    <p className="muted">
                      Aucune capture ne correspond aux filtres.
                    </p>
                  )}
                </>
              ) : admin && mission && !active ? (
                <div className="saada-empty">
                  <strong>
                    Les photos apparaîtront après l’export de la sortie.
                  </strong>
                  <p>
                    Les résultats sont importés à partir du manifeste de cette
                    mission, jamais depuis le dossier le plus récent.
                  </p>
                </div>
              ) : (
                <div className="saada-empty">
                  <strong>
                    Les photos apparaîtront après l’export de la sortie.
                  </strong>
                  <p>
                    Les résultats sont importés à partir du manifeste de cette
                    mission, jamais depuis le dossier le plus récent.
                  </p>
                </div>
              )}
              {history.length > 0 && (
                <div className="saada-history">
                  <h3>Historique des missions</h3>
                  {history.map((h: any) => (
                    <button
                      key={h.mission_id}
                      data-mission-id={h.mission_id}
                      className="saada-history-row"
                      onClick={() => openMission(h.mission_id)}
                    >
                      <span>
                        <strong>
                          {h.scope === "residence"
                            ? "Toute la résidence"
                            : `${h.target_references?.length || 0} cible(s)`}
                        </strong>
                        <small>
                          {new Date(h.created_at).toLocaleString("fr-FR")}
                        </small>
                      </span>
                      <span>{missionStatusLabel(h)}</span>
                      <span>
                        {h.plan_summary?.inspection_points || 0} points
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </section>
          )}
        </>
      )}
      {selectedFrame && (
        <div
          className="saada-lightbox"
          role="dialog"
          aria-modal="true"
          aria-label="Détail de la capture"
          onClick={() => setSelectedFrame(null)}
        >
          <button
            className="saada-lightbox-close"
            onClick={() => setSelectedFrame(null)}
            aria-label="Fermer"
          >
            ×
          </button>
          {frameUrl && (
            <img
              src={frameUrl}
              alt={`Capture ${selectedFrame.waypoint || selectedFrame.name}`}
            />
          )}
          <aside>
            <h2>{selectedFrame.waypoint || selectedFrame.name}</h2>
            <p>
              Logement(s) dans le champ prévu :{" "}
              <strong>
                {selectedFrame.context?.mission_target_references?.apartment_candidates
                  ?.map((r: string) => placeLabel(r))
                  .join(", ") || "aucun lien individuel établi"}
              </strong>
            </p>
            <p className="muted">
              Le rattachement définitif est recalculé à l’import depuis la pose
              réelle de la prise de vue.
            </p>
            <p>
              Les totaux YOLO affichés dans la galerie concernent le run entier.
              Les détections ne sont rattachées à cette photo que si leur clé de
              surface correspond.
            </p>
            {selectedFrameDetections.length ? (
              selectedFrameDetections.map((d: any) => (
                <article key={d.id} className="saada-detection">
                  <strong>
                    {d.class_name || "Classe YOLO inconnue"} ·{" "}
                    {d.imported?.status === "confirmed"
                      ? "confirmée"
                      : "candidate à confirmer"}
                  </strong>
                  <span>
                    Score :{" "}
                    {typeof d.confidence === "number"
                      ? `${(d.confidence * 100).toFixed(1)} %`
                      : "non renseigné"}
                  </span>
                  <span>
                    Attribution :{" "}
                    {d.imported?.apartment_reference
                      ? placeLabel(d.imported.apartment_reference)
                      : "Appartement à confirmer"}
                  </span>
                  {d.bbox && <span>Zone : {JSON.stringify(d.bbox)}</span>}
                </article>
              ))
            ) : (
              <p>
                Aucune détection localisée à la clé de surface de cette photo.
              </p>
            )}
            <a
              className="btn btn-secondary"
              href={
                mission?.executor?.imports?.find(
                  (i: any) => i.run_id === selectedFrame.run_id,
                )?.inspection_id
                  ? `/app/inspections/${mission.executor.imports.find((i: any) => i.run_id === selectedFrame.run_id).inspection_id}`
                  : "/app/inspections"
              }
            >
              Préparer le rapport
            </a>
            <a className="btn btn-secondary" href="/app/interventions">
              Planifier une intervention
            </a>
          </aside>
        </div>
      )}
    </div>
  );
}

// A queued mission stopped before its first sortie never flew; the executor
// records it as finished with this reason.
function missionStatusLabel(m: any) {
  const reason = String(m?.error || m?.executor?.error || "");
  if (m?.status === "finished" && reason.includes("operator_stop_after_sortie"))
    return "Arrêtée par l’opérateur";
  const flown = (m?.executor?.runs?.length || m?.executor?.run_count || 0) > 0;
  return m?.status === "finished" &&
    reason.includes("operator_stop_before_first_sortie")
    ? flown
      ? "Arrêtée par l’opérateur"
      : "Annulée avant décollage"
    : statusLabel[m?.status] || m?.status;
}

function MissionThumbnail({
  missionId,
  runId,
  name,
}: {
  missionId: string;
  runId: string;
  name: string;
}) {
  const [src, setSrc] = useState(""),
    [failed, setFailed] = useState(false);
  // Fetch only once visible: with ~1500 campaign photos, fetching every
  // thumbnail on mount exhausted the browser (ERR_INSUFFICIENT_RESOURCES)
  // and blocked the recovery-check request of this page.
  const holder = useRef<HTMLSpanElement | null>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const node = holder.current;
    if (!node || visible) return;
    if (typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: "200px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [visible]);
  useEffect(() => {
    if (!visible) return;
    let active = true;
    let url = "";
    api<Blob>(
      `/saada/missions/${missionId}/runs/${runId}/frames/${encodeURIComponent(name)}`,
      { headers: { Accept: "application/octet-stream" } },
    )
      .then((blob) => {
        url = URL.createObjectURL(blob);
        if (active) setSrc(url);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [missionId, runId, name, visible]);
  return src ? (
    <img src={src} alt={`Capture ${name}`} loading="lazy" />
  ) : failed ? (
    <span
      className="saada-thumb-placeholder"
      role="img"
      aria-label="Capture indisponible"
    >
      Photo indisponible
    </span>
  ) : (
    <span
      ref={holder}
      className="saada-thumb-placeholder"
      aria-label="Chargement de la capture"
    >
      Photo
    </span>
  );
}

const videoStateLabel: Record<string, string> = {
  starting: "Enregistrement en préparation",
  recording: "Enregistrement en cours",
  finalizing: "Export de la vidéo en cours",
  available: "Vidéo disponible",
  failed: "Échec de la vidéo",
  not_recorded: "Aucune vidéo pour ce run",
};

function RunVideo({
  missionId,
  run,
  active,
}: {
  missionId: string;
  run: any;
  active: boolean;
}) {
  const [src, setSrc] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(
    () => () => {
      if (src) URL.revokeObjectURL(src);
    },
    [src],
  );
  const video = run.video || {
    state: "not_recorded",
    reason: "aucune information vidéo pour ce run",
  };
  // A run still flying cannot have a finished video; an exported run whose
  // recorder never finished is reported as failed by the simulator itself.
  const state =
    video.state === "recording" && !active ? "finalizing" : video.state;
  const url = `/saada/missions/${missionId}/runs/${run.run_id}/video`;
  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const blob = await api<Blob>(url, {
        headers: { Accept: "application/octet-stream" },
      });
      setSrc(URL.createObjectURL(blob));
    } catch (e: any) {
      setError(e?.message || "Lecture impossible");
    } finally {
      setLoading(false);
    }
  };
  const download = async () => {
    try {
      const blob = await api<Blob>(url + "?download=true", {
        headers: { Accept: "application/octet-stream" },
      });
      const a = document.createElement("a");
      const href = URL.createObjectURL(blob);
      a.href = href;
      a.download = `${run.run_id}.mp4`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(href), 5000);
    } catch (e: any) {
      setError(e?.message || "Téléchargement impossible");
    }
  };
  return (
    <div className="saada-video" data-testid="run-video" data-state={state}>
      <div>
        <strong>{videoStateLabel[state] || state}</strong>
        <small>
          Run {run.run_id}
          {state === "available" && video.duration_s
            ? ` · ${Math.round(video.duration_s)} s · ${video.frames} images`
            : ""}
          {(state === "failed" || state === "not_recorded") && video.reason
            ? ` · ${video.reason}`
            : ""}
        </small>
      </div>
      {state === "available" &&
        (src ? (
          <>
            <video
              src={src}
              controls
              playsInline
              preload="metadata"
              aria-label={`Vidéo du vol ${run.run_id}`}
              // A blocked or undecodable source must not leave a silent black box.
              onError={(event) => {
                const code = event.currentTarget.error?.code;
                setError(
                  code === 4
                    ? "Le navigateur refuse ce fichier vidéo (format non pris en charge ou bloqué)."
                    : "Lecture de la vidéo impossible.",
                );
              }}
            />
            <span className="saada-video-actions">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={download}
              >
                Télécharger
              </button>
            </span>
          </>
        ) : (
          <span className="saada-video-actions">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={load}
              disabled={loading}
            >
              {loading ? "Chargement…" : "Lire la vidéo"}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={download}
            >
              Télécharger
            </button>
          </span>
        ))}
      {error && (
        <p className="saada-inline-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

function DetectionImage({
  missionId,
  runId,
  detectionId,
}: {
  missionId: string;
  runId: string;
  detectionId: string;
}) {
  const [src, setSrc] = useState(""),
    [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    let url = "";
    api<Blob>(
      `/saada/missions/${missionId}/runs/${runId}/detections/${encodeURIComponent(detectionId)}/image`,
      { headers: { Accept: "application/octet-stream" } },
    )
      .then((blob) => {
        url = URL.createObjectURL(blob);
        if (active) setSrc(url);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [missionId, runId, detectionId]);
  return src ? (
    <img
      className="saada-detection-image"
      src={src}
      alt={`Photo de la détection ${detectionId}`}
      loading="lazy"
    />
  ) : (
    <span
      className="saada-thumb-placeholder saada-detection-image"
      role={failed ? "img" : "status"}
      aria-label={failed ? "Photo indisponible" : "Chargement de la photo"}
    >
      {failed ? "Photo indisponible" : "Chargement…"}
    </span>
  );
}
