"""Incremental (batched live transaction) loading benchmark.

Inserts synthetic CVE nodes and HAS_WEAKNESS edges into:
  - Neo4j (edge properties model)
  - Neo4j (reified statements model)
  - NebulaGraph (edge properties model)

Appends timing rows to results/loading_stats.csv using the unified schema:
  db,model,method,vertices,edges,time_sec,disk_mb,timestamp
"""

import csv
import time
from datetime import datetime, timezone
from pathlib import Path

from neo4j import GraphDatabase
from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool

STATS_CSV = Path("results/loading_stats.csv")
NUM_RECORDS = 5000
BATCH_SIZE = 500
PREFIX = "CVE-BENCH-INC-"
DEFAULT_CWE = "CWE-79"
DEFAULT_SOURCE = "benchmark"

NEO4J_AUTH = ("neo4j", "password123")
NEO4J_EDGE_URI = "bolt://127.0.0.1:7687"
NEO4J_REIFIED_URI = "bolt://127.0.0.1:7688"
NEBULA_HOST = ("127.0.0.1", 9669)
NEBULA_SPACE = "cti_graph"


def generate_batch(n: int) -> list[dict]:
    """Generate n synthetic CVE records with provenance metadata."""
    return [
        {
            "cve_id": f"{PREFIX}{i:06d}",
            "cvss_score": round(5.0 + (i % 50) / 10.0, 1),
            "is_kev": (i % 20 == 0),
            "published": "2026-12-01",
            "description": f"Synthetic benchmark CVE record {i}",
            "cwe_id": DEFAULT_CWE,
            "stmt_id": f"STMT-BENCH-INC-{i:06d}",
            "source": DEFAULT_SOURCE,
            "confidence": 0.9,
            "validated": False,
        }
        for i in range(n)
    ]


def append_stat(db: str, model: str, method: str, vertices: int, edges: int, time_sec: float, disk_mb: float = 0.0) -> None:
    """Append a single measurement row to results/loading_stats.csv."""
    STATS_CSV.parent.mkdir(parents=True, exist_ok=True)
    write_header = not STATS_CSV.exists() or STATS_CSV.stat().st_size == 0
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with STATS_CSV.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(["db", "model", "method", "vertices", "edges", "time_sec", "disk_mb", "timestamp"])
        writer.writerow([db, model, method, vertices, edges, round(time_sec, 4), round(disk_mb, 2), ts])


def bench_neo4j_edge(records: list[dict], cleanup: bool = True) -> float:
    """Measure incremental batched inserts into Neo4j (edge properties model)."""
    driver = GraphDatabase.driver(NEO4J_EDGE_URI, auth=NEO4J_AUTH)
    cypher = """
        UNWIND $batch AS row
        MATCH (w:CWE {cwe_id: row.cwe_id})
        MERGE (c:CVE {cve_id: row.cve_id})
        SET c.cvss_score = row.cvss_score,
            c.is_kev = row.is_kev,
            c.published = row.published,
            c.description = row.description
        MERGE (c)-[r:HAS_WEAKNESS]->(w)
        SET r.source = row.source,
            r.confidence = row.confidence,
            r.validated = row.validated
    """
    t0 = time.perf_counter()
    with driver.session() as session:
        for i in range(0, len(records), BATCH_SIZE):
            batch = records[i : i + BATCH_SIZE]
            session.execute_write(lambda tx, b=batch: tx.run(cypher, batch=b).consume())
    elapsed = time.perf_counter() - t0

    if cleanup:
        with driver.session() as session:
            session.run("MATCH (c:CVE) WHERE c.cve_id STARTS WITH $prefix DETACH DELETE c", prefix=PREFIX).consume()
    driver.close()
    return elapsed


