import sys
from pathlib import Path

from neo4j import GraphDatabase
from nebula3.gclient.net import ConnectionPool
from nebula3.Config import Config

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from queries import WORKLOAD

# Works with Neo4j
# Open a connection to Neo4j and execute a Cypher query, returning the results as a list of dictionaries.
def run_neo4j(uri: str, query: str, params: dict) -> list[dict]:
    """Execute a Cypher query against a Neo4j instance and return rows as dicts."""
    driver = GraphDatabase.driver(uri, auth=("neo4j", "password123"))
    with driver.session() as session:
        res = session.run(query, **params)
        rows = [dict(r) for r in res]
    driver.close()
    return rows

# Prepare parameters for Nebula 
def format_ngql_params(ngql: str, params: dict) -> str:
    """Substitute query parameters into an nGQL string literal."""
    q = ngql
    for k, v in params.items():
        if isinstance(v, str):
            q = q.replace(f"${k}", f'"{v}"')
        elif isinstance(v, bool):
            q = q.replace(f"${k}", "true" if v else "false")
        else:
            q = q.replace(f"${k}", str(v))
    return q

# Works with NebulaGraph
def run_nebula(pool: ConnectionPool, ngql: str, params: dict) -> list[dict]:
    """Execute an nGQL query against NebulaGraph and return rows as dicts."""
    q = format_ngql_params(ngql, params)
    with pool.session_context("root", "nebula") as session:
        res = session.execute(q)
        if not res.is_succeeded():
            raise RuntimeError(f"nGQL error: {res.error_msg()}\nQuery: {q}")
        cols = res.keys()
        rows = []
        for row_idx in range(res.row_size()):
            row_vals = res.row_values(row_idx)
            row_dict = {}
            for col_name, val in zip(cols, row_vals):
                if val.is_string():
                    row_dict[col_name] = val.as_string()
                elif val.is_int():
                    row_dict[col_name] = val.as_int()
                elif val.is_double():
                    row_dict[col_name] = round(val.as_double(), 4)
                elif val.is_bool():
                    row_dict[col_name] = val.as_bool()
                elif val.is_path():
                    row_dict[col_name] = len(val.as_path().relationships())
                else:
                    row_dict[col_name] = str(val)
            rows.append(row_dict)
    return rows


def main():
    config = Config()
    config.max_connection_pool_size = 4
    pool = ConnectionPool()
    assert pool.init([("127.0.0.1", 9669)], config), "Failed to connect to NebulaGraph"

    print("=== SANITY CHECK: COMPARING QUERY RESULTS ACROSS DATABASES ===")
    for q in WORKLOAD:
        r_edge = run_neo4j("bolt://127.0.0.1:7687", q.cypher_edge, q.params)
        r_reif = run_neo4j("bolt://127.0.0.1:7688", q.cypher_reified, q.params)
        r_neb = run_nebula(pool, q.ngql, q.params)

        print(f"\n[{q.qid}] {q.name}")
        print(f"  Neo4j-Edge    ({len(r_edge)} rows): {r_edge[:2]}")
        print(f"  Neo4j-Reified ({len(r_reif)} rows): {r_reif[:2]}")
        print(f"  NebulaGraph   ({len(r_neb)} rows): {r_neb[:2]}")

    pool.close()


if __name__ == "__main__":
    main()
