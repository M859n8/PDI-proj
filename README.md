# Project 5: Graph Database Benchmark for a Large CTI Knowledge Graph

A benchmark and comparative study of graph databases and provenance data models for a large-scale **Cyber Threat Intelligence (CTI)** knowledge graph. The project integrates five public security datasets, enriches missing vulnerability-to-weakness links using a text classifier, and evaluates **Neo4j** (single-node Community Edition) against a distributed **NebulaGraph** cluster (3 storage nodes).

## Research Question

> Which graph database and modelling choices scale best for a large, provenance-aware CTI knowledge graph?

## System Overview
// МОЖЕ ВИДАЛИТИ ЦЮ ТАБЛИЧКУ ВЗАГАЛІ ? 


```text
MITRE ATT&CK (STIX) ─┐
CAPEC, CWE (XML)    ─┤                       ┌──► Neo4j (edge properties)
NVD CVEs (2002–2026)─┼──► ETL (Python) ─►CSV─┼──► Neo4j (reified statements)
CISA KEV (JSON)     ─┘        ▲              └──► NebulaGraph (3 storage nodes)
                              │                          ▲
               CWE classifier (TF-IDF + LogReg)          │
               (source="model", validated=false)  Benchmark Harness
                                                 (Q1–Q7, latency & throughput)
```

## Data Sources & Versions

All raw datasets are downloaded automatically by `src/etl/01_download_data.py` (large files and generated CSVs are excluded from Git via `.gitignore`). Exact versions and download timestamps are recorded in `data/raw/download_metadata.json`.

// АКТУАЛІЗУВАТИ АБО ВИДАЛИТИ ДАТУ СКАЧУВАНЯ 
**Downloaded:** `2026-12-02 13:54:06 UTC`

| Dataset | Format | Version / Scope | Release / Modified Date | Source |
| :--- | :--- | :--- | :--- | :--- |
| **NVD CVE Feeds** | JSON 2.0 (`.json.gz`) | `2.0` (`2002.json–2026.json`) | `2026-12-02T03:00:01Z` (latest feed) | https://nvd.nist.gov/vuln/data-feeds |
| **MITRE CWE** | XML (`.zip`) | `5.0` | `2026-10-28` | https://cwe.mitre.org/data/downloads.html |
| **MITRE CAPEC** | XML | `3.9` | `2023-01-24` | https://capec.mitre.org/data/downloads.html |
| **MITRE ATT&CK (Enterprise)** | STIX 2.1 JSON | `20.1` | `2026-11-05` | https://github.com/mitre-attack/attack-stix-data |
| **CISA KEV** | JSON | `2026.11.30` (`1,810` entries) | `2026-11-30` | https://www.cisa.gov/known-exploited-vulnerabilities-catalog |

## Graph Schema & Provenance Models

### Core CTI Graph (8 Node Types, 7 Edge Types)
// ЗРОБИТИ ГРАВ НОРМАЛЬНОЮ КАРТИНКОЮ 

// МОЖЕ ЗРОБИТИ ДВА ДЛЯ EDGE І REFIED STATEMENTS 


1. **Edge Properties** (implemented in both `neo4j-edge` and `nebula`):
   Provenance metadata (`source`, `confidence`, `validated`) is stored directly on the `HAS_WEAKNESS` edge between `CVE` and `CWE`.
   * Official NVD links: `source = "NVD"`, `confidence = 1.0`, `validated = true`.
   * ML-predicted links: `source = "model"`, numeric `confidence`, `validated = false`.

```text
(:Vendor) ◄──[:MADE_BY]── (:Product) ◄──[:AFFECTS]── (:CVE {cvss_score, is_kev, published, description})
                                                           │
                                                    [:HAS_WEAKNESS]  (Model 1: Edge Properties)
                                                           ▼
                                                        (:CWE) ──[:CHILD_OF]──► (:CWE)
                                                           │
                                                      [:MAPS_TO]
                                                           ▼
                                                       (:CAPEC)
                                                           │
                                                      [:MAPS_TO]
                                                           ▼
(:Group) ──[:USES]──► (:Technique) ◄──[:USES]── (:Software)
```

