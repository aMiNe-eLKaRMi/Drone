# Autonomous UAV Inspection of Earthen Heritage Architecture

[![ROS2](https://img.shields.io/badge/ROS2-Humble%2F%20Jazzy-blue.svg)](https://docs.ros.org/)
[![PX4](https://img.shields.io/badge/PX4-Autopilot-red.svg)](https://px4.io/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.0%2B-orange.svg)](https://pytorch.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

This repository is the unified successor to the original `droneit` PX4/Gazebo prototype. It preserves the validated flight, camera-bridge, rosbag, and navigation tools while adding the earthen-wall inspection package on top.

The operational path is:

```text
PX4 SITL/Gazebo -> MAVROS -> camera bridge -> waypoint trigger
    -> RGB capture -> detector -> ambiguous detection
    -> revisit PoseArray -> migrated A* planner
```

The VLM and trained-model backends are selectable, but require the corresponding model/data assets. Without those assets the package runs its explicit structural fallback detectors; fallback output must not be used as research results.

---

## 🏛️ Project Architecture Overview

```
                        +---------------------------------------+
                        |  1. Decoupled Waypoint Capture Node   |
                        |   (Captures RGB & Depth @ Waypoint)   |
                        +-------------------+-------------------+
                                            |
                                            v
                        +-------------------+-------------------+
                        |       2. AI Detection Node            |
                        |  [Raw VLM | RAG VLM | YOLOv11]        |
                        |  Outputs: (BBox, Class, Confidence C) |
                        +-------------------+-------------------+
                                            |
                                            v
                   +------------------------+------------------------+
                   |  Confidence Evaluation: C in [0.4, 0.7]?        |
                   +------------------------+------------------------+
                             /                            \
                      YES   /                              \   NO
                           v                                v
         +----------------------------------+    +--------------------------+
         | 3. Revisit Waypoint Generator    |    | Continue Standard        |
         |  • 3D BBox Projection            |    | Coverage Waypoints       |
         |  • Dynamic Standoff Calculation  |    +--------------------------+
         |  • Revisit Waypoint Queue to A*  |
         +----------------------------------+
```

---

## 👥 3-Person Team Roles & Structure

- **Person 1 (AI / VLM Lead)**: Zero-shot VLM integration (`raw_vlm`, `rag_vlm`), CLIP knowledge base embedding generation, prompt optimization, VLM benchmark script (`scripts/eval_vlm_benchmark.py`).
- **Person 2 (YOLO / Data Lead)**: Dataset curation (`SDNET2018`, `MBDD2025`, earthen-augmented sets), YOLOv11 model training (`scripts/train_yolov11.py`), metrics logging.
- **Person 3 (UAV / ROS2 & Sim Lead)**: Gazebo simulation environment setup (`gazebo_simulation/`), confidence-triggered revisit generator (`revisit_waypoint_generator.py`), A* path planner integration, PX4 SITL orchestration.

---

## Repository Directory Structure

```
Autonomous-Drone-Inspection/
├── docker/                 # Unified PX4/Gazebo/ROS2 image and Compose stack
├── docs/                   # Current documentation and migrated legacy notes
├── data/                   # Dataset locations and evaluation assets
├── gazebo_simulation/      # PX4 worlds, earthen facade, and legacy obstacle worlds
├── knowledge_base/         # Defect taxonomy JSON, prompts YAML & reference crops
├── models/                 # Cached CLIP embeddings & trained YOLO weights
├── results/                # 6-condition sweep logs and figures (see results/README.md: earlier Table 4 values were NOT measured)
├── rosbags/                # Flight bags, including migrated legacy evidence
├── scripts/
│   ├── simulation/         # PX4 launch, flight, camera bridge, curated recorder, cleanup tools
│   ├── navigation/         # RTAB-Map, OctoMap, A*, follower, coverage planner, TF bridge
│   └── analysis/           # Bag analyzer, depth/PLY/trajectory exporters
└── src/
    └── uas_earthen_inspection/   # Main ROS2 Python package
        ├── config/               # Parameters configuration (ambiguity thresholds, standoff math)
        ├── launch/               # Parameterized launch files (3x2 matrix evaluation)
        └── uas_earthen_inspection/ # Python ROS2 node sources
```

---

## 🚀 Final Article Experiment Guide (YOLOv11s on Custom GLB)

**This section is the absolute single source of truth for executing the final article experiment combining the custom earthen housing GLB map, the fully trained YOLOv11s model, and the A* confidence-revisit flight strategy on an NVIDIA GPU.**

### 1. Prerequisite: NVIDIA GPU & Container Toolkit
The experiment is orchestrated using Docker Compose to isolate the physics simulation from the AI inference stack. However, since the YOLOv11s model requires sub-10ms inference times (and Gazebo requires heavy 3D acceleration), the host machine *must* have an NVIDIA GPU.

Ensure the host Ubuntu machine has the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) installed. If you can run `nvidia-smi` inside a docker container, you are ready.

### 2. Required Assets Placement
Before running the master script, you must place the trained weights and the custom map exactly in the following directories (the script will refuse to run without them):

*   **YOLOv11s Weights:**
    The deployed weights are set by `yolo_weights_path` in
    `src/uas_earthen_inspection/config/inspection_params.yaml`
    (since 30 Nov 2026: `models/yolo/yolo_saada_ft1.pt`, measured mAP50 0.690 on
    held-out buildings B11-B16; the former `yolo_earthen_v11.pt`, kept, measured 0.0021;
    see the finalisation report [04_AI_EVALUATION.md](https://github.com/aMiNe-eLKaRMi/Drone/blob/863ad36/PROJECT_FINALIZATION/04_AI_EVALUATION.md),
    archived out of the repository on 13 Dec 2026 and kept in the Git history).
    *(The YOLO detection node will automatically lazy-load this file into the AI container's VRAM).*

*   **Custom Houses GLB Map:**
    Place the `.glb` 3D map containing the earthen houses and cracks here:
    `gazebo_simulation/worlds/custom_map.glb`
    *(The simulation uses a custom `custom_inspection.sdf` Gazebo world which is hardcoded to dynamically import this specific `.glb` file with a +90° X rotation (Y-up → Z-up) and a Z offset of `-11.362591743469238 m` to place its ground at Z=0.)*

### 3. Execution Orchestration
Once the assets are in place, the entire pipeline is automated. Run this master script from the repository root:

```bash
bash scripts/run_final_article_experiment.sh
```

**What this script does autonomously:**
1.  **Container Provisioning:** Launches the `uas_sim_headless` container (for Gazebo/PX4) and the `uas_ai_gpu` container (with `runtime: nvidia` for PyTorch/YOLO inference).
2.  **Simulation & Navigation:** Boots PX4, OctoMap, and the A* planner targeting the `custom_inspection` world.
3.  **AI Pipeline:** Starts the ROS2 inspection pipeline (`inspection_pipeline.launch.py`) configured strictly with `detector_backend:=yolo` and `flight_strategy:=revisit`.
4.  **Coverage Flight:** Dispatch a sequence of waypoints covering the map. The revisit-generator will automatically interrupt the planner to zoom in on any ambiguous cracks detected by YOLO.
5.  **Metrics Export:** When the drone completes the mission, the script safely halts recording, kills the simulation, and runs the analyzer.

### 4. Retrieving Your Data
At the end of the script execution, look inside the `rosbags/` directory. The script will export all the necessary metrics and figures for the final article directly into the analysis subfolder of the latest run, including:
*   `trajectory.png` (Top-down visual plot of the flight path and revisits)
*   `local_position.csv` & `velocity_local.csv`
*   Extracted annotated RGB video highlighting YOLO's bounding boxes.

---

## Quick Start Guide

### WSL: complete inspection with Gazebo GUI and automatic video export

From Ubuntu WSL with Docker and WSLg running:

```bash
cd /home/amine/Autonomous-Drone-Inspection
bash scripts/run_full_inspection.sh
```

The script displays a numbered menu: `custom_map.glb`,
`environments/moroccan_mini_city.glb`, and `environments/moroccan_mini_city_v2.glb`.
Type the desired number and press Enter (`q` exits). All nonempty `.glb` files
under `gazebo_simulation/worlds/` are discovered automatically, including subfolders.
Add future environments there to include them in the menu.

To skip the menu, pass a GLB path:

```bash
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/moroccan_mini_city_v2.glb
```

The original maps are preserved; each run saves its selected GLB and source path
in its results folder. The two Moroccan cities use a Y-up to Z-up rotation with
no vertical offset. `MAP_POSE="x y z roll pitch yaw"` overrides the map placement.
The default facade and flight coordinates still target the original map:
calibrate `FACADE_X_MIN`, `FACADE_X_MAX`, `WALL_Y`, `STANDOFF_D`, altitude,
takeoff coordinates and `PX4_GZ_MODEL_POSE` for the chosen city's inspection target.
Selecting a city loads its geometry; it does not automatically plan a city-wide survey.

The script reuses the simulation image, builds only the ROS package, bootstraps PX4 if needed, opens
Gazebo, loads YOLO on CPU, records RGB/telemetry, and starts autonomous coverage
and confidence revisits. It waits for the last detection acknowledgement and the
planner queue, lands with AUTO.LAND, and verifies landed + disarmed before stopping
the simulated runtime and exporting the camera MP4. Ctrl+C and mission errors also
request landing; if landing cannot be confirmed, Gazebo/PX4 stay alive for recovery.
A 900-second mission timeout lands and exports partial data
and returns an error. Failed or static video exports are reported as failures.
The video is the drone's RGB camera view, not a recording of the Gazebo window.

Before starting Gazebo, the script caches a copy of the GLB with textures limited
to 4096 pixels (`TEXTURE_SIZE` overrides this). The visual mesh retains the
original vertices, normals, UVs and materials; textures already within the limit
are preserved byte-for-byte. Only the separate collision asset is simplified
with `gltfpack@1.3.0` (`COLLISION_MESH_RATIO=0.03`; legacy `MESH_RATIO` is accepted).
One identical coplanar ground node is removed from the prepared copy to prevent
z-fighting. The invisible fallback plane lies below the GLB ground. The original GLB is preserved; the generated
world references the cached asset in `rosbags/map_cache`. npm is required and
downloads gltfpack on first use. Dense geometry can still be slow. `HEADLESS=1`
runs the same sensor rendering without the Gazebo GUI. The server starts before
the GUI so a GUI startup failure does not prevent world creation.
It records once actual RGB messages arrive, then waits for PX4 position before
launching navigation (`STARTUP_TIMEOUT=600` seconds by default). On WSL it mounts
the D3D12 libraries when `/dev/dxg` is available to enable Mesa hardware rendering.
MAVROS uses the root node name `uas1` so private topics match `/uas1/...`.
Gazebo rendering logs and
tmux output are saved in the run directory on exit.

Each execution prints its own log directory and the final absolute video path:
`rosbags/full_inspection_<timestamp>_<pid>/analysis/camera_color_image_raw.mp4`.
`video_path.txt` contains the successful export path; `export.log` contains export
diagnostics. No video exists until a simulation has recorded camera frames.

Coverage geometry must match the GLB. Defaults target the surveyed front of the
central building in `new 1.glb` (front Y=11.728 m in Gazebo). The world rotates
Y-up into Z-up and places the ground at Z=0. For another map, survey its geometry
and update the world pose and mission parameters; free space is not inferred.
Use environment variables to configure the inspection zone, for example:

```bash
FACADE_X_MIN=-4.5 FACADE_X_MAX=4.5 WALL_Y=11.978 STANDOFF_D=2.5 \
ALT_MIN=2.0 ALT_MAX=5.5 TAKEOFF_X=0.0 TAKEOFF_Y=9.228 TAKEOFF_Z=2.0 \
MISSION_TIMEOUT=900 bash scripts/run_full_inspection.sh
```

Revisit filters in `src/uas_earthen_inspection/config/inspection_params.yaml`:
`confidence_threshold=0.50`, `max_bbox_area_ratio=0.85`, and a confidence band
of `[0.50, 1.0]`. Capture-time depth and TF must be available; no synthetic depth
fallback is used. Only primary coverage arrivals trigger detection, preventing
recursive revisits. Mission status and sparse RGB-D captures are recorded, along
with IMU, GPS, battery and extended landed state. `sensor_topics.log` records the
actual topic inventory and measured rates; `validation.json` checks the completed
bag, node errors and full MP4 decoding. This report does not prove detector accuracy.

RGB-D capture and inference both require a fresh armed/in-air state, active
coverage, at least 1 m above the measured local ground reference, synchronized
images and sufficient valid depth. Captured RGB/depth are paired by timestamp
with a bounded five-second wait, because DDS does not order separate topics. Black/white-clipped and flat frames are
rejected before inference. Rejected published frames receive an empty detection
acknowledgement so completion cannot hang. Thresholds are configurable in the
same inspection YAML. These checks do not prove that every rendering artifact
can be detected from pixels alone.

The RGB-D sensor runs at 10 simulated Hz to keep high-detail rendering from
starving PX4 lockstep / MAVROS heartbeats. On the tested 16 GiB WSL/Radeon 610M
system, use `HEADLESS=1 bash scripts/run_full_inspection.sh` for 4K quality; opening
the GUI duplicates the scene and substantially increases memory/GPU load.

The camera link has an explicit pose relative to `base_link`, matching TF;
a joint anchor alone does not place the camera link. The default spawn pose
clears the measured road surface at (0,0), and is forwarded through tmux.

Run `bash scripts/run_full_inspection.sh --help` for all settings. Stop an existing
`uas_obstacle` simulation with `bash scripts/simulation/stop_simulation.sh` before
starting a new run.

### 1. Build ROS2 Workspace
```bash
cd Autonomous-Drone-Inspection
docker compose --project-directory . -f docker/docker-compose.yml --profile sim build sim_stack
docker compose --project-directory . -f docker/docker-compose.yml --profile sim up -d --force-recreate sim_stack
docker exec -it uas_sim bash -lc '/home/uas/docker/bootstrap_px4.sh'
```

### 2. Build the ROS workspace
```bash
docker exec -it uas_sim bash -lc '/home/uas/scripts/build_workspace.sh'
```

### 3. Run the migrated flight and inspection stack
```bash
./docker/launch_obstacle_stack.sh --no-attach
```

For the complete navigation orchestration, use:
```bash
./run_autonomous_navigation.sh 8.0 0.5 1.5
```

### 4. Pre-compute CLIP knowledge-base embeddings
```bash
python scripts/build_clip_embeddings.py \
    --ontology knowledge_base/defect_ontology.json \
    --output models/embeddings/clip_kb_embeddings.pt
```

This command requires the AI/VLM dependencies and a real CLIP model. Do not use the generated fallback tensors for reported experiments. See [`docs/simulation_commands.md`](docs/simulation_commands.md) for the current environment limitations.

### 5. Launch the inspection pipeline independently
```bash
# Example: launching the currently runnable YOLO interface with revisit mode
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash && \
source /home/uas/ros2_ws/install/setup.bash && \
ros2 launch uas_earthen_inspection inspection_pipeline.launch.py \
detector_backend:=yolo flight_strategy:=revisit'
```

The `raw_vlm` and `rag_vlm` interface names are present, but real Qwen/CLIP inference requires the dedicated AI/VLM environment described in the integration guide.

### 6. Run the evaluation tooling
```bash
python scripts/run_6condition_sweep.py --mock --output-dir results/sweeps
python scripts/generate_table4_figure6.py --input-dir results/sweeps --output-dir results/
```

`--mock` is only a smoke test. The real six-condition scorer still needs the hand-labeled evaluation set and detector inference implementation.

---

## 🎬 Flight Artifacts & Resource Lifecycle

Every run records an explicit curated topic list (`/clock`, camera RGB/depth,
MAVROS telemetry, planner topics) — never `ros2 bag record -a`. After a
flight, export the deliverables:

```bash
# RGB first-person view (validated; fails loudly if frames are missing/static)
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; \
python3 /home/uas/scripts/analysis/analyze_rosbags.py --bag latest \
  --export-csv --export-video --video-topic /camera/color/image_raw'

# Depth sensor-view video (fast SQLite+CDR path, self-verifying)
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; \
python3 /home/uas/scripts/analysis/export_depth_video.py /home/uas/rosbags/<bag> --every 3'

# 3D world cloud from OctoMap -> PLY (CloudCompare/MeshLab/Open3D)
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; \
python3 /home/uas/scripts/analysis/octomap_to_ply.py /home/uas/rosbags/octomap_world.ply'

# Trajectory plot from exported CSVs
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; \
python3 /home/uas/scripts/analysis/plot_trajectory.py \
  /home/uas/rosbags/<bag>/analysis/local_position.csv \
  /home/uas/rosbags/<bag>/analysis/trajectory.png'
```

Stop a run cleanly between sessions (kills tmux, finalizes rosbag metadata,
removes every project-owned process — PX4/Gazebo/MAVROS/bridges/nav nodes —
without touching unrelated ROS commands):

```bash
scripts/simulation/stop_simulation.sh            # runtime only
scripts/simulation/stop_simulation.sh --down     # also `compose down`
```

`launch_obstacle_stack.sh` runs the same cleanup automatically before
starting. See [`docs/simulation_commands.md`](docs/simulation_commands.md)
for the full reference.

---

## Current Simulation Command Reference

The complete command reference for the validated PX4/Gazebo/MAVROS/camera setup is in [`docs/simulation_commands.md`](docs/simulation_commands.md). It covers:

- Container build, PX4 bootstrap, and ROS2 workspace build.
- GUI, headless, mono-camera, and RGB-D launches.
- Gazebo and canonical ROS camera diagnostics.
- Rosbag listing, CSV export, authoritative RGB MP4, depth sensor-view video,
  OctoMap-to-PLY world cloud, and trajectory plotting.
- Inspection pipeline launch for YOLO single-pass and revisit modes.
- YOLOv11 training and model placement.
- CLIP knowledge-base embedding generation.
- Navigation, health checks, clean shutdown, and orphan-process cleanup.

The teammate-facing architecture and integration contract for the Person 1 RAG-VLM work and the Person 2 YOLO work is documented in [`docs/person1_ai_vlm_yolo_integration.tex`](docs/person1_ai_vlm_yolo_integration.tex). The LaTeX file is an integration guide; model-dependent VLM commands must not be treated as runnable in the simulation image until the dedicated AI dependencies are installed.

---

## Important Status

The [25 October inspection audit](docs/validation/inspection_20261025.md) records the safety/lifecycle corrections, RTX 4060 verification, reproducible ROS tests, full-flight results, artifact paths, and the explicitly synthetic revisit test.

The [full-city early-landing audit](docs/validation/full_city_113358_audit.md) explains run `113358`, the difference between skipped and completed waypoints, the 16-building coverage plan, and the real-flight verification commands.

The migrated PX4/MAVROS flight path and canonical RGB camera export are validated in the mono-camera facade flight. Depth delivery is validated with `gz_x500_depth`; defect inference, dataset preparation, and six-condition metrics still require real model/data assets and research validation. Existing result files are generated examples, not measured experiments.

## License

Developed for Autonomous Earthen Heritage Inspection research. MIT License.
