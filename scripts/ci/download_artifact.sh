#!/bin/bash
# Usage: download_artifact.sh <artifact of this run> <folder>
# Retries: the connection of this machine to GitHub is sometimes cut.
set -euo pipefail
name=$1 folder=$2
mkdir -p "$folder"
for attempt in 1 2 3 4 5; do
  partial=$(mktemp -d)
  if timeout 60 gh run download "$GITHUB_RUN_ID" -R "$GITHUB_REPOSITORY" -n "$name" -D "$partial"; then
    cp -r "$partial"/. "$folder"/
    rm -r "$partial"
    exit 0
  fi
  rm -r "$partial"
  echo "Attempt $attempt failed for $name" >&2
  sleep $((attempt * 5))
done
echo "::error::Artifact $name could not be downloaded"
exit 1