2. **Reified Statements** (implemented in `neo4j-reified`):
   Each `CVE → CWE` claim is modeled as an intermediate `:Statement` node linked to its source node, allowing multiple sources to support the same statement:

   ```text
   (:CVE) ◄──[:SUBJECT]── (:Statement {confidence, validated}) ──[:OBJECT]──► (:CWE)
                                          │
                                   [:SUPPORTED_BY]
                                          ▼
                               (:Source {source_id})
   ```

## Repository Structure

```text
.
├── docker-compose.yml              # Neo4j (edge + reified) & NebulaGraph (3 storage nodes)
├── docker-compose.nebula1.yml      # Isolated 1-node NebulaGraph cluster for scaling tests
├── requirements.txt                # Python dependencies
├── README.md
├── data/                           # Ignored in Git (raw/, processed/{nodes,edges,neo4j_ready,nebula_ready})
├── models/                         # Ignored in Git (trained CWE classifier)
├── results/                        # Collected benchmark CSVs and generated plots/
├── scripts/
│   ├── load_neo4j.sh               # Offline bulk import via neo4j-admin
│   ├── load_nebula.sh              # Cluster startup, schema creation & nebula-importer bulk load
│   ├── nebula_import.yaml          # nebula-importer v3.4.0 column mapping (v2 schema)
└── src/
    ├── queries.py                  # Shared Q1–Q7 workload (Cypher & nGQL)
    ├── etl/
    │   ├── 01_download_data.py           # Downloads all 5 public datasets & records versions
    │   ├── 02_train_cwe_classifier.py    # Trains Logistic Regression CWE classifier
    │   ├── 03_build_graph_csv.py         # Parses sources, predicts missing CWEs, writes base CSVs
    │   ├── 04_prepare_neo4j_headers.py   # Adds Neo4j import headers -> data/processed/neo4j_ready/
    │   ├── 05_prepare_nebula_csv.py      # Strips CSV headers -> data/processed/nebula_ready/
    │   └── run_etl.py                    # Runs steps 01 -> 05 sequentially
    ├── benchmarks/
    │   ├── run_bulk_3x.py                # Exp 1a: 3 clean bulk-import runs (Neo4j & NebulaGraph)
    │   ├── benchmark_incremental.py      # Exp 1b: Batched transactional insert logic
    │   ├── run_incremental_3x.py         # Exp 1b: Warm-up + 3 clean incremental-insert runs
    │   ├── benchmark.py                  # Exp 2 & 3: Query latency (p50/p99) & multi-client throughput
    │   ├── benchmark_scaling.py          # Exp 4a: NebulaGraph 3-node scaling (partitions & replicas)
    │   └── benchmark_scaling_1node.py    # Exp 4b: NebulaGraph 1-node scaling 
    └── utils/
        ├── verify_csv_chains.py    # Verifies CVE -> CWE -> CAPEC -> ATT&CK links in CSVs
        ├── sanity_check.py         # Verifies identical query results across all 3 DBs
        └── plot_results.py         # Generates plots and summary tables from results/*.csv
```

## Hardware & Software Environment

* **Host OS / Runtime:**  Windows 11 + WSL2 (Ubuntu) + Docker Desktop
* **CPU / RAM / Storage:**  4 cores, 16 GB RAM, 1TB SSD
* **Database Images:**
  * Neo4j Community Edition: `5.24.0-community` (`bolt://127.0.0.1:7687` for edge, `bolt://127.0.0.1:7688` for reified)
  * NebulaGraph: `v3.8.0` (`127.0.0.1:9669`, 3 storage nodes) + `vesoft/nebula-importer:v3.4.0`
* **Python & Clients:** Python `3.14` (`neo4j>=5.18.0`, `nebula3-python>=3.8.0`)

## Quick Start & Reproducing Experiments

### 1. Environment Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Data Download, ML Training & ETL

Runs steps `01` through `05` sequentially (downloads all 5 sources, trains the CWE classifier, predicts missing CWEs, and prepares CSVs for both Neo4j and NebulaGraph):

```bash
python src/etl/run_etl.py
python src/utils/verify_csv_chains.py
```
// А МОЖЕ ЦЕ ПРИБРАТИ
*(Note: use `python src/etl/01_download_data.py --test-year 2024` only if you want a quick single-year smoke test.)*

### 3. Deploy Databases & Bulk Load

Start the Docker Compose stack (Neo4j edge, Neo4j reified, and the 3-node NebulaGraph cluster) and import the full graph:

