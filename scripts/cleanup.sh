#!/usr/bin/env bash
set -euo pipefail

KEEP_RESULTS=false
if [[ "${1:-}" == "--keep-results" ]]; then
  KEEP_RESULTS=true
fi

echo "=== Cleanup Project 5 ==="
echo "Will be removed:"
echo "  - Docker-containers "
echo "  - Database data (volumes/)"
echo "  - Downloaded and processed files (data/raw/, data/processed/, except .gitkeep)"
echo "  - Saved ML models (models/*.joblib, models/*.pkl)"
if [[ "$KEEP_RESULTS" == "false" ]]; then
  echo "  - Classifier metrics (models/classifier_metrics.json)"
  echo "  - All benchmark results and graphs (results/)"
  echo "  - Python virtual environment (.venv/)"
else
  echo "  - results/, models/classifier_metrics.json та .venv/ Will be kept (--keep-results)"
fi

read -r -p "Continue? [y/N]: " confirm
if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
  echo "Cancelled."
  exit 0
fi

echo "1/5 Stopping and removing Docker containers..."
docker compose down -v --remove-orphans || true
if [[ -f docker-compose.nebula1.yml ]]; then
  docker compose -f docker-compose.nebula1.yml down -v --remove-orphans || true
fi

echo "2/5 Cleaning volumes/ "
# if [[ -d volumes ]]; then
#   sudo rm -rf volumes/*
# fi
if [[ -d volumes ]]; then
  docker run --rm -v "$(pwd)/volumes:/v" alpine sh -c 'rm -rf /v/* /v/.[!.]* /v/..?* 2>/dev/null || true'
fi

echo "3/5 Cleaning data/ and models/..."
find data/raw -mindepth 1 ! -name '.gitkeep' -exec rm -rf {} + 2>/dev/null || true
find data/processed -mindepth 1 ! -name '.gitkeep' -exec rm -rf {} + 2>/dev/null || true
rm -f models/*.joblib models/*.pkl

if [[ "$KEEP_RESULTS" == "false" ]]; then
  echo "4/5 Cleaning results/ and models/classifier_metrics.json..."
  rm -f models/classifier_metrics.json
  find results -mindepth 1 ! -name '.gitkeep' -exec rm -rf {} + 2>/dev/null || true

  echo "5/5 Removing .venv/..."
  rm -rf .venv
else
  echo "4/5 Skipping cleanup of results/ and models/classifier_metrics.json (--keep-results)."
  echo "5/5 Skipping removal of .venv/ (--keep-results)."
fi

echo "Done! Project cleaned."