# Benchmark Summary Tables

## 1. Loading Benchmark (Bulk vs Incremental)

### Bulk Import (Full Graph)
| DB | Model | Method | Runs | Mean (s) | Std (s) | Min–Max (s) | Disk (MB) |
|---|---|---|---:|---:|---:|---:|---:|
| nebula | edge | bulk | 3 | 42.554 | 4.200 | 37.718–45.293 | 3434.3 |
| neo4j | edge | bulk | 3 | 23.652 | 5.720 | 18.389–29.739 | 390.0 |
| neo4j | reified | bulk | 3 | 20.954 | 2.596 | 19.425–23.951 | 448.3 |

### Incremental Inserts (5,000 CVEs)
| DB | Model | Method | Runs | Mean (s) | Std (s) | Min–Max (s) | Disk (MB) |
|---|---|---|---:|---:|---:|---:|---:|
| nebula | edge | incremental | 3 | 0.215 | 0.069 | 0.153–0.289 | 0.0 |
| neo4j | edge | incremental | 3 | 0.658 | 0.285 | 0.335–0.875 | 0.0 |
| neo4j | reified | incremental | 3 | 0.652 | 0.430 | 0.391–1.147 | 0.0 |

## 2. Query Latency (p50 / p99 / mean ms)

| Query | Name | DB | Rows | p50 (ms) | p99 (ms) | Mean ± Std (ms) |
|---|---|---|---:|---:|---:|---:|
| Q1 | 1-hop: Product CVEs | neo4j-edge | 20 | 8.53 | 21.42 | 8.89 ± 3.37 |
| Q1 | 1-hop: Product CVEs | neo4j-reified | 20 | 7.49 | 21.72 | 8.43 ± 3.53 |
| Q1 | 1-hop: Product CVEs | nebula | 20 | 52.16 | 58.68 | 52.24 ± 2.56 |
| Q2 | 2-hop: Provenance-filtered CWEs | neo4j-edge | 10 | 55.71 | 83.90 | 56.94 ± 12.28 |
| Q2 | 2-hop: Provenance-filtered CWEs | neo4j-reified | 10 | 55.93 | 143.71 | 76.06 ± 33.91 |
| Q2 | 2-hop: Provenance-filtered CWEs | nebula | 10 | 180.06 | 324.35 | 200.00 ± 45.99 |
| Q3 | 2-hop: All CWEs (incl. ML) | neo4j-edge | 10 | 59.50 | 73.86 | 49.68 ± 15.56 |
| Q3 | 2-hop: All CWEs (incl. ML) | neo4j-reified | 10 | 61.22 | 119.76 | 72.35 ± 24.99 |
| Q3 | 2-hop: All CWEs (incl. ML) | nebula | 10 | 166.99 | 210.47 | 170.89 ± 12.44 |
| Q4 | 4-hop: Product to ATT&CK Techniques | neo4j-edge | 8 | 5.89 | 15.77 | 6.43 ± 2.58 |
| Q4 | 4-hop: Product to ATT&CK Techniques | neo4j-reified | 8 | 5.67 | 15.72 | 6.12 ± 2.50 |
| Q4 | 4-hop: Product to ATT&CK Techniques | nebula | 8 | 53.65 | 64.51 | 54.02 ± 3.13 |
| Q5 | Aggregation: Top CWEs per Vendor | neo4j-edge | 10 | 10.73 | 16.57 | 11.34 ± 1.57 |
| Q5 | Aggregation: Top CWEs per Vendor | neo4j-reified | 10 | 14.54 | 20.72 | 14.75 ± 1.74 |
| Q5 | Aggregation: Top CWEs per Vendor | nebula | 10 | 82.34 | 85.74 | 82.13 ± 1.93 |
| Q6 | Aggregation: KEV CVEs per CWE | neo4j-edge | 10 | 9.31 | 17.74 | 9.82 ± 2.36 |
| Q6 | Aggregation: KEV CVEs per CWE | neo4j-reified | 10 | 11.49 | 17.57 | 11.59 ± 1.76 |
| Q6 | Aggregation: KEV CVEs per CWE | nebula | 10 | 67.51 | 71.26 | 67.15 ± 2.67 |
| Q7 | Shortest Path: CVE to Technique | neo4j-edge | 1 | 4.61 | 10.21 | 4.99 ± 1.51 |
| Q7 | Shortest Path: CVE to Technique | neo4j-reified | 1 | 4.71 | 8.90 | 4.97 ± 1.21 |
| Q7 | Shortest Path: CVE to Technique | nebula | 1 | 49.41 | 54.15 | 49.71 ± 1.96 |

## 4. Data Model Comparison (Neo4j: Edge vs Reified)

| Query | Edge p50 (ms) | Reified p50 (ms) | Overhead (%) |
|---|---:|---:|---:|
| Q1 | 8.53 | 7.49 | -12.1% |
| Q2 | 55.71 | 55.93 | +0.4% |
| Q3 | 59.50 | 61.22 | +2.9% |
| Q4 | 5.89 | 5.67 | -3.7% |
| Q5 | 10.73 | 14.54 | +35.5% |
| Q6 | 9.31 | 11.49 | +23.3% |
| Q7 | 4.61 | 4.71 | +2.2% |

## 3. Throughput vs Concurrent Clients (Q2)

| DB | Clients | Total Requests | Elapsed (s) | Throughput (req/s) |
|---|---:|---:|---:|---:|
| neo4j-edge | 1 | 10 | 0.40 | 25.30 |
| neo4j-edge | 4 | 40 | 0.59 | 67.98 |
| neo4j-edge | 8 | 80 | 0.87 | 92.14 |
| neo4j-edge | 16 | 160 | 2.13 | 75.28 |
| neo4j-reified | 1 | 10 | 0.70 | 14.33 |
| neo4j-reified | 4 | 40 | 1.06 | 37.83 |
| neo4j-reified | 8 | 80 | 1.66 | 48.09 |
| neo4j-reified | 16 | 160 | 3.33 | 48.02 |
| nebula | 1 | 10 | 2.76 | 3.63 |
| nebula | 4 | 40 | 4.99 | 8.01 |
| nebula | 8 | 80 | 9.59 | 8.34 |
| nebula | 16 | 160 | 21.93 | 7.30 |

## 5. NebulaGraph Scaling

| Config | Nodes | Partitions | Replicas | Load (s) | Disk (MB) | Q2 p50 (ms) | Q3 p50 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| p6_r1 | 3 | 6 | 1 | 27.028 | 3204 | 183.31 | 188.31 |
| p12_r1 | 3 | 12 | 1 | 23.837 | 3211 | 184.59 | 171.53 |
| p24_r1 | 3 | 24 | 1 | 25.078 | 3218 | 176.14 | 166.78 |
| p12_r3 | 3 | 12 | 3 | 59.182 | 9667 | 238.58 | 207.22 |
| 1node_p12_r1 | 1 | 12 | 1 | 29.646 | 3213 | 300.01 | 213.71 |
