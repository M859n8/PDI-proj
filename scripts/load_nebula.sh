#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-full}"
CLEAN="${2:-}"

if [[ "$MODE" == "sample" ]]; then
  SPACE="cti_test"
  DATA_DIR="$(pwd)/data/processed/nebula_sample"
  CONFIG_FILE="$(pwd)/scripts/nebula_import_sample.yaml"
else
  SPACE="cti_graph"
  DATA_DIR="$(pwd)/data/processed/nebula_ready"
  CONFIG_FILE="$(pwd)/scripts/nebula_import.yaml"
fi

echo "=== Preparing headerless CSV files for NebulaGraph ==="
python3 src/05_prepare_nebula_csv.py

echo "=== [0/4] Starting NebulaGraph containers if not running ==="
docker compose up -d nebula-metad0 nebula-storaged0 nebula-storaged1 nebula-storaged2 nebula-graphd

echo "Waiting for nebula-graphd (port 9669) to become ready..."
for i in $(seq 1 30); do
  if docker run --rm --network pdi-proj_cti-net \
    vesoft/nebula-console:v3.8.0 \
    -addr nebula-graphd -port 9669 -u root -p nebula \
    -e "SHOW HOSTS;" >/dev/null 2>&1; then
    echo "NebulaGraph is ready."
    break
  fi
  sleep 2
done

echo "=== [1/4] Registering storage nodes in the NebulaGraph cluster ==="
docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula \
  -e 'ADD HOSTS "nebula-storaged0":9779, "nebula-storaged1":9779, "nebula-storaged2":9779;' || true

sleep 5

if [[ "$MODE" == "sample" || "$CLEAN" == "--clean" ]]; then
  echo "=== Dropping existing space (${SPACE}) ==="
  docker run --rm -i --network pdi-proj_cti-net \
    vesoft/nebula-console:v3.8.0 \
    -addr nebula-graphd -port 9669 -u root -p nebula \
    -e "DROP SPACE IF EXISTS ${SPACE};"
  sleep 5
fi

echo "=== [2/4] Creating space (${SPACE}) ==="
docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula \
  -e "CREATE SPACE IF NOT EXISTS ${SPACE} (partition_num=12, replica_factor=1, vid_type=FIXED_STRING(256));"

echo "Waiting 15 seconds for space synchronization..."
sleep 15

echo "=== [3/4] Creating 8 TAGs and 7 EDGE types in ${SPACE} ==="
docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula << NGQL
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

echo "Waiting 20 seconds for schema synchronization across storage nodes..."
sleep 20

echo "=== [4/4] Creating tag indexes in ${SPACE} ==="
docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula << NGQL
USE ${SPACE};
CREATE TAG INDEX IF NOT EXISTS idx_product_name ON Product(name(64));
CREATE TAG INDEX IF NOT EXISTS idx_vendor ON Vendor();
CREATE TAG INDEX IF NOT EXISTS idx_cve_kev ON CVE(is_kev);
NGQL

echo "=== Running bulk data import (${MODE} -> ${SPACE}) ==="
START_NEBULA=$(date +%s.%N)
docker run --rm --network pdi-proj_cti-net \
  -v "${CONFIG_FILE}:/config.yaml" \
  -v "${DATA_DIR}:/data" \
  vesoft/nebula-importer:v3.4.0 \
  --config /config.yaml
END_NEBULA=$(date +%s.%N)

NEBULA_TIME=$(python3 -c "print(round($END_NEBULA - $START_NEBULA, 3))")
echo ""
echo "=== NEBULAGRAPH BULK IMPORT RESULTS (${SPACE}) ==="
echo "Import time: ${NEBULA_TIME} s"

sleep 5
STATS_OUT=$(docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula \
  -e "USE ${SPACE}; SHOW STATS;")
echo "${STATS_OUT}"

if [[ "$MODE" == "sample" ]]; then
  echo "=== Automatically dropping test space (${SPACE}) ==="
  docker run --rm -i --network pdi-proj_cti-net \
    vesoft/nebula-console:v3.8.0 \
    -addr nebula-graphd -port 9669 -u root -p nebula \
    -e "DROP SPACE IF EXISTS ${SPACE};"
fi

# --- Append bulk import stats to results/loading_stats.csv (full mode only) ---
if [[ "$MODE" == "full" ]]; then
  mkdir -p results
  STATS_CSV="results/loading_stats.csv"
  if [ ! -f "$STATS_CSV" ]; then
    echo "db,model,method,vertices,edges,time_sec,disk_mb,timestamp" > "$STATS_CSV"
  fi

  TS=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
  VERTICES=$(echo "${STATS_OUT}" | awk -F'|' '/"vertices"/ {gsub(/[[:space:]]/,"",$4); print $4}' || true)
  EDGES=$(echo "${STATS_OUT}" | awk -F'|' '/"edges"/ {gsub(/[[:space:]]/,"",$4); print $4}' || true)
  SPACE_ID=$(docker run --rm -i --network pdi-proj_cti-net \
    vesoft/nebula-console:v3.8.0 \
    -addr nebula-graphd -port 9669 -u root -p nebula \
    -e "DESCRIBE SPACE ${SPACE};" 2>/dev/null | awk -F'|' 'NR==4 {gsub(/[[:space:]]/,"",$2); print $2}' || true)

  if [[ -n "$SPACE_ID" && "$SPACE_ID" =~ ^[0-9]+$ ]]; then
    DISK_MB=$(sudo du -sm volumes/nebula/storaged*/nebula/"${SPACE_ID}" 2>/dev/null | awk '{sum+=$1} END {print sum+0}' || true)
  else
    DISK_MB=$(sudo du -sm volumes/nebula/storaged*/nebula 2>/dev/null | awk '{sum+=$1} END {print sum+0}' || true)
  fi
  echo "nebula,edge,bulk,${VERTICES:-0},${EDGES:-0},${NEBULA_TIME},${DISK_MB:-0},${TS}" >> "$STATS_CSV"
  echo "Saved NebulaGraph bulk import stats to ${STATS_CSV}"
fi