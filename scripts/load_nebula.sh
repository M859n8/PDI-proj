#!/usr/bin/env bash
set -euo pipefail

TMP_LOG=$(mktemp)
trap 'rm -f "$TMP_LOG"' EXIT

run_quiet() {
  if ! "$@" >"$TMP_LOG" 2>&1; then
    echo "ERROR: command failed: $*" >&2
    cat "$TMP_LOG" >&2
    exit 1
  fi
}

CLEAN="${1:-}"

if [[ -n "$CLEAN" && "$CLEAN" != "--clean" ]]; then
  echo "Usage: $0 [--clean]" >&2
  exit 2
fi

SPACE="cti_graph"
DATA_DIR="$(pwd)/data/processed/nebula_ready"
CONFIG_FILE="$(pwd)/scripts/nebula_import.yaml"

if [[ ! -d data/processed/nebula_ready ]]; then
  echo "=== Preparing headerless CSV files for NebulaGraph ==="
  python3 src/etl/05_prepare_nebula_csv.py
fi

echo "=== [0/4] Starting NebulaGraph containers if not running ==="
run_quiet docker compose up -d nebula-metad0 nebula-storaged0 nebula-storaged1 nebula-storaged2 nebula-graphd

echo "Waiting for nebula-graphd (port 9669) to become ready..."
READY=false
for i in $(seq 1 30); do
  if docker run --rm --network pdi-proj_cti-net \
    vesoft/nebula-console:v3.8.0 \
    -addr nebula-graphd -port 9669 -u root -p nebula \
    -e "SHOW HOSTS;" >/dev/null 2>&1; then
    echo "NebulaGraph is ready."
    READY=true
    break
  fi
  sleep 2
done
if [[ "$READY" != "true" ]]; then
  echo "ERROR: nebula-graphd did not become ready in time." >&2
  exit 1
fi

echo "=== [1/4] Registering storage nodes in the NebulaGraph cluster ==="
docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula \
  -e 'ADD HOSTS "nebula-storaged0":9779, "nebula-storaged1":9779, "nebula-storaged2":9779;' >/dev/null 2>&1 || true

sleep 5

if [[ "$CLEAN" == "--clean" ]]; then
  echo "=== Dropping existing space (${SPACE}) ==="
  run_quiet docker run --rm -i --network pdi-proj_cti-net \
    vesoft/nebula-console:v3.8.0 \
    -addr nebula-graphd -port 9669 -u root -p nebula \
    -e "DROP SPACE IF EXISTS ${SPACE};"
  sleep 5
fi

echo "=== [2/4] Creating space (${SPACE}) ==="
run_quiet docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula \
  -e "CREATE SPACE IF NOT EXISTS ${SPACE} (partition_num=12, replica_factor=1, vid_type=FIXED_STRING(256));"

echo "Waiting 15 seconds for space synchronization..."
sleep 15

echo "=== [3/4] Creating 8 TAGs and 7 EDGE types in ${SPACE} ==="
if ! docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula >"$TMP_LOG" 2>&1 << NGQL
USE ${SPACE};
CREATE TAG IF NOT EXISTS CVE (cvss_score double, is_kev bool, published string, description string);
CREATE TAG IF NOT EXISTS CWE (name string);
CREATE TAG IF NOT EXISTS CAPEC (name string, severity string);
CREATE TAG IF NOT EXISTS Technique (name string, tactics string);
CREATE TAG IF NOT EXISTS group (name string);
CREATE TAG IF NOT EXISTS Software (name string, type string);
CREATE TAG IF NOT EXISTS Vendor ();
CREATE TAG IF NOT EXISTS Product (name string, vendor string);

