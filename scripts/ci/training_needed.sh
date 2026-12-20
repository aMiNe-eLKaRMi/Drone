#!/bin/bash
# Print "true" when a push changes the model, the data or the training code.
# Usage: training_needed.sh <commit before> <commit after>
set -euo pipefail
before=$1 after=$2
if ! git cat-file -e "$before^{commit}" 2> /dev/null; then
  before=$(git merge-base origin/main "$after")
fi
if git diff --quiet "$before" "$after" -- mlops/training mlops/requirements-train.txt \
  ai_evaluation/blender Autonomous-Drone-Inspection/data/reference_defects; then
  echo false
else
  echo true
fi
