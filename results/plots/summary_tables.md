# Benchmark Summary Tables

## 1. Loading Benchmark (Bulk vs Incremental)

### Bulk Import (Full Graph)
| DB | Model | Method | Runs | Mean (s) | Std (s) | Min–Max (s) | Disk (MB) |
|---|---|---|---:|---:|---:|---:|---:|
| nebula | edge | bulk | 3 | 41.423 | 1.682 | 39.636–42.976 | 3503.3 |
| neo4j | edge | bulk | 3 | 22.356 | 0.789 | 21.469–22.981 | 387.0 |
| neo4j | reified | bulk | 3 | 18.525 | 0.571 | 18.048–19.158 | 453.7 |
| nebula | edge | bulk | 3 | 35.802 | 3.082 | 33.018–39.114 | 3501.3 |
| neo4j | edge | bulk | 3 | 17.765 | 4.762 | 14.659–23.247 | 387.7 |
| neo4j | reified | bulk | 3 | 16.769 | 0.075 | 16.685–16.829 | 459.0 |

### Incremental Inserts (5,000 CVEs)
| DB | Model | Method | Runs | Mean (s) | Std (s) | Min–Max (s) | Disk (MB) |
|---|---|---|---:|---:|---:|---:|---:|
| nebula | edge | incremental | 3 | 0.409 | 0.073 | 0.341–0.485 | 0.0 |
| neo4j | edge | incremental | 3 | 1.489 | 1.380 | 0.638–3.081 | 0.0 |
| neo4j | reified | incremental | 3 | 1.460 | 1.045 | 0.785–2.664 | 0.0 |

## 2. Query Latency (p50 / p99 / mean ms)

| Query | Name | DB | Rows | p50 (ms) | p99 (ms) | Mean ± Std (ms) |
|---|---|---|---:|---:|---:|---:|
| Q1 | 1-hop: Product CVEs | neo4j-edge | 20 | 11.23 | 83.53 | 15.66 ± 17.12 |
| Q1 | 1-hop: Product CVEs | neo4j-reified | 20 | 11.12 | 20.41 | 11.57 ± 2.58 |
| Q1 | 1-hop: Product CVEs | nebula | 20 | 54.94 | 59.09 | 54.90 ± 2.85 |
| Q2 | 2-hop: Provenance-filtered CWEs | neo4j-edge | 10 | 109.11 | 144.39 | 113.69 ± 16.30 |
| Q2 | 2-hop: Provenance-filtered CWEs | neo4j-reified | 10 | 361.84 | 560.67 | 341.71 ± 128.78 |
| Q2 | 2-hop: Provenance-filtered CWEs | nebula | 10 | 404.80 | 620.96 | 418.20 ± 76.37 |
| Q3 | 2-hop: All CWEs (incl. ML) | neo4j-edge | 10 | 146.12 | 203.31 | 136.05 ± 42.72 |
| Q3 | 2-hop: All CWEs (incl. ML) | neo4j-reified | 10 | 129.27 | 193.34 | 132.97 ± 30.15 |
| Q3 | 2-hop: All CWEs (incl. ML) | nebula | 10 | 371.17 | 623.65 | 396.39 ± 81.43 |
| Q4 | 4-hop: Product to ATT&CK Techniques | neo4j-edge | 8 | 9.60 | 24.33 | 10.24 ± 3.94 |
| Q4 | 4-hop: Product to ATT&CK Techniques | neo4j-reified | 8 | 9.34 | 25.09 | 9.99 ± 4.08 |
| Q4 | 4-hop: Product to ATT&CK Techniques | nebula | 8 | 66.47 | 87.27 | 66.71 ± 8.64 |
| Q5 | Aggregation: Top CWEs per Vendor | neo4j-edge | 10 | 24.46 | 35.48 | 24.40 ± 4.26 |
| Q5 | Aggregation: Top CWEs per Vendor | neo4j-reified | 10 | 39.61 | 100.23 | 44.55 ± 16.75 |
| Q5 | Aggregation: Top CWEs per Vendor | nebula | 10 | 100.22 | 201.14 | 105.63 ± 29.27 |
| Q6 | Aggregation: KEV CVEs per CWE | neo4j-edge | 10 | 17.78 | 49.83 | 20.62 ± 9.03 |
| Q6 | Aggregation: KEV CVEs per CWE | neo4j-reified | 10 | 17.78 | 29.05 | 19.19 ± 3.75 |
| Q6 | Aggregation: KEV CVEs per CWE | nebula | 10 | 60.11 | 143.94 | 70.08 ± 27.36 |
| Q7 | Shortest Path: CVE to Technique | neo4j-edge | 1 | 5.53 | 15.03 | 6.09 ± 2.49 |
| Q7 | Shortest Path: CVE to Technique | neo4j-reified | 1 | 7.27 | 14.57 | 7.65 ± 2.36 |
| Q7 | Shortest Path: CVE to Technique | nebula | 1 | 53.63 | 68.69 | 54.33 ± 4.18 |

## 4. Data Model Comparison (Neo4j: Edge vs Reified)

| Query | Edge p50 (ms) | Reified p50 (ms) | Overhead (%) |
|---|---:|---:|---:|
| Q1 | 11.23 | 11.12 | -1.0% |
| Q2 | 109.11 | 361.84 | +231.6% |
| Q3 | 146.12 | 129.27 | -11.5% |
| Q4 | 9.60 | 9.34 | -2.7% |
| Q5 | 24.46 | 39.61 | +62.0% |
| Q6 | 17.78 | 17.78 | +0.0% |
| Q7 | 5.53 | 7.27 | +31.4% |

## 3. Throughput vs Concurrent Clients (Q2)

| DB | Clients | Total Requests | Elapsed (s) | Throughput (req/s) |
|---|---:|---:|---:|---:|
| neo4j-edge | 1 | 10 | 0.90 | 11.07 |
| neo4j-edge | 4 | 40 | 1.05 | 38.10 |
| neo4j-edge | 8 | 80 | 1.40 | 57.16 |
| neo4j-edge | 16 | 160 | 3.22 | 49.67 |
| neo4j-reified | 1 | 10 | 1.12 | 8.89 |
| neo4j-reified | 4 | 40 | 1.44 | 27.69 |
| neo4j-reified | 8 | 80 | 2.25 | 35.56 |
| neo4j-reified | 16 | 160 | 5.30 | 30.17 |
| nebula | 1 | 10 | 3.99 | 2.51 |
| nebula | 4 | 40 | 7.82 | 5.11 |
| nebula | 8 | 80 | 15.31 | 5.23 |
| nebula | 16 | 160 | 32.09 | 4.99 |

## 5. NebulaGraph Scaling

| Config | Nodes | Partitions | Replicas | Load (s) | Disk (MB) | Q2 p50 (ms) | Q3 p50 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1node_p12_r1 | 1 | 12 | 1 | 38.625 | 3428 | 371.71 | 322.24 |
| p6_r1 | 3 | 6 | 1 | 35.662 | 3270 | 312.86 | 325.99 |
| p12_r1 | 3 | 12 | 1 | 32.002 | 3281 | 316.42 | 262.40 |
| p24_r1 | 3 | 24 | 1 | 31.343 | 3287 | 256.87 | 253.29 |
| p12_r3 | 3 | 12 | 3 | 65.219 | 10056 | 461.50 | 330.54 |
