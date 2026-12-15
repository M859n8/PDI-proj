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

echo "=== Підготовка CSV без заголовків для NebulaGraph ==="
python3 src/05_prepare_nebula_csv.py

echo "=== [1/4] Реєстрація storage-вузлів у кластері NebulaGraph ==="
docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula \
  -e 'ADD HOSTS "nebula-storaged0":9779, "nebula-storaged1":9779, "nebula-storaged2":9779;' || true

sleep 5

if [[ "$MODE" == "sample" || "$CLEAN" == "--clean" ]]; then
  echo "=== Очищення попереднього простору (${SPACE}) ==="
  docker run --rm -i --network pdi-proj_cti-net \
    vesoft/nebula-console:v3.8.0 \
    -addr nebula-graphd -port 9669 -u root -p nebula \
    -e "DROP SPACE IF EXISTS ${SPACE};"
  sleep 5
fi

echo "=== [2/4] Створення простору (${SPACE}) ==="
docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula \
  -e "CREATE SPACE IF NOT EXISTS ${SPACE} (partition_num=12, replica_factor=1, vid_type=FIXED_STRING(256));"

echo "Очікування 15 секунд для синхронізації простору..."
sleep 15

echo "=== [3/4] Створення 8 тегів (TAG) та 7 ребер (EDGE) у ${SPACE} ==="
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

echo "Очікування 12 секунд для синхронізації схеми..."
sleep 12

echo "=== [4/4] Створення індексів у ${SPACE} ==="
docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula << NGQL
USE ${SPACE};
CREATE TAG INDEX IF NOT EXISTS idx_product_name ON Product(name(64));
CREATE TAG INDEX IF NOT EXISTS idx_vendor ON Vendor();
CREATE TAG INDEX IF NOT EXISTS idx_cve_kev ON CVE(is_kev);
NGQL

echo "=== Запуск масового імпорту даних (${MODE} -> ${SPACE}) ==="
START_NEBULA=$(date +%s.%N)
docker run --rm --network pdi-proj_cti-net \
  -v "${CONFIG_FILE}:/config.yaml" \
  -v "${DATA_DIR}:/data" \
  vesoft/nebula-importer:v3.4.0 \
  --config /config.yaml
END_NEBULA=$(date +%s.%N)

NEBULA_TIME=$(python3 -c "print(round($END_NEBULA - $START_NEBULA, 3))")
echo ""
echo "=== РЕЗУЛЬТАТИ NEBULAGRAPH BULK IMPORT (${SPACE}) ==="
echo "Час імпорту: ${NEBULA_TIME} с"

sleep 5
docker run --rm -i --network pdi-proj_cti-net \
  vesoft/nebula-console:v3.8.0 \
  -addr nebula-graphd -port 9669 -u root -p nebula \
  -e "USE ${SPACE}; SHOW STATS;"

if [[ "$MODE" == "sample" ]]; then
  echo "=== Автоматичне видалення тестового простору (${SPACE}) ==="
  docker run --rm -i --network pdi-proj_cti-net \
    vesoft/nebula-console:v3.8.0 \
    -addr nebula-graphd -port 9669 -u root -p nebula \
    -e "DROP SPACE IF EXISTS ${SPACE};"
fi
