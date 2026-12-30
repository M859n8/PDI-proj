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
| Q1 | 1-hop: Product CVEs | neo4j-edge | 20 | 4.89 | 7.20 | 5.01 ± 0.90 |
| Q1 | 1-hop: Product CVEs | neo4j-reified | 20 | 4.59 | 6.42 | 4.79 ± 0.90 |
| Q1 | 1-hop: Product CVEs | nebula | 20 | 3.79 | 6.14 | 3.93 ± 0.70 |
| Q2 | 2-hop: Provenance-filtered CWEs | neo4j-edge | 10 | 100.89 | 141.70 | 102.64 ± 12.64 |
| Q2 | 2-hop: Provenance-filtered CWEs | neo4j-reified | 10 | 191.00 | 335.23 | 174.77 ± 68.70 |
| Q2 | 2-hop: Provenance-filtered CWEs | nebula | 10 | 271.08 | 351.04 | 278.07 ± 35.95 |
| Q3 | 2-hop: All CWEs (incl. ML) | neo4j-edge | 10 | 90.96 | 158.83 | 93.47 ± 20.59 |
| Q3 | 2-hop: All CWEs (incl. ML) | neo4j-reified | 10 | 58.16 | 71.12 | 60.26 ± 4.89 |
| Q3 | 2-hop: All CWEs (incl. ML) | nebula | 10 | 247.26 | 331.85 | 257.21 ± 30.35 |
| Q4 | 4-hop: Product to ATT&CK Techniques | neo4j-edge | 8 | 3.95 | 8.71 | 4.26 ± 1.24 |
| Q4 | 4-hop: Product to ATT&CK Techniques | neo4j-reified | 8 | 4.33 | 6.42 | 4.46 ± 0.97 |
| Q4 | 4-hop: Product to ATT&CK Techniques | nebula | 8 | 15.48 | 90.52 | 19.06 ± 18.19 |
| Q5 | Aggregation: Top CWEs per Vendor | neo4j-edge | 10 | 12.64 | 22.23 | 13.61 ± 3.30 |
| Q5 | Aggregation: Top CWEs per Vendor | neo4j-reified | 10 | 16.49 | 27.88 | 17.89 ± 3.96 |
| Q5 | Aggregation: Top CWEs per Vendor | nebula | 10 | 55.46 | 67.04 | 56.08 ± 5.82 |
| Q6 | Aggregation: KEV CVEs per CWE | neo4j-edge | 10 | 8.06 | 10.88 | 8.40 ± 0.97 |
| Q6 | Aggregation: KEV CVEs per CWE | neo4j-reified | 10 | 12.69 | 22.16 | 13.58 ± 2.49 |
| Q6 | Aggregation: KEV CVEs per CWE | nebula | 10 | 34.75 | 40.77 | 35.36 ± 2.63 |
| Q7 | Shortest Path: CVE to Technique | neo4j-edge | 1 | 2.92 | 5.83 | 3.27 ± 0.92 |
| Q7 | Shortest Path: CVE to Technique | neo4j-reified | 1 | 3.00 | 4.00 | 3.03 ± 0.44 |
| Q7 | Shortest Path: CVE to Technique | nebula | 1 | 3.76 | 4.99 | 3.95 ± 0.43 |

## 4. Data Model Comparison (Neo4j: Edge vs Reified)

| Query | Edge p50 (ms) | Reified p50 (ms) | Overhead (%) |
|---|---:|---:|---:|
| Q1 | 4.89 | 4.59 | -6.1% |
| Q2 | 100.89 | 191.00 | +89.3% |
| Q3 | 90.96 | 58.16 | -36.1% |
| Q4 | 3.95 | 4.33 | +9.5% |
| Q5 | 12.64 | 16.49 | +30.5% |
| Q6 | 8.06 | 12.69 | +57.6% |
| Q7 | 2.92 | 3.00 | +2.7% |

## 3. Throughput vs Concurrent Clients (Q2)

| DB | Clients | Total Requests | Elapsed (s) | Throughput (req/s) |
|---|---:|---:|---:|---:|
| neo4j-edge | 1 | 10 | 0.60 | 16.67 |
| neo4j-edge | 4 | 40 | 0.78 | 51.59 |
| neo4j-edge | 8 | 80 | 1.31 | 60.88 |
| neo4j-edge | 16 | 160 | 2.91 | 54.94 |
| neo4j-reified | 1 | 10 | 0.96 | 10.43 |
| neo4j-reified | 4 | 40 | 1.33 | 29.97 |
| neo4j-reified | 8 | 80 | 1.60 | 50.15 |
| neo4j-reified | 16 | 160 | 3.08 | 51.95 |
| nebula | 1 | 10 | 2.48 | 4.03 |
| nebula | 4 | 40 | 6.77 | 5.91 |
| nebula | 8 | 80 | 12.63 | 6.33 |
| nebula | 16 | 160 | 24.25 | 6.60 |

## 5. NebulaGraph Scaling

| Config | Nodes | Partitions | Replicas | Load (s) | Disk (MB) | Q2 p50 (ms) | Q3 p50 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| p6_r1 | 3 | 6 | 1 | 43.418 | 3271 | 328.71 | 323.38 |
| p12_r1 | 3 | 12 | 1 | 34.257 | 3274 | 309.35 | 289.19 |
| p24_r1 | 3 | 24 | 1 | 45.519 | 3289 | 313.81 | 261.37 |
| p12_r3 | 3 | 12 | 3 | 78.004 | 9997 | 470.90 | 431.61 |
| 1node_p12_r1 | 1 | 12 | 1 | 40.444 | 3428 | 424.85 | 375.38 |
