#!/bin/bash
# A response time measured while another program uses this PC says nothing about the API.
# Waits for a quiet processor, then lets the test run: the thresholds do not change.
# Usage: wait_for_idle_cpu.sh [maximum use in %] [maximum wait in seconds]
set -uo pipefail
limit=${1:-20} deadline=$((SECONDS + ${2:-600})) quiet=0

cpu_use() { # Docker runs in WSL, which does not see the programs of Windows
  local windows=/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe use=
  [[ -x $windows ]] && use=$(timeout 20 "$windows" -NoProfile -Command \
    "[int](Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation -Filter \"Name='_Total'\").PercentProcessorUtility" \
    2> /dev/null | tr -dc '0-9')
  [[ -n $use ]] || use=$(vmstat 2 2 | awk 'END {print 100 - $15}')
  echo "$use"
}

while ((SECONDS < deadline)); do
  use=$(cpu_use)
  echo "Processor use: $use %"
  if ((use <= limit)); then ((++quiet >= 3)) && exit 0; else quiet=0; fi
  sleep 3
done
echo "::warning::The processor is still busy: response times may be higher than usual"
