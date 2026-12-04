#!/usr/bin/env bash

# Saada's Gazebo NavSat is the stable SITL height reference. PX4's firmware
# default barometric reference drifted against Gazebo truth in archived runs.
configure_saada_px4_profile() {
  export SAADA_HEIGHT_REFERENCE="${SAADA_HEIGHT_REFERENCE:-gps}"
  case "$SAADA_HEIGHT_REFERENCE" in
    firmware_default|barometric|gps) ;;
    *) echo 'Invalid SAADA_HEIGHT_REFERENCE' >&2; return 1 ;;
  esac
  if [[ -n ${SAADA_BARO_NOISE:-} && $SAADA_HEIGHT_REFERENCE != barometric ]]; then
    echo 'SAADA_BARO_NOISE requires SAADA_HEIGHT_REFERENCE=barometric' >&2
    return 1
  fi
}

# Arguments of prepare_px4_startup.py for the selected height reference, one
# per line. firmware_default leaves EKF2_HGT_REF untouched (PX4 default);
# gps -> 1, barometric -> 0. Used by run_full_inspection.sh and its tests.
saada_px4_startup_args() {
  printf '%s\n' --sim-bat-drain-s "${SAADA_SIM_BAT_DRAIN_S:-1200}" --sim-bat-min-pct "${SAADA_SIM_BAT_MIN_PCT:-0}"
  if [[ $SAADA_HEIGHT_REFERENCE != firmware_default || -n ${SAADA_BARO_NOISE:-} ]]; then
    local height_reference=0
    [[ $SAADA_HEIGHT_REFERENCE != gps ]] || height_reference=1
    printf '%s\n' --height-reference "$height_reference"
  fi
  [[ -z ${SAADA_BARO_NOISE:-} ]] || printf '%s\n' --baro-noise "$SAADA_BARO_NOISE"
}