```bash
chmod +x scripts/*.sh
./scripts/load_neo4j.sh
./scripts/load_nebula.sh
```

Verify that all databases return identical results for queries `Q1–Q7`:

```bash
python src/utils/sanity_check.py
```

### 4. Run Benchmarks (Experiments 1–4)

```bash
# Experiment 1a: Bulk import (3 clean runs per DB/model)
python src/benchmarks/run_bulk_3x.py

# Experiment 1b: Incremental inserts (1 warm-up + 3 clean runs per DB/model)
python src/benchmarks/run_incremental_3x.py

# Experiments 2 & 3: Query latency (5 warm-up + 30 measured runs), throughput (1/4/8/16 clients),
# and Neo4j data model comparison (Edge Properties vs Reified Statements)
python src/benchmarks/benchmark.py

# Experiment 4: NebulaGraph scaling (storage nodes, partitions, replication factor)
python src/benchmarks/benchmark_scaling.py
python src/benchmarks/benchmark_scaling_1node.py
```

### 5. Generate Plots & Summary Tables

Reads raw/summary CSVs from `results/` and outputs charts and `summary_tables.md` into `results/plots/`:

```bash
python src/utils/plot_results.py
```

### 6. Cleanup

To stop containers and remove downloaded data, database volumes, and optionally benchmark results:

```bash
./scripts/cleanup.sh --keep-results   # keep results/ for grading/reporting
./scripts/cleanup.sh                  # full clean reset
```

## Query Workload (`src/queries.py`)

//НА СВІЖУ ГОЛОВУ ПРОЧИТАТИ ЦІ КВЕРІС 


| ID | Query Type | Description |
| :--- | :--- | :--- |
| **Q1** | 1-hop traversal | Product CVEs |
| **Q2** | 2-hop + provenance filter | Provenance-filtered CWEs (validated facts / confidence threshold) |
| **Q3** | 2-hop (incl. ML facts) | All CWEs including ML-predicted links |
| **Q4** | 4-hop traversal | `Product → CVE → CWE → CAPEC → ATT&CK Technique` |
| **Q5** | Aggregation | Top CWEs per Vendor |
| **Q6** | Aggregation | KEV CVEs per CWE |
| **Q7** | Shortest path | Shortest path between a CVE and an ATT&CK Technique |

## Experimental Results Summary

### Graph Statistics

//ПЕРЕВРИТИ ПОТІМ ЧИСЛА 


**Vertices**
| Type | Edge-Property Model | Reified Model |
| --- | --- | --- |
| `CVE` | 436,037 | 436,037 |
| `Product` | 173,581 | 173,581 |
| `Vendor` | 36,717 | 36,717 |
| `CWE` | 956 | 956 |
| `Software` | 842 | 842 |
| `Technique` | 706 | 706 |
| `CAPEC` | 558 | 558 |
| `Group` | 178 | 178 |
| `Statement` | — | 462,903 |
| **Total Vertices** | **649,575** | **1,112,478** |

**Edges**

| Type | Edge-Property Model | Reified Model |
| --- | --- | --- |
| `AFFECTS` | 1,545,384 | 1,545,384 |
| `HAS_WEAKNESS`  | 462,903  *(380,175 NVD + 82,728 ML-predicted)*| — |
| `MADE_BY` | 173,581 | 173,581 |
| `USES` | 16,423 | 16,423 |
| `EXPLOITED_BY` | 1,209 | 1,209 |
| `CHILD_OF` | 1,173 | 1,173 |
| `MAPS_TO` | 256 | 256 |
| **Total Edges** | **2,200,929** | **3,589,638** |

### CWE Classifier 

//ПЕРЕВРИТИ ПОТІМ ЧИСЛА 


| Metric | Value |
| :--- | ---: |
| Accuracy (held-out) | `0.6988` |
| Macro F1 | `0.2318` |
| Weighted F1 | `0.6772` |
| Number of classes (`>= 30` examples) | `306` |
| Train / Test split | `280,292` / `70,073` |
| ML-predicted `HAS_WEAKNESS` edges | `82,728` |
| Confidence distribution (`mean` / `p50` / `p90`) | `0.3087` / `0.2333` / `0.7158` |
| Predictions with `confidence > 0.5` / `> 0.8` | `18,222` / `5,249` |

