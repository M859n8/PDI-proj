"""Experiment 4 (part 2): 1-node NebulaGraph scaling comparison.

Spins up an isolated temporary 1-storage-node NebulaGraph cluster
(docker-compose.nebula1.yml on port 9670), extracts DDL directly from
scripts/load_nebula.sh, imports the same CSV dataset with partition_num=12 and
replica_factor=1, runs Q1-Q7 latency benchmarks, appends results to
results/nebula_scaling.csv with storage_nodes=1, and cleans up.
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

COMPOSE_FILE = "docker-compose.nebula1.yml"
NETWORK = "pdi-proj_nebula1-net"
CONSOLE_IMAGE = "vesoft/nebula-console:v3.8.0"
IMPORTER_IMAGE = "vesoft/nebula-importer:v3.4.0"
NEBULA_HOST = ("127.0.0.1", 9670)
LOAD_SCRIPT = Path("scripts/load_nebula.sh")
OUTPUT_CSV = Path("results/nebula_scaling.csv")

SPACE = "cti_scale_1node_p12_r1"
PARTITION_NUM = 12
REPLICA_FACTOR = 1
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


def run_cmd(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    """Run a shell command and return its result."""
    return subprocess.run(cmd, text=True, capture_output=True, check=check)


def run_console_ngql(ngql: str) -> str:
    """Run an nGQL command through the Nebula console."""
    cmd = [
        "docker", "run", "--rm", "-i",
        "--network", NETWORK,
        CONSOLE_IMAGE,
        "-addr", "nebula1-graphd", "-port", "9669",
        "-u", "root", "-p", "nebula",
    ]
    res = subprocess.run(cmd, input=ngql, text=True, capture_output=True, check=True)
    return res.stdout


def wait_for_graphd(timeout_sec: int = 60) -> None:
    """Wait until the temporary Nebula server responds."""
    print("Waiting for temporary 1-node nebula1-graphd...")
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            run_console_ngql("SHOW HOSTS;")
            print("  [OK] nebula1-graphd is ready.")
            return
        except subprocess.CalledProcessError:
            time.sleep(2)
    raise RuntimeError("Timed out waiting for nebula1-graphd.")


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


def build_schema_ngql() -> str:
    """Build commands to create the test graph space and schema."""
    ddl_stmts = extract_ddl_from_load_script()
    lines = [
        f"CREATE SPACE IF NOT EXISTS {SPACE} "
        f"(partition_num={PARTITION_NUM}, replica_factor={REPLICA_FACTOR}, vid_type=FIXED_STRING(256));",
        ":sleep 10;",
        f"USE {SPACE};",
        *ddl_stmts,
        ":sleep 15;",
    ]
    return "\n".join(lines) + "\n"


def run_import(yaml_template: Path) -> float:
    """Import processed CSV data and return the elapsed time."""
    text = yaml_template.read_text(encoding="utf-8")
    patched = re.sub(r"\bcti_graph\b", SPACE, text)
    # Point importer to nebula1-graphd inside the isolated network
    patched = re.sub(r"nebula-graphd", "nebula1-graphd", patched)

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
            raise RuntimeError(f"nebula-importer failed (exit={proc.returncode})")
        return elapsed
    finally:
        tmp_yaml.unlink(missing_ok=True)


def get_disk_mb() -> int:
    """Measure the temporary database's disk usage in megabytes."""
    # res = subprocess.run(
    #     "sudo du -sm volumes/nebula_1node/storaged0/nebula 2>/dev/null | awk '{print $1+0}'",
    #     shell=True, text=True, capture_output=True,
    # )
    res = subprocess.run(
        [
            "docker", "run", "--rm",
            "-v", f"{Path.cwd() / 'volumes'}:/v:ro",
            "alpine", "sh", "-c",
            "du -sm /v/nebula_1node/storaged0/nebula 2>/dev/null | awk '{print $1+0}'",
        ],
        text=True,
        capture_output=True,
    )
    try:
        return int(res.stdout.strip() or "0")
    except ValueError:
        return 0


def percentile(values: list[float], p: float) -> float:
    """Return the requested percentile from measured values."""
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def bench_queries() -> dict[str, dict[str, float]]:
    """Measure Q1-Q7 latency on the temporary database."""
    cfg = Config()
    cfg.max_connection_pool_size = 4
    pool = ConnectionPool()
    if not pool.init([NEBULA_HOST], cfg):
        raise RuntimeError(f"Failed to connect to 1-node NebulaGraph at {NEBULA_HOST}")

    results: dict[str, dict[str, float]] = {}
    try:
        with pool.session_context("root", "nebula") as session:
            session.execute(f"USE {SPACE};")
            for q in qmod.WORKLOAD:
                ngql = re.sub(r"\bUSE\s+cti_graph\s*;", f"USE {SPACE};", q.ngql)
                ngql = format_ngql_params(ngql, getattr(q, "params", {}) or {})
                for _ in range(WARMUP_RUNS):
                    session.execute(ngql)

                lat_ms = []
                for _ in range(MEASURED_RUNS):
                    t0 = time.perf_counter()
                    res = session.execute(ngql)
                    dt = (time.perf_counter() - t0) * 1000.0
                    if not res.is_succeeded():
                        raise RuntimeError(f"[{SPACE} {q.qid}] nGQL error: {res.error_msg()}")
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

    try:
        # Start the temporary cluster and prepare its schema.
        print("\n=== Starting temporary 1-node NebulaGraph cluster ===")
        run_cmd(["docker", "compose", "-f", COMPOSE_FILE, "up", "-d"])
        wait_for_graphd()

        print("  1. Registering single storage node...")
        run_console_ngql('ADD HOSTS "nebula1-storaged0":9779;')
        time.sleep(5)

        print("  2. Creating space & schema (p12_r1)...")
        run_console_ngql(build_schema_ngql())

        print("  3. Running bulk import...")
        load_sec = run_import(yaml_template)
        print(f"     Import time: {load_sec:.3f}s")

        # Measure disk usage and query latency.
        time.sleep(3)
        disk_mb = get_disk_mb()
        print(f"     Disk size  : {disk_mb} MB")

        print("  4. Running Q1-Q7 query latency benchmark...")
        q_stats = bench_queries()

        # Append measurements to the scaling results.
        header = [
            "config", "partition_num", "replica_factor", "storage_nodes",
            "load_time_sec", "disk_mb", "query", "p50_ms", "p99_ms", "mean_ms",
            "timestamp_utc",
        ]
        write_header = not OUTPUT_CSV.exists()
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        with OUTPUT_CSV.open("a", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            if write_header:
                writer.writerow(header)
            for q_name, stats in q_stats.items():
                writer.writerow([
                    "1node_p12_r1", PARTITION_NUM, REPLICA_FACTOR, 1,
                    round(load_sec, 3), disk_mb,
                    q_name, stats["p50_ms"], stats["p99_ms"], stats["mean_ms"],
                    ts,
                ])

        print(f"\nAppended 1-node scaling results to {OUTPUT_CSV}")
    finally:
        # Always stop and remove the temporary cluster.
        print("\n=== Cleaning up temporary 1-node NebulaGraph cluster ===")
        subprocess.run(["docker", "compose", "-f", COMPOSE_FILE, "down", "-v"], check=False)
        # subprocess.run(["sudo", "rm", "-rf", "volumes/nebula_1node"], check=False)
        subprocess.run(
            [
                "docker", "run", "--rm",
                "-v", f"{Path.cwd() / 'volumes'}:/v",
                "alpine", "sh", "-c",
                "rm -rf /v/nebula_1node",
            ],
            check=False,
        )


if __name__ == "__main__":
    main()