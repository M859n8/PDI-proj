"""Experiment 4: NebulaGraph scaling benchmark.

Tests different (partition_num, replica_factor) configurations on the running
3-node NebulaGraph cluster without modifying the main `cti_graph` space.
Extracts CREATE TAG / EDGE / INDEX DDL directly from scripts/load_nebula.sh.
Outputs results to results/nebula_scaling.csv.
"""

import csv
import re
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import queries as qmod

NETWORK = "pdi-proj_cti-net"
CONSOLE_IMAGE = "vesoft/nebula-console:v3.8.0"
IMPORTER_IMAGE = "vesoft/nebula-importer:v3.4.0"
NEBULA_HOST = ("127.0.0.1", 9669)
LOAD_SCRIPT = Path("scripts/load_nebula.sh")
OUTPUT_CSV = Path("results/nebula_scaling.csv")

CONFIGS = [
    ("p6_r1", 6, 1),
    ("p12_r1", 12, 1),
    ("p24_r1", 24, 1),
    ("p12_r3", 12, 3),
]

WARMUP_RUNS = 3
MEASURED_RUNS = 15


def find_importer_yaml() -> Path:
    """Check that the importer config exists in scripts/."""
    path = Path("scripts/nebula_import.yaml")
    if not path.is_file():
        raise FileNotFoundError(f"Importer config not found: {path}")
    return path


def format_ngql_params(ngql: str, params: dict) -> str:
    """Fill query parameters into an nGQL string."""
    q = ngql
    for k, v in params.items():
        if isinstance(v, str):
            q = q.replace(f"${k}", f'"{v}"')
        elif isinstance(v, bool):
            q = q.replace(f"${k}", "true" if v else "false")
        else:
            q = q.replace(f"${k}", str(v))
    return q


def run_console_ngql(ngql: str) -> str:
    """Run an nGQL command through the Nebula console."""
    cmd = [
        "docker", "run", "--rm", "-i",
        "--network", NETWORK,
        CONSOLE_IMAGE,
        "-addr", "nebula-graphd", "-port", "9669",
        "-u", "root", "-p", "nebula",
    ]
    res = subprocess.run(cmd, input=ngql, text=True, capture_output=True, check=True)
    return res.stdout


def extract_ddl_from_load_script() -> list[str]:
    """Read schema commands from the Nebula load script."""
    if not LOAD_SCRIPT.exists():
        raise FileNotFoundError(f"{LOAD_SCRIPT} not found.")
    text = LOAD_SCRIPT.read_text(encoding="utf-8")
    pattern = re.compile(
        r"^\s*(CREATE\s+(?:TAG|EDGE)(?:\s+INDEX)?\b[^;]*;)",
        re.IGNORECASE | re.MULTILINE,
    )
    stmts = [" ".join(m.group(1).split()) for m in pattern.finditer(text)]
    if not stmts:
        raise RuntimeError(
            f"No CREATE TAG/EDGE/INDEX statements found in {LOAD_SCRIPT}."
        )
    return stmts


def build_schema_ngql(space: str, partition_num: int, replica_factor: int) -> str:
    """Build commands to create a configured graph space."""
    ddl_stmts = extract_ddl_from_load_script()
    lines = [
        f"CREATE SPACE IF NOT EXISTS {space} "
        f"(partition_num={partition_num}, replica_factor={replica_factor}, vid_type=FIXED_STRING(256));",
        ":sleep 10;",
        f"USE {space};",
        *ddl_stmts,
        ":sleep 15;",
    ]
    return "\n".join(lines) + "\n"


def get_space_disk_mb(space: str) -> int:
    """Measure a graph space's disk usage in megabytes."""
    out = run_console_ngql(f"DESCRIBE SPACE {space};")
    space_id = None
    for line in out.splitlines():
        m = re.match(r"^\|\s*(\d+)\s*\|", line.strip())
        if m:
            space_id = m.group(1)
            break
    if not space_id:
        return 0
    # cmd = (
    #     f"sudo du -sm volumes/nebula/storaged*/nebula/{space_id} 2>/dev/null "
    #     f"| awk '{{sum+=$1}} END {{print sum+0}}'"
    # )
    # res = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    cmd = [
        "docker", "run", "--rm",
        "-v", f"{Path.cwd() / 'volumes'}:/v:ro",
        "alpine", "sh", "-c",
        f"du -sm /v/nebula/storaged*/nebula/{space_id} 2>/dev/null "
        f"| awk '{{sum+=$1}} END {{print sum+0}}'",
    ]
    res = subprocess.run(cmd, text=True, capture_output=True)
    try:
        return int(res.stdout.strip() or "0")
    except ValueError:
        return 0