def bench_neo4j_reified(records: list[dict], cleanup: bool = True) -> float:
    """Measure incremental batched inserts into Neo4j (reified statements model)."""
    driver = GraphDatabase.driver(NEO4J_REIFIED_URI, auth=NEO4J_AUTH)
    cypher = """
        UNWIND $batch AS row
        MATCH (w:CWE {cwe_id: row.cwe_id})
        MERGE (src:Source {source_id: row.source})
        MERGE (c:CVE {cve_id: row.cve_id})
        SET c.cvss_score = row.cvss_score,
            c.is_kev = row.is_kev,
            c.published = row.published,
            c.description = row.description
        CREATE (st:Statement {
            stmt_id: row.stmt_id,
            confidence: row.confidence,
            validated: row.validated
        })
        CREATE (st)-[:SUBJECT]->(c)
        CREATE (st)-[:OBJECT]->(w)
        CREATE (st)-[:SUPPORTED_BY]->(src)
    """
    t0 = time.perf_counter()
    with driver.session() as session:
        for i in range(0, len(records), BATCH_SIZE):
            batch = records[i : i + BATCH_SIZE]
            session.execute_write(lambda tx, b=batch: tx.run(cypher, batch=b).consume())
    elapsed = time.perf_counter() - t0

    if cleanup:
        with driver.session() as session:
            session.run("MATCH (st:Statement) WHERE st.stmt_id STARTS WITH 'STMT-BENCH-INC-' DETACH DELETE st").consume()
            session.run("MATCH (c:CVE) WHERE c.cve_id STARTS WITH $prefix DETACH DELETE c", prefix=PREFIX).consume()
            session.run("MATCH (s:Source {source_id: $src}) WHERE NOT (s)--() DELETE s", src=DEFAULT_SOURCE).consume()
    driver.close()
    return elapsed


def bench_nebula(records: list[dict], cleanup: bool = True) -> float:
    """Measure incremental batched inserts into NebulaGraph (edge properties model)."""
    config = Config()
    config.max_connection_pool_size = 4
    pool = ConnectionPool()
    if not pool.init([NEBULA_HOST], config):
        raise RuntimeError("Failed to connect to NebulaGraph")

    t0 = time.perf_counter()
    with pool.session_context("root", "nebula") as session:
        session.execute(f"USE {NEBULA_SPACE};")
        for i in range(0, len(records), BATCH_SIZE):
            batch = records[i : i + BATCH_SIZE]
            v_values = ", ".join(
                f'"{r["cve_id"]}": ({r["cvss_score"]}, {"true" if r["is_kev"] else "false"}, "{r["published"]}", "{r["description"]}")'
                for r in batch
            )
            e_values = ", ".join(
                f'"{r["cve_id"]}" -> "{r["cwe_id"]}": ("{r["source"]}", {r["confidence"]}, {"true" if r["validated"] else "false"})'
                for r in batch
            )
            res_v = session.execute(f"INSERT VERTEX CVE(cvss_score, is_kev, published, description) VALUES {v_values};")
            if not res_v.is_succeeded():
                raise RuntimeError(f"Nebula INSERT VERTEX failed: {res_v.error_msg()}")
            res_e = session.execute(f"INSERT EDGE HAS_WEAKNESS(source, confidence, validated) VALUES {e_values};")
            if not res_e.is_succeeded():
                raise RuntimeError(f"Nebula INSERT EDGE failed: {res_e.error_msg()}")
    elapsed = time.perf_counter() - t0

    if cleanup:
        with pool.session_context("root", "nebula") as session:
            session.execute(f"USE {NEBULA_SPACE};")
            for i in range(0, len(records), BATCH_SIZE):
                batch = records[i : i + BATCH_SIZE]
                vids = ", ".join(f'"{r["cve_id"]}"' for r in batch)
                session.execute(f"DELETE VERTEX {vids} WITH EDGE;")
    pool.close()
    return elapsed


def main() -> None:
    records = generate_batch(NUM_RECORDS)
    print(f"=== INCREMENTAL LOADING BENCHMARK ({NUM_RECORDS} CVEs, batch={BATCH_SIZE}) ===")

    t_edge = bench_neo4j_edge(records)
    append_stat("neo4j", "edge", "incremental", NUM_RECORDS, NUM_RECORDS, t_edge)
    print(f"  Neo4j-Edge    : {t_edge:.3f}s ({NUM_RECORDS / t_edge:,.1f} CVEs/s)")

    t_reif = bench_neo4j_reified(records)
    append_stat("neo4j", "reified", "incremental", NUM_RECORDS * 2, NUM_RECORDS * 3, t_reif)
    print(f"  Neo4j-Reified : {t_reif:.3f}s ({NUM_RECORDS / t_reif:,.1f} CVEs/s)")

    t_neb = bench_nebula(records)
    append_stat("nebula", "edge", "incremental", NUM_RECORDS, NUM_RECORDS, t_neb)
    print(f"  NebulaGraph   : {t_neb:.3f}s ({NUM_RECORDS / t_neb:,.1f} CVEs/s)")

    print(f"\nResults appended to {STATS_CSV}")


if __name__ == "__main__":
    main()
