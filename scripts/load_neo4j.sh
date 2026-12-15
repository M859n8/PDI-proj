#!/usr/bin/env bash
set -euo pipefail

mkdir -p scripts
python3 src/04_prepare_neo4j_headers.py

echo "=== Зупинка та очищення контейнерів Neo4j перед offline bulk-імпортом ==="
docker compose stop neo4j-edge neo4j-reified || true
docker compose run --rm --entrypoint "" neo4j-edge rm -rf /data/databases/neo4j /data/transactions/neo4j
docker compose run --rm --entrypoint "" neo4j-reified rm -rf /data/databases/neo4j /data/transactions/neo4j

echo "=== [1/2] Bulk Import у Neo4j (Модель 1: Edge Properties) ==="
START_EDGE=$(date +%s.%N)
docker compose run --rm --entrypoint "" neo4j-edge neo4j-admin database import full neo4j \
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

echo "=== [2/2] Bulk Import у Neo4j (Модель 2: Reified Statements) ==="
START_REIF=$(date +%s.%N)
docker compose run --rm --entrypoint "" neo4j-reified neo4j-admin database import full neo4j \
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

echo "=== Запуск серверів Neo4j ==="
docker compose up -d neo4j-edge neo4j-reified

echo ""
echo "=== РЕЗУЛЬТАТИ NEO4J BULK IMPORT ==="
echo "Час імпорту (Edge Properties):   ${EDGE_TIME} с"
echo "Час імпорту (Reified Statements): ${REIF_TIME} с"
echo "Розмір на диску (Edge Properties):   $(sudo du -sh volumes/neo4j_edge/data/databases/neo4j | cut -f1)"
echo "Розмір на диску (Reified Statements): $(sudo du -sh volumes/neo4j_reified/data/databases/neo4j | cut -f1)"