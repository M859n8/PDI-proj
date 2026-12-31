# Project 5: Graph Database Benchmark for a Large CTI Knowledge Graph

A benchmark and comparative study of graph databases and provenance data models for a large-scale **Cyber Threat Intelligence (CTI)** knowledge graph. The project integrates five public security datasets, enriches missing vulnerability-to-weakness links using a text classifier, and evaluates **Neo4j** (single-node Community Edition) against a distributed **NebulaGraph** cluster (3 storage nodes).

## Research Question

> Which graph database and modelling choices scale best for a large, provenance-aware CTI knowledge graph?

## Link to presentation video

[Video Presentation](https://nextcloud.fit.vutbr.cz/s/AJ2xzPpHMYH8Tmb)

## System Overview

![alt text](doc/system.png)


## Data Sources & Versions

All raw datasets are downloaded automatically by `src/etl/01_download_data.py` (large files and generated CSVs are excluded from Git via `.gitignore`). Exact versions and download timestamps are recorded in `data/raw/download_metadata.json`.


| Dataset | Format | Version / Scope | Release / Modified Date | Source |
| :--- | :--- | :--- | :--- | :--- |
| **NVD CVE Feeds** | JSON 2.0 (`.json.gz`) | `2.0` (`2002.json–2026.json`) | `2026-12-30` (latest feed) | https://nvd.nist.gov/vuln/data-feeds |
| **MITRE CWE** | XML (`.zip`) | `5.1` | `2026-12-30` | https://cwe.mitre.org/data/downloads.html |
| **MITRE CAPEC** | XML | `3.9` | `2023-01-24` | https://capec.mitre.org/data/downloads.html |
| **MITRE ATT&CK (Enterprise)** | STIX 2.1 JSON | `20.2` | `2026-12-23` | https://github.com/mitre-attack/attack-stix-data |
| **CISA KEV** | JSON | `2026.12.30` (`1,882` entries) | `2026-12-30` | https://www.cisa.gov/known-exploited-vulnerabilities-catalog |

## Graph Schema & Provenance Models

### Core CTI Graph (8 Node Types, 7 Edge Types)


1. **Edge Properties** (implemented in both `neo4j-edge` and `nebula`):
   Provenance metadata (`source`, `confidence`, `validated`) is stored directly on the `HAS_WEAKNESS` edge between `CVE` and `CWE`.
   * Official NVD links: `source = "NVD"`, `confidence = 1.0`, `validated = true`.
   * ML-predicted links: `source = "model"`, numeric `confidence`, `validated = false`.
   ![alt text](doc/graph.png)

 

2. **Reified Statements** (implemented in `neo4j-reified`):
   Each `CVE → CWE` claim is modeled as an intermediate `:Statement` node linked to its source node, allowing multiple sources to support the same statement:

   ![alt text](doc/reified.png)
 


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
├── doc/                            # Technical Report and pictures 
├── scripts/
│   ├── load_neo4j.sh               # Offline bulk import via neo4j-admin
│   ├── load_nebula.sh              # Cluster startup, schema creation & nebula-importer bulk load
│   ├── nebula_import.yaml          # nebula-importer v3.4.0 column mapping (v2 schema)
│   └── cleanup.sh                  # Stops containers and removes data and database volumes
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


**Vertices**
| Type | Edge-Property Model | Reified Model |
| --- | --- | --- |
| `CVE` | 456,182 | 456,182 |
| `Product` | 173,728 | 173,728 |
| `Vendor` | 36,717 | 36,717 |
| `CWE` | 957 | 957 |
| `Software` | 843 | 843 |
| `Technique` | 706 | 706 |
| `CAPEC` | 558 | 558 |
| `Group` | 180 | 180 |
| `Statement` | — | 485,052 |


**Edges**

| Type | Edge-Property Model | Reified Model |
| --- | --- | --- |
| `AFFECTS` | 1,561,901 | 1,561,901 |
| `HAS_WEAKNESS`  | 485,052  *(400066 NVD + 84986 ML-predicted)*| — |
| `MADE_BY` | 173,728 | 173,728 |
| `USES` | 16,541 | 16,541 |
| `EXPLOITED_BY` | 1,209 | 1,209 |
| `CHILD_OF` | 1,176 | 1,176 |
| `MAPS_TO` | 256 | 256 |


### CWE Classifier 



| Metric | Value |
| :--- | ---: |
| Accuracy (held-out) | `0.7018` |
| Macro F1 | `0.2407` |
| Weighted F1 | `0.6803` |
| Number of classes (`>= 30` examples) | `311` |
| Train / Test split | `294,337` / `73,585` |
| ML-predicted `HAS_WEAKNESS` edges | `84,986` |
| Confidence distribution (`mean` / `p50` / `p90`) | `0.3032` / `0.2277` / `0.706` |
| Predictions with `confidence > 0.5` / `> 0.8` | `18,442` / `5,157` |



### Experiment 1: Loading (3 clean runs each)

| Database | Model | Method | Mean Time (s) | Std Dev (s) | Min–Max (s) | Mean Disk (MB) |
| --- | --- | --- | --- | --- | --- | --- |
| Neo4j | Edge properties | Bulk import | 20.867 | 1.228 | 20.136–22.285 | 389.3 |
| Neo4j | Reified statements | Bulk import | 20.926 | 1.004 | 20.113–22.048 | 460.0 |
| NebulaGraph | Edge properties | Bulk import | 39.129 | 2.433 | 37.263–41.881 | 3,502.7 |
| Neo4j | Edge properties | Incremental (5,000 CVEs) | 1.017 | 0.357 | 0.790–1.429 | — |
| Neo4j | Reified statements | Incremental (5,000 CVEs) | 1.200 | 0.420 | 0.869–1.672 | — |
| NebulaGraph | Edge properties | Incremental (5,000 CVEs) | 0.254 | 0.008 | 0.246–0.261 | — |

### Experiment 2: Query Latency (`warmup=5`, `runs=30`)

| Query | Neo4j Edge p50 / p99 (ms) | Neo4j Reified p50 / p99 (ms) | NebulaGraph p50 / p99 (ms) |
| --- | --- | --- | --- |
| **Q1** (1-hop) | 4.89 / 7.20 | 4.59 / 6.43 | 3.79 / 6.14 |
| **Q2** (2-hop, filtered) | 100.89 / 141.70 | 191.00 / 335.23 | 271.08 / 351.04 |
| **Q3** (2-hop, incl. ML) | 90.96 / 158.83 | 58.16 / 71.12 | 247.26 / 331.85 |
| **Q4** (4-hop) | 3.95 / 8.71 | 4.33 / 6.42 | 15.48 / 90.52 |
| **Q5** (Aggregation) | 12.64 / 22.23 | 16.49 / 27.88 | 55.46 / 67.04 |
| **Q6** (Aggregation) | 8.06 / 10.88 | 12.69 / 22.16 | 34.75 / 40.77 |
| **Q7** (Shortest path) | 2.92 / 5.83 | 3.00 / 4.01 | 3.76 / 4.99 |

### Throughput on Q2 (Concurrent Clients, 10 req/client)

| Clients | Neo4j Edge (req/s) | Neo4j Reified (req/s) | NebulaGraph (req/s) |
| --- | --- | --- | --- |
| 1 | 16.67 | 10.43 | 4.03 |
| 4 | 51.59 | 29.97 | 5.91 |
| 8 | 60.88 | 50.15 | 6.33 |
| 16 | 54.94 | 51.95 | 6.60 |

### Experiment 3: Data Model Comparison (Neo4j: Edge vs Reified)

| Metric / Query | Neo4j Edge | Neo4j Reified | Overhead (%) |
| --- | --- | --- | --- |
| Disk size (MB) | 389.3 | 460.0 | +18.2% |
| Bulk import time (s) | 20.867 | 20.926 | +0.3% |
| **Q1** p50 (ms) | 4.89 | 4.59 | -6.1% |
| **Q2** p50 (ms) | 100.89 | 191.00 | +89.3% |
| **Q3** p50 (ms) | 90.96 | 58.16 | -36.1% |
| **Q4** p50 (ms) | 3.95 | 4.33 | +9.5% |
| **Q5** p50 (ms) | 12.64 | 16.49 | +30.5% |
| **Q6** p50 (ms) | 8.06 | 12.69 | +57.6% |
| **Q7** p50 (ms) | 2.92 | 3.00 | +2.7% |

### Experiment 4: NebulaGraph Scaling (`results/nebula_scaling.csv`)

| Config | Storage Nodes | Partitions | Replicas | Load Time (s) | Disk (MB) | Q1 p50 (ms) | Q2 p50 (ms) | Q3 p50 (ms) | Q4 p50 (ms) | Q5 p50 (ms) | Q6 p50 (ms) | Q7 p50 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `p6_r1` | 3 | 6 | 1 | 43.418 | 3,271 | 7.10 | 328.71 | 323.38 | 16.46 | 75.55 | 44.93 | 6.08 |
| `p12_r1` | 3 | 12 | 1 | 34.257 | 3,274 | 6.55 | 309.35 | 289.19 | 13.18 | 61.22 | 42.79 | 6.97 |
| `p24_r1` | 3 | 24 | 1 | 45.519 | 3,289 | 6.99 | 313.81 | 261.37 | 14.43 | 74.90 | 44.36 | 6.02 |
| `p12_r3` | 3 | 12 | 3 | 78.004 | 9,997 | 6.69 | 470.90 | 431.61 | 15.03 | 83.33 | 39.27 | 5.81 |
| `1node_p12_r1` | 1 | 12 | 1 | 40.444 | 3,428 | 7.27 | 424.85 | 375.38 | 14.54 | 70.64 | 39.03 | 5.70 |