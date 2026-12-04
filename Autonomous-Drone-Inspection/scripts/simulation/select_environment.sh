#!/usr/bin/env bash
# Sourced by run_full_inspection.sh; sets MAP and optional map placement.
select_inspection_environment() {
  local requested saad
  saad="$ROOT/gazebo_simulation/worlds/environments/residence_saada.glb"
  if (( $# > 1 )); then
    echo 'Un seul chemin GLB est accepté.' >&2
    return 1
  fi
  if (( $# == 1 )); then
    requested=$(realpath -e -- "$1") || { echo "Carte introuvable : $1" >&2; return 1; }
    saad=$(realpath -e -- "$saad") || { echo "Carte Saada introuvable : $saad" >&2; return 1; }
    if [[ $requested != "$saad" ]]; then
      echo "Seule Résidence Saada est sélectionnable : $saad" >&2
      return 1
    fi
    MAP=$saad
  else
    if [[ ! -s $saad ]]; then
      echo "Carte Résidence Saada introuvable ou vide : $saad" >&2
      return 1
    fi
    MAP=$(realpath -e -- "$saad")
  fi
  [[ -s $MAP ]] || { echo "Carte introuvable ou vide : $MAP" >&2; return 1; }
  printf 'Environnement sélectionné : %s\n' "$MAP"
}
