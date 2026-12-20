#!/bin/bash
# Unit tests and coverage of the CI/CD/CT/CM code. Usage: test_mlops.sh [python]
set -euo pipefail
python=${1:-python}
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
mkdir -p coverage-reports
export COVERAGE_FILE=$PWD/coverage-reports/.coverage
rm -f "$COVERAGE_FILE"*
for folder in mlops monitoring performance; do
  "$python" -m pytest -q --rootdir "$folder" -c "$folder/pyproject.toml" "$folder" \
    --cov="$folder" --cov-append --cov-report= --junitxml="coverage-reports/$folder-tests.xml"
done
"$python" -m coverage xml -q -o coverage-reports/mlops.xml
"$python" -m coverage report --omit '*/test_*.py,*/tests/*'
