""" Experiments 2 & 3: Benchmark harness for Neo4j (edge & reified) and NebulaGraph.

Measures:
1. Single-client query latency (warm-up + repeated runs -> p50, p95, p99, mean, std).
2. Multi-client throughput (queries/sec) across concurrency levels [1, 4, 8, 16].

Outputs:
- results/query_latency_raw.csv
- results/query_latency_summary.csv
- results/throughput_benchmark.csv
"""

import csv
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from neo4j import GraphDatabase
from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from queries import WORKLOAD, QueryDef

RESULTS_DIR = Path("results")
RAW_CSV = RESULTS_DIR / "query_latency_raw.csv"
SUMMARY_CSV = RESULTS_DIR / "query_latency_summary.csv"
THROUGHPUT_CSV = RESULTS_DIR / "throughput_benchmark.csv"

NEO4J_AUTH = ("neo4j", "password123")
NEO4J_EDGE_URI = "bolt://127.0.0.1:7687"
NEO4J_REIFIED_URI = "bolt://127.0.0.1:7688"
NEBULA_HOST = ("127.0.0.1", 9669)
NEBULA_SPACE = "cti_graph"

WARMUP_RUNS = 5
MEASURED_RUNS = 30
CONCURRENCY_LEVELS = [1, 4, 8, 16]
REQUESTS_PER_WORKER = 10


# For NebulaGraph
def format_ngql_params(ngql: str, params: dict) -> str:
    """Substitute query parameters into an nGQL string."""
    q = ngql
    for k, v in params.items():
        if isinstance(v, str):
            q = q.replace(f"${k}", f'"{v}"')
        elif isinstance(v, bool):
            q = q.replace(f"${k}", "true" if v else "false")
        else:
            q = q.replace(f"${k}", str(v))
    return q


def run_neo4j_once(driver, query: str, params: dict) -> tuple[float, int]:
    """Execute one Cypher query and return (latency_ms, row_count)."""
    t0 = time.perf_counter()
    with driver.session() as session:
        rows = list(session.run(query, **params))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return elapsed_ms, len(rows)


def run_nebula_once(session, ngql: str, params: dict) -> tuple[float, int]:
    """Execute one nGQL query using an open session and return (latency_ms, row_count)."""
    q = format_ngql_params(ngql, params)
    t0 = time.perf_counter()
    res = session.execute(q)
    if not res.is_succeeded():
        raise RuntimeError(f"nGQL error: {res.error_msg()}")
    row_count = res.row_size()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return elapsed_ms, row_count


