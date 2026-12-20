#!/bin/bash
# Where is the validated model on GitHub? It is sent once, then found again by SHA-256.
#   find   <model.onnx>                    prints run=... and artifact=..., or nothing
#   record <model.onnx> <run> <artifact>   remembers a successful upload
#   fetch  <package>                       completes a package and checks its model
set -euo pipefail
index=${MODEL_INDEX:-$HOME/.local/share/residia-mlops/handoff/exports/artifacts.txt}
repository=${GITHUB_REPOSITORY:-aMiNe-eLKaRMi/Drone}

case $1 in
  find)
    [[ -f $index ]] || exit 0
    digest=$(sha256sum "$2" | cut -d' ' -f1)
    while read -r known run artifact; do
      [[ $known == "$digest" ]] || continue
      # Artifacts expire after 90 days or can be deleted: ask GitHub.
      found=$(gh api "repos/$repository/actions/runs/$run/artifacts?name=$artifact" \
        --jq '[.artifacts[] | select(.expired | not)] | length') || continue
      if [[ $found -gt 0 ]]; then
        printf 'run=%s\nartifact=%s\n' "$run" "$artifact"
        exit 0
      fi
    done < "$index"
    ;;
  record)
    mkdir -p "$(dirname "$index")"
    echo "$(sha256sum "$2" | cut -d' ' -f1) $3 $4" >> "$index"
    ;;
  fetch)
    package=$2
    if [[ ! -f $package/model/model.onnx ]]; then # older packages contain their model
      run=$(sed -n 's/^run=//p' "$package/model_source.txt")
      artifact=$(sed -n 's/^artifact=//p' "$package/model_source.txt")
      for attempt in 1 2 3; do
        folder=$(mktemp -d)
        gh run download "$run" -R "$repository" -n "$artifact" -D "$folder" && break
        [[ $attempt -lt 3 ]] || exit 1
        sleep 10
      done
      mv "$folder/model.onnx" "$package/model/"
    fi
    expected=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["onnx_sha256"])' \
      "$package/model/model_info.json")
    echo "$expected  $package/model/model.onnx" | sha256sum -c
    ;;
  *) sed -n '3,5p' "$0" >&2 && exit 2 ;;
esac