### Experiment 1: Loading (3 clean runs each)

| Database | Model | Method | Mean Time (s) | Std Dev (s) | Min–Max (s) | Mean Disk (MB) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| Neo4j | Edge properties | Bulk import | 23.652 | 5.720 | 18.389–29.739 | 390.0 |
| Neo4j | Reified statements | Bulk import | 20.954 | 2.596 | 19.425–23.951 | 448.3 |
| NebulaGraph | Edge properties | Bulk import | 42.554 | 4.200 | 37.718–45.293 | 3,434.3 |
| Neo4j | Edge properties | Incremental (5,000 CVEs) | 0.658 | 0.285 | 0.335–0.875 | — |
| Neo4j | Reified statements | Incremental (5,000 CVEs) | 0.652 | 0.430 | 0.391–1.147 | — |
| NebulaGraph | Edge properties | Incremental (5,000 CVEs) | 0.215 | 0.069 | 0.153–0.289 | — |

### Experiments 2 & 3: Query Latency (`warmup=5`, `runs=30`) & Data Model Comparison

| Query | Neo4j Edge p50 / p99 (ms) | Neo4j Reified p50 / p99 (ms) | NebulaGraph p50 / p99 (ms) |
| :--- | ---: | ---: | ---: |
| **Q1** (1-hop) | 8.53 / 21.42 | 7.49 / 21.72 | 52.16 / 58.68 |
| **Q2** (2-hop, filtered) | 55.71 / 83.90 | 55.93 / 143.71 | 180.06 / 324.35 |
| **Q3** (2-hop, incl. ML) | 59.50 / 73.86 | 61.22 / 119.76 | 166.99 / 210.47 |
| **Q4** (4-hop) | 5.89 / 15.77 | 5.67 / 15.72 | 53.65 / 64.51 |
| **Q5** (Aggregation) | 10.73 / 16.57 | 14.54 / 20.72 | 82.34 / 85.74 |
| **Q6** (Aggregation) | 9.31 / 17.74 | 11.49 / 17.57 | 67.51 / 71.26 |
| **Q7** (Shortest path) | 4.61 / 10.21 | 4.71 / 8.90 | 49.41 / 54.15 |

### Throughput on Q2 (Concurrent Clients, 10 req/client)

| Clients | Neo4j Edge (req/s) | Neo4j Reified (req/s) | NebulaGraph (req/s) |
| ---: | ---: | ---: | ---: |
| 1 | 25.30 | 14.33 | 3.63 |
| 4 | 67.98 | 37.83 | 8.01 |
| 8 | 92.14 | 48.09 | 8.34 |
| 16 | 75.28 | 48.02 | 7.30 |

### Experiment 4: NebulaGraph Scaling (`results/nebula_scaling.csv`)

| Config | Storage Nodes | Partitions | Replicas | Load Time (s) | Disk (MB) | Q1 p50 (ms) | Q2 p50 (ms) | Q3 p50 (ms) | Q4 p50 (ms) | Q5 p50 (ms) | Q6 p50 (ms) | Q7 p50 (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `p6_r1` | 3 | 6 | 1 | 27.028 | 3,204 | 2.88 | 183.31 | 188.31 | 8.19 | 52.53 | 24.18 | 3.08 |
| `p12_r1` | 3 | 12 | 1 | 23.837 | 3,211 | 3.31 | 184.59 | 171.53 | 7.99 | 39.66 | 25.24 | 3.26 |
| `p24_r1` | 3 | 24 | 1 | 25.078 | 3,218 | 3.34 | 176.14 | 166.78 | 8.67 | 44.15 | 26.57 | 3.52 |
| `p12_r3` | 3 | 12 | 3 | 59.182 | 9,667 | 5.14 | 238.58 | 207.22 | 9.00 | 47.21 | 27.73 | 3.85 |
| `1node_p12_r1` | 1 | 12 | 1 | 29.646 | 3,213 | 3.67 | 300.01 | 213.71 | 9.70 | 51.80 | 32.09 | 4.87 |

## References

* [Neo4j Documentation](https://neo4j.com/docs/)
* [NebulaGraph Documentation](https://docs.nebula-graph.io/)
* [MITRE ATT&CK STIX Data](https://github.com/mitre-attack/attack-stix-data)
* [NVD Developer Documentation](https://nvd.nist.gov/developers)