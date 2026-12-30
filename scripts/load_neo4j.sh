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

mkdir -p scripts
if [[ ! -d data/processed/neo4j_ready ]]; then
  python3 src/etl/04_prepare_neo4j_headers.py
fi

echo "=== Stopping and cleaning Neo4j containers before offline bulk import ==="
docker compose stop neo4j-edge neo4j-reified >/dev/null 2>&1 || true
run_quiet docker compose run --rm --entrypoint "" neo4j-edge rm -rf /data/databases/neo4j /data/transactions/neo4j
run_quiet docker compose run --rm --entrypoint "" neo4j-reified rm -rf /data/databases/neo4j /data/transactions/neo4j

echo "=== [1/2] Bulk import into Neo4j (Model 1: Edge Properties) ==="
START_EDGE=$(date +%s.%N)
run_quiet docker compose run --rm --entrypoint "" neo4j-edge neo4j-admin database import full neo4j \
  --overwrite-destination=true \
  --skip-bad-relationships=true \
  --nodes=CVE=/import/neo4j_ready/nodes/cve.csv \
  --nodes=CWE=/import/neo4j_ready/nodes/cwe.csv \
  --nodes=CAPEC=/import/neo4j_ready/nodes/capec.csv \
  --nodes=Technique=/import/neo4j_ready/nodes/technique.csv \
  --nodes=Group=/import/neo4j_ready/nodes/group.csv \
  --nodes=Software=/import/neo4j_ready/nodes/software.csv \
  --nodes=Vendor=/import/neo4j_ready/nodes/vendor.csv \
  --nodes=Product=/import/neo4j_ready/nodes/product.csv \
  --relationships=HAS_WEAKNESS=/import/neo4j_ready/edges/cve_has_cwe.csv \
  --relationships=AFFECTS=/import/neo4j_ready/edges/cve_affects_product.csv \
  --relationships=MADE_BY=/import/neo4j_ready/edges/product_made_by_vendor.csv \
  --relationships=CHILD_OF=/import/neo4j_ready/edges/cwe_child_of_cwe.csv \
  --relationships=EXPLOITED_BY=/import/neo4j_ready/edges/cwe_to_capec.csv \
  --relationships=MAPS_TO=/import/neo4j_ready/edges/capec_to_technique.csv \
  --relationships=USES=/import/neo4j_ready/edges/group_uses_technique.csv \
  --relationships=USES=/import/neo4j_ready/edges/software_uses_technique.csv
END_EDGE=$(date +%s.%N)
EDGE_TIME=$(python3 -c "print(round($END_EDGE - $START_EDGE, 3))")
echo "Done in ${EDGE_TIME} s"

echo "=== [2/2] Bulk import into Neo4j (Model 2: Reified Statements) ==="
START_REIF=$(date +%s.%N)
run_quiet docker compose run --rm --entrypoint "" neo4j-reified neo4j-admin database import full neo4j \
  --overwrite-destination=true \
  --skip-bad-relationships=true \
  --nodes=CVE=/import/neo4j_ready/nodes/cve.csv \
  --nodes=CWE=/import/neo4j_ready/nodes/cwe.csv \
  --nodes=CAPEC=/import/neo4j_ready/nodes/capec.csv \
  --nodes=Technique=/import/neo4j_ready/nodes/technique.csv \
  --nodes=Group=/import/neo4j_ready/nodes/group.csv \
  --nodes=Software=/import/neo4j_ready/nodes/software.csv \
  --nodes=Vendor=/import/neo4j_ready/nodes/vendor.csv \
  --nodes=Product=/import/neo4j_ready/nodes/product.csv \
  --nodes=Source=/import/neo4j_ready/nodes/source.csv \
  --nodes=Statement=/import/neo4j_ready/nodes/statement.csv \
  --relationships=SUBJECT=/import/neo4j_ready/edges/stmt_subject.csv \
  --relationships=OBJECT=/import/neo4j_ready/edges/stmt_object.csv \
  --relationships=SUPPORTED_BY=/import/neo4j_ready/edges/stmt_supported_by.csv \
  --relationships=AFFECTS=/import/neo4j_ready/edges/cve_affects_product.csv \
  --relationships=MADE_BY=/import/neo4j_ready/edges/product_made_by_vendor.csv \
  --relationships=CHILD_OF=/import/neo4j_ready/edges/cwe_child_of_cwe.csv \
  --relationships=EXPLOITED_BY=/import/neo4j_ready/edges/cwe_to_capec.csv \
  --relationships=MAPS_TO=/import/neo4j_ready/edges/capec_to_technique.csv \
  --relationships=USES=/import/neo4j_ready/edges/group_uses_technique.csv \
  --relationships=USES=/import/neo4j_ready/edges/software_uses_technique.csv
