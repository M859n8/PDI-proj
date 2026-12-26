"""Run the incremental loading benchmark with warm-up and write a summary CSV.

Executes optional untimed warm-up run(s), then runs benchmark_incremental.py
functions (default: 3 timed runs), appends each timed run to
results/loading_stats.csv, and writes aggregated statistics to
results/incremental_import_summary.csv matching bulk_import_summary.csv:
  db,model,method,measurement_count,time_mean_sec,time_stddev_sec,time_min_sec,time_max_sec,disk_mean_mb,generated_at_utc
"""

import argparse
import csv
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

from neo4j import GraphDatabase
from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import src.benchmarks.benchmark_incremental as bi

SUMMARY_CSV = Path("results/incremental_import_summary.csv")


def check_connections() -> None:
    """Verify all three databases are reachable before any run."""
    print("Checking database connectivity...")
    for label, uri in [("Neo4j-Edge", bi.NEO4J_EDGE_URI), ("Neo4j-Reified", bi.NEO4J_REIFIED_URI)]:
        driver = GraphDatabase.driver(uri, auth=bi.NEO4J_AUTH)
        try:
            driver.verify_connectivity()
            print(f"  [OK] {label} ({uri})")
        finally:
            driver.close()

    cfg = Config()
    cfg.max_connection_pool_size = 2
    pool = ConnectionPool()
    if not pool.init([bi.NEBULA_HOST], cfg):
        raise RuntimeError(f"Failed to connect to NebulaGraph at {bi.NEBULA_HOST}")
    try:
        with pool.session_context("root", "nebula") as session:
            res = session.execute(f"USE {bi.NEBULA_SPACE};")
            if not res.is_succeeded():
                raise RuntimeError(f"NebulaGraph USE {bi.NEBULA_SPACE} failed: {res.error_msg()}")
        print(f"  [OK] NebulaGraph ({bi.NEBULA_HOST[0]}:{bi.NEBULA_HOST[1]}, space={bi.NEBULA_SPACE})")
    finally:
        pool.close()


def run_warmup(records: list[dict], warmup_runs: int) -> None:
    """Run untimed warm-up iterations to warm query plans, JVM JIT, and DB caches."""
    if warmup_runs <= 0:
        return
    print(f"\n=== WARM-UP ({warmup_runs} untimed run(s), {len(records)} CVEs) ===")
    for i in range(1, warmup_runs + 1):
        print(f"  Warm-up {i}/{warmup_runs}: Neo4j-Edge...", flush=True)
        bi.bench_neo4j_edge(records, cleanup=True)
        print(f"  Warm-up {i}/{warmup_runs}: Neo4j-Reified...", flush=True)
        bi.bench_neo4j_reified(records, cleanup=True)
        print(f"  Warm-up {i}/{warmup_runs}: NebulaGraph...", flush=True)
        bi.bench_nebula(records, cleanup=True)
    print("  Warm-up complete (not recorded).")


def write_summary(measurements: dict[tuple[str, str], list[float]]) -> None:
    """Write aggregated summary CSV with the exact schema of bulk_import_summary.csv."""
    SUMMARY_CSV.parent.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    rows = []
    for (db, model) in sorted(measurements.keys()):
        times = measurements[(db, model)]
        mean_t = statistics.mean(times)
        std_t = statistics.stdev(times) if len(times) > 1 else 0.0
        rows.append([
            db,
            model,
            "incremental",
            len(times),
            mean_t,
            std_t,
            min(times),
            max(times),
            0.0,
            generated_at,
        ])

    with SUMMARY_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "db",
            "model",
            "method",
            "measurement_count",
            "time_mean_sec",
            "time_stddev_sec",
            "time_min_sec",
            "time_max_sec",
            "disk_mean_mb",
            "generated_at_utc",
        ])
        writer.writerows(rows)

    print(f"\n=== SUMMARY WRITTEN TO {SUMMARY_CSV} ===")
    for row in rows:
        db, model, _, n, mean_t, std_t, min_t, max_t, _, _ = row
        rate = bi.NUM_RECORDS / mean_t if mean_t > 0 else 0.0
        print(
            f"  {db}/{model:7s} | n={n} | mean={mean_t:.3f}s ± {std_t:.3f}s "
            f"(min={min_t:.3f}s, max={max_t:.3f}s) | {rate:,.1f} CVEs/s"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run incremental loading benchmark with warm-up")
    parser.add_argument("--runs", type=int, default=3, help="Number of timed runs (default: 3)")
    parser.add_argument("--warmup", type=int, default=1, help="Number of untimed warm-up runs (default: 1)")
    args = parser.parse_args()

    check_connections()
    records = bi.generate_batch(bi.NUM_RECORDS)

    run_warmup(records, args.warmup)

    measurements: dict[tuple[str, str], list[float]] = {
        ("neo4j", "edge"): [],
        ("neo4j", "reified"): [],
        ("nebula", "edge"): [],
    }

    print(
        f"\n=== INCREMENTAL LOADING BENCHMARK "
        f"({args.runs} timed runs, {bi.NUM_RECORDS} CVEs, batch={bi.BATCH_SIZE}) ==="
    )

    for run_idx in range(1, args.runs + 1):
        print(f"\n--- Run {run_idx}/{args.runs} ---")

        t_edge = bi.bench_neo4j_edge(records, cleanup=True)
        bi.append_stat("neo4j", "edge", "incremental", bi.NUM_RECORDS, bi.NUM_RECORDS, t_edge)
        measurements[("neo4j", "edge")].append(t_edge)
        print(f"  Neo4j-Edge    : {t_edge:.3f}s ({bi.NUM_RECORDS / t_edge:,.1f} CVEs/s)")

        t_reif = bi.bench_neo4j_reified(records, cleanup=True)
        bi.append_stat("neo4j", "reified", "incremental", bi.NUM_RECORDS * 2, bi.NUM_RECORDS * 3, t_reif)
        measurements[("neo4j", "reified")].append(t_reif)
        print(f"  Neo4j-Reified : {t_reif:.3f}s ({bi.NUM_RECORDS / t_reif:,.1f} CVEs/s)")

        t_neb = bi.bench_nebula(records, cleanup=True)
        bi.append_stat("nebula", "edge", "incremental", bi.NUM_RECORDS, bi.NUM_RECORDS, t_neb)
        measurements[("nebula", "edge")].append(t_neb)
        print(f"  NebulaGraph   : {t_neb:.3f}s ({bi.NUM_RECORDS / t_neb:,.1f} CVEs/s)")

    write_summary(measurements)
    print(f"Raw runs appended to {bi.STATS_CSV}")


if __name__ == "__main__":
    main()
