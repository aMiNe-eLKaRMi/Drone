# Saada navigation recovery investigation — 2026-11-08

## Status

The source-level frame diagnosis is reproducible, but the requested flight acceptance criteria are **not met**. Do not treat the current patch as flight-validated. The short-run retries ended before any capture; no normal campaign was started.

## Requested failing run: `full_inspection_20261108_145355_2321`

Evidence retained in the run directory. The only image is `inspection_frames/initial_0001_1.jpg` (79,332 bytes, SHA-256 `9fd505b074ce334b9cc63e50e9b7bc9b1f74d88aa5c50b154d937270ea4d70b3`); its JSON sidecar is also intact.

The first geofence recovery trigger is in `anomalies/inspection_report.json`: at wall time `1794149979.701`, WP_0003 was at odom `(-5.003981, -2.509885, 2.480200)`. Only the lower Z limit was violated: `2.493331 m`, by `0.013131 m`. Safe upper Z was `16.493331 m`; horizontal limits were not violated. Virtual ground floor was `2.453331 m`; the configured safe floor was higher than the physical position at that instant.

At trigger, the mission target was odom `(-4.789052, -1.604694, 2.943331)` while PX4 received map `(-4.690376, -1.408548, 3.283564)`. The adapter reported `frame_drift=(0.250389,-0.001986,-0.278844)`. At the 20.024 s timeout, physical odom was `(-4.438675,-2.135310,2.654425)` and recovery target was `(-5.003981,-2.509885,3.043331)`. The physical target error was about `0.78 m`; PX4's logged local target error was much smaller. The adapter's translation correction was bounded and lagged the changing paired-frame discrepancy, so the PX4 setpoint no longer represented the same physical displacement as the recovery target. The logs show a single `path_follower` setpoint owner; there is no evidence of a second conflicting publisher. The demonstrated defect is frame conversion/compensation, not duplicate publishers.

The route planner reported 24/24 valid routes and 408 collision volumes. The recovery was a vertical escape from the low-Z boundary. Static planning therefore accepted the planned segment; the run's final 5.7368 m H error followed the failed recovery/return and is not evidence that the original planned route intersected a static collision volume.

## Coverage and image verdict

The run summary has 1 photographed valid-to-YOLO frame, but coverage evidence validation is stricter: the exposure was `0.349 m` from its validated waypoint, beyond the `0.300 m` evidence tolerance. YOLO validity means the image can be inferred on; it does not mark the requested coverage key as acquired. Its key consequently remained unresolved after that failed waypoint. For the run's reported accounting, `acquired 0 + remaining 1627 + unresolved 1 = 1628`; there is no double count. The original JPEG and sidecar are preserved.

The checkpoint now records this evidence rejection and an older rejected exposure (`0.786 m`). It also records seven historical acquisitions as unverified because the source run directories are missing; these are kept as historical evidence and are not counted as currently revalidated `completed` keys. Do not delete or rewrite these records to make the counters look complete.

## Changes made and observed behavior

- `scripts/navigation/navigation_frames.py`: airborne/recovery setpoints use paired current physical/PX4 poses with locked frame yaw; takeoff compensation now remains frozen until the launch gate confirms a settled pose. This last condition was added after logs showed the previous altitude-based adaptation slewing a fixed takeoff target while `taking_off` was still true.
- `scripts/navigation/safety/ros_guard.py`: live obstacle point-cloud filtering uses the configured flight floor, and logs accepted/excluded voxel counts. Static collision checks remain active.
- `tests/navigation/test_navigation_frames.py`, `tests/navigation/test_takeoff_frame_lock.py`: regression tests for stale correction, recovery displacement, and takeoff frame behavior.

The first test attempt `full_inspection_20261108_155634_21881` timed out during takeoff and landed on H within `0.145 m`, without captures. After freezing compensation during takeoff, `full_inspection_20261108_160231_24700` passed the takeoff gate and reached `INITIAL_INSPECTION`, but failed at `1794153925.998` with `Current position conflicts with updated obstacle clearance`; it made zero captures and landed `2.334 m` from H. Its logs show odom/PX4 translation changing by over a metre during the first waypoint, then a large physical velocity while the live obstacle map changed. This demonstrates that the paired-live transform branch is not safe as currently implemented. The patch is not accepted as a fix yet; further frame/time synchronization diagnosis is required before another flight.

Run `145355` itself had one setpoint source at 12.15 Hz average while OFFBOARD, with a 2.10 s largest setpoint gap coinciding with a period outside OFFBOARD; camera, IMU, PX4 pose and truth pose timestamps had no backwards steps. This supports that the primary failure is not simply insufficient command cadence.

## Missing requested evidence and incomplete acceptance

`rosbags/full_inspection_20261107_164132_2169/` is absent from this checkout. The campaign revalidator explicitly reports that historical run as missing, so its number of reached/photographed points and capture resumability cannot be verified here. Its absence also means the seven historical acquisition claims cannot currently be revalidated. Preserve the campaign checkpoint and existing images; restore that run directory if its exact capture count and next-run reprise must be audited.

The requested reproduction of the failing segment, a multi-capture return-to-H run under 0.5 m, and automatic start of sortie 2 are **not verified**. The normal campaign was intentionally not started after the short acceptance run failed. Docker did run the short tests; Docker was not the blocker. `git diff --check` passed. Existing user modifications were preserved.
