"""Experiment 1a: Bulk import (3 clean runs per DB/model)
Run clean bulk-import iterations for Neo4j and NebulaGraph and print summary stats.
Outputs results to results/loading_stats.csv 
    and agregated summary to results/bulk_import_summary.csv.
"""

import csv
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, stdev

RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
STATS_CSV = Path("results/loading_stats.csv")
SUMMARY_CSV = Path("results/bulk_import_summary.csv")


def run_cmd(cmd: list[str]) -> None:
    # print(f"$ {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def print_summary() -> None:
    if not STATS_CSV.exists():
        print(f"No stats file found at {STATS_CSV}")
        return

    grouped_time: dict[tuple[str, str], list[float]] = defaultdict(list)
    grouped_disk: dict[tuple[str, str], list[float]] = defaultdict(list)

    with STATS_CSV.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["method"] != "bulk":
                continue
            key = (row["db"], row["model"])
            grouped_time[key].append(float(row["time_sec"]))
            grouped_disk[key].append(float(row["disk_mb"]))

    print("\n=== BULK IMPORT SUMMARY (last runs) ===")
    summary_rows = []
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    for key in sorted(grouped_time):
        times = grouped_time[key][-RUNS:]
        disks = grouped_disk[key][-RUNS:]
        t_std = stdev(times) if len(times) > 1 else 0.0
        d_mean = mean(disks)
        summary_rows.append(
            {
                "db": key[0],
                "model": key[1],
                "method": "bulk",
                "measurement_count": len(times),
                "time_mean_sec": mean(times),
                "time_stddev_sec": t_std,
                "time_min_sec": min(times),
                "time_max_sec": max(times),
                "disk_mean_mb": d_mean,
                "generated_at_utc": generated_at,
            }
        )
        print(
            f"  {key[0]:6s} | {key[1]:7s} | n={len(times)} "
            f"| time={mean(times):6.2f} ± {t_std:4.2f} s "
            f"(min={min(times):.2f}, max={max(times):.2f}) "
            f"| disk={d_mean:6.1f} MB"
        )

    fieldnames = [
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
    ]
    SUMMARY_CSV.parent.mkdir(parents=True, exist_ok=True)
    write_header = not SUMMARY_CSV.exists() or SUMMARY_CSV.stat().st_size == 0
    with SUMMARY_CSV.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()
        writer.writerows(summary_rows)
    print(f"Saved bulk import summary to {SUMMARY_CSV}")


def main() -> None:
    print(f"=== Running {RUNS} clean bulk-import iterations ===")
    for i in range(1, RUNS + 1):
        print(f"\n========== ITERATION {i}/{RUNS} ==========")
        run_cmd(["./scripts/load_neo4j.sh"])
        run_cmd(
            [
                "docker", "compose", "stop",
                "nebula-graphd", "nebula-storaged0", "nebula-storaged1", "nebula-storaged2",
            ]
        )
        # run_cmd(["bash", "-c", "sudo rm -rf volumes/nebula/storaged*/nebula/*"])
        run_cmd(
            [
                "docker", "run", "--rm",
                "-v", f"{Path.cwd() / 'volumes'}:/v",
                "alpine", "sh", "-c",
                "rm -rf /v/nebula/storaged*/nebula/*",
            ]
        )
        run_cmd(["./scripts/load_nebula.sh", "--clean"])

    print_summary()


if __name__ == "__main__":
    main()