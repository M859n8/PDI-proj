# Benchmark Summary Tables

## 1. Loading Benchmark (Bulk vs Incremental)

### Bulk Import (Full Graph)
| DB | Model | Method | Runs | Mean (s) | Std (s) | Min–Max (s) | Disk (MB) |
|---|---|---|---:|---:|---:|---:|---:|
| nebula | edge | bulk | 3 | 39.129 | 2.433 | 37.263–41.881 | 3502.7 |
| neo4j | edge | bulk | 3 | 20.867 | 1.228 | 20.136–22.285 | 389.3 |
| neo4j | reified | bulk | 3 | 20.926 | 1.004 | 20.113–22.048 | 460.0 |

### Incremental Inserts (5,000 CVEs)
| DB | Model | Method | Runs | Mean (s) | Std (s) | Min–Max (s) | Disk (MB) |
|---|---|---|---:|---:|---:|---:|---:|
| nebula | edge | incremental | 3 | 0.254 | 0.008 | 0.246–0.261 | 0.0 |
| neo4j | edge | incremental | 3 | 1.017 | 0.357 | 0.790–1.429 | 0.0 |
| neo4j | reified | incremental | 3 | 1.200 | 0.420 | 0.869–1.672 | 0.0 |

## 2. Query Latency (p50 / p99 / mean ms)

| Query | Name | DB | Rows | p50 (ms) | p99 (ms) | Mean ± Std (ms) |
|---|---|---|---:|---:|---:|---:|
| Q1 | 1-hop: Product CVEs | neo4j-edge | 20 | 10.23 | 22.59 | 10.95 ± 3.25 |
| Q1 | 1-hop: Product CVEs | neo4j-reified | 20 | 10.46 | 16.98 | 10.60 ± 2.15 |
| Q1 | 1-hop: Product CVEs | nebula | 20 | 52.39 | 57.87 | 53.01 ± 2.26 |
| Q2 | 2-hop: Provenance-filtered CWEs | neo4j-edge | 10 | 76.28 | 122.92 | 78.53 ± 12.76 |
| Q2 | 2-hop: Provenance-filtered CWEs | neo4j-reified | 10 | 107.57 | 131.23 | 109.96 ± 10.99 |
| Q2 | 2-hop: Provenance-filtered CWEs | nebula | 10 | 310.36 | 391.39 | 315.02 ± 38.50 |
| Q3 | 2-hop: All CWEs (incl. ML) | neo4j-edge | 10 | 67.14 | 103.58 | 69.44 ± 11.61 |
| Q3 | 2-hop: All CWEs (incl. ML) | neo4j-reified | 10 | 98.55 | 152.81 | 106.04 ± 20.29 |
| Q3 | 2-hop: All CWEs (incl. ML) | nebula | 10 | 284.86 | 362.65 | 288.96 ± 38.42 |
| Q4 | 4-hop: Product to ATT&CK Techniques | neo4j-edge | 8 | 8.57 | 25.50 | 9.41 ± 4.33 |
| Q4 | 4-hop: Product to ATT&CK Techniques | neo4j-reified | 8 | 7.80 | 18.36 | 8.29 ± 2.68 |
| Q4 | 4-hop: Product to ATT&CK Techniques | nebula | 8 | 62.64 | 70.41 | 62.97 ± 2.97 |
| Q5 | Aggregation: Top CWEs per Vendor | neo4j-edge | 10 | 18.76 | 61.16 | 21.98 ± 10.19 |
| Q5 | Aggregation: Top CWEs per Vendor | neo4j-reified | 10 | 29.64 | 68.83 | 32.98 ± 11.95 |
| Q5 | Aggregation: Top CWEs per Vendor | nebula | 10 | 71.33 | 94.52 | 73.26 ± 8.15 |
| Q6 | Aggregation: KEV CVEs per CWE | neo4j-edge | 10 | 18.48 | 58.35 | 22.56 ± 10.57 |
| Q6 | Aggregation: KEV CVEs per CWE | neo4j-reified | 10 | 22.97 | 51.62 | 27.23 ± 9.26 |
| Q6 | Aggregation: KEV CVEs per CWE | nebula | 10 | 82.05 | 116.95 | 73.08 ± 27.23 |
| Q7 | Shortest Path: CVE to Technique | neo4j-edge | 1 | 6.38 | 13.12 | 6.63 ± 2.02 |
| Q7 | Shortest Path: CVE to Technique | neo4j-reified | 1 | 5.57 | 14.60 | 6.47 ± 2.51 |
| Q7 | Shortest Path: CVE to Technique | nebula | 1 | 53.01 | 59.29 | 53.09 ± 2.67 |

## 4. Data Model Comparison (Neo4j: Edge vs Reified)

| Query | Edge p50 (ms) | Reified p50 (ms) | Overhead (%) |
|---|---:|---:|---:|
| Q1 | 10.23 | 10.46 | +2.3% |
| Q2 | 76.28 | 107.57 | +41.0% |
| Q3 | 67.14 | 98.55 | +46.8% |
| Q4 | 8.57 | 7.80 | -9.0% |
| Q5 | 18.76 | 29.64 | +58.0% |
| Q6 | 18.48 | 22.97 | +24.3% |
| Q7 | 6.38 | 5.57 | -12.7% |

## 3. Throughput vs Concurrent Clients (Q2)

| DB | Clients | Total Requests | Elapsed (s) | Throughput (req/s) |
|---|---:|---:|---:|---:|
| neo4j-edge | 1 | 10 | 0.70 | 14.28 |
| neo4j-edge | 4 | 40 | 0.89 | 45.09 |
| neo4j-edge | 8 | 80 | 1.36 | 58.79 |
| neo4j-edge | 16 | 160 | 2.76 | 58.07 |
| neo4j-reified | 1 | 10 | 1.28 | 7.82 |
| neo4j-reified | 4 | 40 | 1.31 | 30.49 |
| neo4j-reified | 8 | 80 | 2.15 | 37.23 |
| neo4j-reified | 16 | 160 | 3.22 | 49.70 |
| nebula | 1 | 10 | 3.85 | 2.60 |
| nebula | 4 | 40 | 6.00 | 6.67 |
| nebula | 8 | 80 | 12.56 | 6.37 |
| nebula | 16 | 160 | 25.87 | 6.18 |

## 5. NebulaGraph Scaling

| Config | Nodes | Partitions | Replicas | Load (s) | Disk (MB) | Q2 p50 (ms) | Q3 p50 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| p6_r1 | 3 | 6 | 1 | 43.418 | 3271 | 328.71 | 323.38 |
| p12_r1 | 3 | 12 | 1 | 34.257 | 3274 | 309.35 | 289.19 |
| p24_r1 | 3 | 24 | 1 | 45.519 | 3289 | 313.81 | 261.37 |
| p12_r3 | 3 | 12 | 3 | 78.004 | 9997 | 470.90 | 431.61 |
| 1node_p12_r1 | 1 | 12 | 1 | 40.444 | 3428 | 424.85 | 375.38 |