END_REIF=$(date +%s.%N)
REIF_TIME=$(python3 -c "print(round($END_REIF - $START_REIF, 3))")
echo "Done in ${REIF_TIME} s"

echo "=== Starting Neo4j servers ==="
run_quiet docker compose up -d neo4j-edge neo4j-reified

echo "=== Creating base property indexes in Neo4j (edge and reified) ==="
python3 - << 'PY'
import time
from neo4j import GraphDatabase

uris = [
    ("neo4j-edge", "bolt://127.0.0.1:7687"),
    ("neo4j-reified", "bolt://127.0.0.1:7688"),
]

indexes = [
    "CREATE INDEX idx_cve_id IF NOT EXISTS FOR (c:CVE) ON (c.cve_id)",
    "CREATE INDEX idx_cve_kev IF NOT EXISTS FOR (c:CVE) ON (c.is_kev)",
    "CREATE INDEX idx_cwe_id IF NOT EXISTS FOR (w:CWE) ON (w.cwe_id)",
    "CREATE INDEX idx_product_id IF NOT EXISTS FOR (p:Product) ON (p.product_id)",
    "CREATE INDEX idx_vendor_id IF NOT EXISTS FOR (v:Vendor) ON (v.vendor_id)",
    "CREATE INDEX idx_tech_id IF NOT EXISTS FOR (t:Technique) ON (t.tech_id)",
]

for name, uri in uris:
    driver = None
    for _ in range(30):
        try:
            candidate = GraphDatabase.driver(uri, auth=("neo4j", "password123"))
            candidate.verify_connectivity()
            driver = candidate
            break
        except Exception:
            time.sleep(2)

    if driver is None:
        raise RuntimeError(f"Failed to connect to {name} at {uri} after 60s")

    with driver.session() as s:
        for stmt in indexes:
            s.run(stmt).consume()
        if name == "neo4j-reified":
            s.run("CREATE INDEX idx_stmt_id IF NOT EXISTS FOR (st:Statement) ON (st.stmt_id)").consume()
    driver.close()
    print(f"Indexes ensured for {name}")
PY

EDGE_DISK_MB=$(docker run --rm -v "$(pwd)/volumes:/v:ro" alpine sh -c 'du -sm /v/neo4j_edge/data/databases/neo4j 2>/dev/null | cut -f1' 2>/dev/null || echo "0")
REIF_DISK_MB=$(docker run --rm -v "$(pwd)/volumes:/v:ro" alpine sh -c 'du -sm /v/neo4j_reified/data/databases/neo4j 2>/dev/null | cut -f1' 2>/dev/null || echo "0")

echo ""
echo "=== NEO4J BULK IMPORT RESULTS ==="
echo "Import time (Edge Properties):       ${EDGE_TIME} s"
echo "Import time (Reified Statements):    ${REIF_TIME} s"
echo "Database size (Edge Properties):     ${EDGE_DISK_MB} MB"
echo "Database size (Reified Statements):  ${REIF_DISK_MB} MB"

# --- Append bulk import stats to results/loading_stats.csv ---
mkdir -p results
STATS_CSV="results/loading_stats.csv"
if [ ! -f "$STATS_CSV" ]; then
  echo "db,model,method,vertices,edges,time_sec,disk_mb,timestamp" > "$STATS_CSV"
fi

TS=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

echo "neo4j,edge,bulk,649575,2200929,${EDGE_TIME},${EDGE_DISK_MB},${TS}" >> "$STATS_CSV"
echo "neo4j,reified,bulk,1112478,3589638,${REIF_TIME},${REIF_DISK_MB},${TS}" >> "$STATS_CSV"
echo "Saved Neo4j bulk import stats to ${STATS_CSV}"