CREATE EDGE IF NOT EXISTS HAS_WEAKNESS (source string, confidence double, validated bool);
CREATE EDGE IF NOT EXISTS AFFECTS ();
CREATE EDGE IF NOT EXISTS MADE_BY ();
CREATE EDGE IF NOT EXISTS CHILD_OF ();
CREATE EDGE IF NOT EXISTS EXPLOITED_BY ();
CREATE EDGE IF NOT EXISTS MAPS_TO ();
CREATE EDGE IF NOT EXISTS USES ();
NGQL
then
  echo "ERROR: failed to create schema in ${SPACE}" >&2
  cat "$TMP_LOG" >&2
  exit 1
fi

echo "Waiting 20 seconds for schema synchronization across storage nodes..."
sleep 20

echo "=== [4/4] Creating tag indexes in ${SPACE} ==="
if ! docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula >"$TMP_LOG" 2>&1 << NGQL
USE ${SPACE};
CREATE TAG INDEX IF NOT EXISTS idx_product_name ON Product(name(64));
CREATE TAG INDEX IF NOT EXISTS idx_vendor ON Vendor();
CREATE TAG INDEX IF NOT EXISTS idx_cve_kev ON CVE(is_kev);
NGQL
then
  echo "ERROR: failed to create tag indexes in ${SPACE}" >&2
  cat "$TMP_LOG" >&2
  exit 1
fi

echo "=== Running full bulk data import (${SPACE}) ==="
START_NEBULA=$(date +%s.%N)
run_quiet docker run --rm --network pdi-proj_cti-net \
  -v "${CONFIG_FILE}:/config.yaml" \
  -v "${DATA_DIR}:/data" \
  vesoft/nebula-importer:v3.4.0 \
  --config /config.yaml
END_NEBULA=$(date +%s.%N)

NEBULA_TIME=$(python3 -c "print(round($END_NEBULA - $START_NEBULA, 3))")

sleep 5
STATS_OUT=$(docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula \
  -e "USE ${SPACE}; SHOW STATS;" 2>/dev/null)

SPACE_ID=$(docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula \
  -e "DESCRIBE SPACE ${SPACE};" 2>/dev/null | awk -F'|' 'NR==4 {gsub(/[[:space:]]/,"",$2); print $2}' || true)

if [[ -n "$SPACE_ID" && "$SPACE_ID" =~ ^[0-9]+$ ]]; then
  DISK_MB=$(docker run --rm -v "$(pwd)/volumes:/v:ro" alpine sh -c "du -sm /v/nebula/storaged*/nebula/${SPACE_ID} 2>/dev/null | awk '{sum+=\$1} END {print sum+0}'" 2>/dev/null || echo "0")
else
  DISK_MB=$(docker run --rm -v "$(pwd)/volumes:/v:ro" alpine sh -c "du -sm /v/nebula/storaged*/nebula 2>/dev/null | awk '{sum+=\$1} END {print sum+0}'" 2>/dev/null || echo "0")
fi

echo ""
echo "=== NEBULAGRAPH BULK IMPORT RESULTS (${SPACE}) ==="
echo "Import time: ${NEBULA_TIME} s"
echo "Disk size:   ${DISK_MB} MB"
# echo "${STATS_OUT}"
echo "Loaded:      ${VERTICES:-0} vertices, ${EDGES:-0} edges"

# --- Append bulk import stats to results/loading_stats.csv ---
mkdir -p results
STATS_CSV="results/loading_stats.csv"
if [ ! -f "$STATS_CSV" ]; then
  echo "db,model,method,vertices,edges,time_sec,disk_mb,timestamp" > "$STATS_CSV"
fi

TS=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
VERTICES=$(echo "${STATS_OUT}" | awk -F'|' '/"vertices"/ {gsub(/[[:space:]]/,"",$4); print $4}' || true)
EDGES=$(echo "${STATS_OUT}" | awk -F'|' '/"edges"/ {gsub(/[[:space:]]/,"",$4); print $4}' || true)

echo "nebula,edge,bulk,${VERTICES:-0},${EDGES:-0},${NEBULA_TIME},${DISK_MB:-0},${TS}" >> "$STATS_CSV"
echo "Saved NebulaGraph bulk import stats to ${STATS_CSV}"