def benchmark_latency() -> None:
    """Run warm-up and measured latency benchmarks for all queries across all 3 DBs."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Connect to all database targets.
    driver_edge = GraphDatabase.driver(NEO4J_EDGE_URI, auth=NEO4J_AUTH)
    driver_reif = GraphDatabase.driver(NEO4J_REIFIED_URI, auth=NEO4J_AUTH)

    neb_config = Config()
    neb_config.max_connection_pool_size = max(CONCURRENCY_LEVELS) + 4
    neb_pool = ConnectionPool()
    if not neb_pool.init([NEBULA_HOST], neb_config):
        raise RuntimeError("Failed to connect to NebulaGraph")

    raw_rows = []
    summary_rows = []

    # 1. Single-client latency benchmark (reuse one open NebulaGraph session)
    with neb_pool.session_context("root", "nebula") as neb_session:
        res = neb_session.execute(f"USE {NEBULA_SPACE};")
        if not res.is_succeeded():
            raise RuntimeError(f"USE {NEBULA_SPACE} failed: {res.error_msg()}")

        targets = [
            ("neo4j-edge", lambda q: run_neo4j_once(driver_edge, q.cypher_edge, q.params)),
            ("neo4j-reified", lambda q: run_neo4j_once(driver_reif, q.cypher_reified, q.params)),
            ("nebula", lambda q: run_nebula_once(neb_session, q.ngql, q.params)),
        ]

        print(f"=== LATENCY BENCHMARK (warmup={WARMUP_RUNS}, runs={MEASURED_RUNS}) ===")
        for q in WORKLOAD:
            print(f"\n[{q.qid}] {q.name}")
            for db_name, fn in targets:
                # Warm-up phase (results discarded)
                for _ in range(WARMUP_RUNS):
                    fn(q)

                # Measured phase
                times_ms = []
                row_count = 0
                for run_idx in range(1, MEASURED_RUNS + 1):
                    lat_ms, cnt = fn(q)
                    times_ms.append(lat_ms)
                    row_count = cnt
                    raw_rows.append([ts, db_name, q.qid, q.hops, run_idx, round(lat_ms, 4), cnt])

                arr = np.array(times_ms, dtype=float)
                p50 = float(np.percentile(arr, 50))
                p95 = float(np.percentile(arr, 95))
                p99 = float(np.percentile(arr, 99))
                mean = float(np.mean(arr))
                std = float(np.std(arr))
                min_v = float(np.min(arr))
                max_v = float(np.max(arr))

                summary_rows.append([
                    ts, db_name, q.qid, q.name, q.hops, MEASURED_RUNS, row_count,
                    round(p50, 3), round(p95, 3), round(p99, 3),
                    round(mean, 3), round(std, 3), round(min_v, 3), round(max_v, 3),
                ])
                print(f"  {db_name:14s} | rows={row_count:3d} | p50={p50:7.2f}ms | p99={p99:7.2f}ms | mean={mean:7.2f}±{std:5.2f}ms")

    # Save raw measurements and latency summaries.
    with RAW_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "db", "qid", "hops", "run", "latency_ms", "rows"])
        w.writerows(raw_rows)

    with SUMMARY_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([
            "timestamp", "db", "qid", "name", "hops", "runs", "rows",
            "p50_ms", "p95_ms", "p99_ms", "mean_ms", "std_ms", "min_ms", "max_ms",
        ])
        w.writerows(summary_rows)

    print(f"\nSaved raw latency data to     {RAW_CSV}")
    print(f"Saved latency summary data to {SUMMARY_CSV}")

    # 2. Multi-client throughput benchmark with Q2 (one session per thread for NebulaGraph)
    throughput_query: QueryDef = next(q for q in WORKLOAD if q.qid == "Q2")
    throughput_targets = [
        ("neo4j-edge", lambda q: run_neo4j_once(driver_edge, q.cypher_edge, q.params)),
        ("neo4j-reified", lambda q: run_neo4j_once(driver_reif, q.cypher_reified, q.params)),
        ("nebula", None),
    ]

    throughput_rows = []
    print(f"\n=== THROUGHPUT BENCHMARK (query={throughput_query.qid}, req/worker={REQUESTS_PER_WORKER}) ===")
    for db_name, fn in throughput_targets:
        for workers in CONCURRENCY_LEVELS:
            total_reqs = workers * REQUESTS_PER_WORKER

            def worker_task() -> float:
                t_start = time.perf_counter()
                if db_name == "nebula":
                    with neb_pool.session_context("root", "nebula") as thread_session:
                        res = thread_session.execute(f"USE {NEBULA_SPACE};")
                        if not res.is_succeeded():
                            raise RuntimeError(f"USE {NEBULA_SPACE} failed: {res.error_msg()}")
                        for _ in range(REQUESTS_PER_WORKER):
                            run_nebula_once(thread_session, throughput_query.ngql, throughput_query.params)
                else:
                    for _ in range(REQUESTS_PER_WORKER):
                        fn(throughput_query)
                return time.perf_counter() - t_start

            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futures = [ex.submit(worker_task) for _ in range(workers)]
                for fut in as_completed(futures):
                    fut.result()
            total_sec = time.perf_counter() - t0
            qps = total_reqs / total_sec

            throughput_rows.append([ts, db_name, throughput_query.qid, workers, total_reqs, round(total_sec, 4), round(qps, 2)])
            print(f"  {db_name:14s} | clients={workers:2d} | total={total_reqs:3d} | time={total_sec:6.2f}s | throughput={qps:7.2f} req/s")

    with THROUGHPUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "db", "qid", "clients", "total_requests", "elapsed_sec", "throughput_qps"])
        w.writerows(throughput_rows)

    print(f"\nSaved throughput data to      {THROUGHPUT_CSV}")

    driver_edge.close()
    driver_reif.close()
    neb_pool.close()


if __name__ == "__main__":
    benchmark_latency()