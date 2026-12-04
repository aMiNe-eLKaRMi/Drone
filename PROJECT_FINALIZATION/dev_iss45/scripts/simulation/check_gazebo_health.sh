#!/usr/bin/env bash
# Called between bounded camera probes; no ROS dependency.
set -euo pipefail
log=${1:-/tmp/gz_server.log}
pid_file=${2:-/tmp/uas_gz_server.pid}
startup_log=${3:-}
if [[ -n $startup_log && -f $startup_log ]] && \
   grep -Eiq 'syntax error|unexpected end of file|command not found' "$startup_log"; then
  echo 'Le script de démarrage PX4/Gazebo a échoué ; attente caméra interrompue.' >&2
  tail -30 "$startup_log" >&2
  exit 1
fi
if [[ -f $log ]]; then
  if grep -Eiq 'Segmentation fault|D3D12: Removing Device|terminate called|OGRE EXCEPTION|out of memory|Aborted' "$log"; then
    echo 'Gazebo a signalé une erreur fatale de rendu ou de mémoire.' >&2
    tail -40 "$log" >&2
    exit 1
  fi
fi
if [[ -f $pid_file ]]; then
  server_pid=''
  read -r server_pid < "$pid_file" || true
  if [[ ! $server_pid =~ ^[0-9]+$ ]] || ! kill -0 "$server_pid" 2>/dev/null; then
    echo 'Le serveur Gazebo est arrêté ; aucune image caméra ne peut arriver.' >&2
    [[ ! -f $log ]] || tail -40 "$log" >&2
    exit 1
  fi
fi