def run_import(yaml_template: Path, space: str) -> float:
    """Import processed CSV data and return the elapsed time."""
    text = yaml_template.read_text(encoding="utf-8")
    patched = re.sub(r"\bcti_graph\b", space, text)

    data_dir = Path("data/processed/nebula_ready").resolve()
    if not data_dir.exists():
        data_dir = Path("data/processed").resolve()

    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as tmp:
        tmp.write(patched)
        tmp_yaml = Path(tmp.name)

    try:
        cmd = [
            "docker", "run", "--rm",
            "--network", NETWORK,
            "-v", f"{tmp_yaml}:/config.yaml:ro",
            "-v", f"{data_dir}:/data",
            IMPORTER_IMAGE,
            "--config", "/config.yaml",
        ]
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, text=True, capture_output=True)
        elapsed = time.perf_counter() - t0
        if proc.returncode != 0:
            print(proc.stdout[-1500:])
            print(proc.stderr[-1500:])
            raise RuntimeError(f"nebula-importer failed for {space} (exit={proc.returncode})")
        return elapsed
    finally:
        tmp_yaml.unlink(missing_ok=True)


def percentile(values: list[float], p: float) -> float:
    """Return the requested percentile from measured values."""
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def bench_queries(space: str) -> dict[str, dict[str, float]]:
    """Measure query latency for one graph space."""
    cfg = Config()
    cfg.max_connection_pool_size = 4
    pool = ConnectionPool()
    if not pool.init([NEBULA_HOST], cfg):
        raise RuntimeError(f"Failed to connect to NebulaGraph at {NEBULA_HOST}")

    results: dict[str, dict[str, float]] = {}
    try:
        with pool.session_context("root", "nebula") as session:
            session.execute(f"USE {space};")
            for q in qmod.WORKLOAD:
                ngql = re.sub(r"\bUSE\s+cti_graph\s*;", f"USE {space};", q.ngql)
                ngql = format_ngql_params(ngql, getattr(q, "params", {}) or {})
                for _ in range(WARMUP_RUNS):
                    session.execute(ngql)

                lat_ms = []
                for _ in range(MEASURED_RUNS):
                    t0 = time.perf_counter()
                    res = session.execute(ngql)
                    dt = (time.perf_counter() - t0) * 1000.0
                    if not res.is_succeeded():
                        raise RuntimeError(f"[{space} {q.qid}] nGQL error: {res.error_msg()}")
                    lat_ms.append(dt)

                results[q.qid] = {
                    "p50_ms": round(percentile(lat_ms, 50), 2),
                    "p99_ms": round(percentile(lat_ms, 99), 2),
                    "mean_ms": round(statistics.mean(lat_ms), 2),
                }
                print(
                    f"    {q.qid:4s} | p50={results[q.qid]['p50_ms']:7.2f}ms "
                    f"| p99={results[q.qid]['p99_ms']:7.2f}ms "
                    f"| mean={results[q.qid]['mean_ms']:7.2f}ms"
                )
    finally:
        pool.close()
    return results


def main() -> None:
    # Prepare the importer config and output file.
    yaml_template = find_importer_yaml()
    print(f"Using importer config: {yaml_template}")
    ddl_count = len(extract_ddl_from_load_script())
    print(f"Extracted {ddl_count} DDL statements from {LOAD_SCRIPT}")
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    header = [
        "config", "partition_num", "replica_factor", "storage_nodes",
        "load_time_sec", "disk_mb", "query", "p50_ms", "p99_ms", "mean_ms",
        "timestamp_utc",
    ]
    write_header = not OUTPUT_CSV.exists() or OUTPUT_CSV.stat().st_size == 0

    with OUTPUT_CSV.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(header)

        # Create, import, and measure each scaling configuration.
        for label, part_num, rep_factor in CONFIGS:
            space = f"cti_scale_{label}"
            print(f"\n=== [{label}] space={space} | partitions={part_num} | replicas={rep_factor} ===")

            print("  1. Creating space & schema...")
            run_console_ngql(f"DROP SPACE IF EXISTS {space};")
            time.sleep(5)
            run_console_ngql(build_schema_ngql(space, part_num, rep_factor))

            print("  2. Running bulk import...")
            load_sec = run_import(yaml_template, space)
            print(f"     Import time: {load_sec:.3f}s")

            time.sleep(3)
            disk_mb = get_space_disk_mb(space)
            print(f"     Disk size  : {disk_mb} MB")

            print("  3. Running query latency benchmark...")
            q_stats = bench_queries(space)

            # Save measurements before dropping the temporary space.
            ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            for q_name, stats in q_stats.items():
                writer.writerow([
                    label, part_num, rep_factor, 3,
                    round(load_sec, 3), disk_mb,
                    q_name, stats["p50_ms"], stats["p99_ms"], stats["mean_ms"],
                    ts,
                ])
            f.flush()

            print(f"  4. Dropping temporary space {space}...")
            run_console_ngql(f"DROP SPACE IF EXISTS {space};")

    print(f"\nDone! Scaling results saved to {OUTPUT_CSV}")


if __name__ == "__main__":
    main()