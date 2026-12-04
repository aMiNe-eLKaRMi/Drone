#!/usr/bin/env bash
# Source before environment selection. Campaign children inherit UAS_SIM_SPEED.
parse_simulation_arguments() {
  local arg requested=1 seen=0
  if [[ ${UAS_SORTIE_CHILD:-0} == 1 ]]; then requested=${UAS_SIM_SPEED:-1}; fi
  ENVIRONMENT_ARGS=()
  for arg in "$@"; do
    case "$arg" in
      SPEED=*)
        (( seen == 0 )) || { echo 'SPEED ne peut être indiqué qu’une fois.' >&2; return 1; }
        requested=${arg#SPEED=}; seen=1 ;;
      *=*|--*) echo "Argument inconnu : $arg (option attendue : SPEED=n)." >&2; return 1 ;;
      *) ENVIRONMENT_ARGS+=("$arg") ;;
    esac
  done
  UAS_SIM_SPEED=$(python3 - "$requested" <<'PY'
import math,re,sys
from decimal import Decimal
value=sys.argv[1]
try:
    number=float(value)
    if not re.fullmatch(r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)',value) or not math.isfinite(number) or number<=0:
        raise ValueError
except ValueError:
    raise SystemExit(f'SPEED invalide : {value!r}. Un nombre positif fini est requis (ex. SPEED=1.5).')
print(format(Decimal(value),'f'))
PY
) || return 1
  (( ${#ENVIRONMENT_ARGS[@]} <= 1 )) || { echo 'Un seul chemin GLB est accepté.' >&2; return 1; }
  export UAS_SIM_SPEED
  # v1.15 uses this for communication timeout scaling; Gazebo owns sim time.
  export PX4_SIM_SPEED_FACTOR=$UAS_SIM_SPEED
  echo "[SIM] Facteur demandé : ×$UAS_SIM_SPEED (secondes simulées / seconde réelle)"
}
