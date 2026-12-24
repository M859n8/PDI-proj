from dataclasses import dataclass
from typing import Any


@dataclass
class QueryDef:
    qid: str
    name: str
    hops: int
    description: str
    cypher_edge: str
    cypher_reified: str
    ngql: str
    params: dict[str, Any]


# Sample parameters taken from the actual dataset
SAMPLE_PRODUCTS = [
    "apache:log4j",
    "microsoft:windows_10",
    "openssl:openssl",
    "linux:linux_kernel",
    "google:chrome",
]

SAMPLE_VENDORS = ["microsoft", "apache", "google", "oracle", "cisco"]

SAMPLE_CVES = [
    "CVE-2021-44228",
    "CVE-2017-0144",
    "CVE-2014-0160",
    "CVE-2023-23397",
    "CVE-2020-1472",
]

WORKLOAD: list[QueryDef] = [
    # Q1: 1-hop traversal - top CVEs affecting a product
    QueryDef(
        qid="Q1",
        name="1-hop: Product CVEs",
        hops=1,
        description="Find top-20 critical CVEs affecting a given product",
        cypher_edge="""
            MATCH (c:CVE)-[:AFFECTS]->(p:Product {product_id: $product_id})
            RETURN c.cve_id AS cve, c.cvss_score AS score
            ORDER BY score DESC, cve ASC LIMIT 20
        """,
        cypher_reified="""
            MATCH (c:CVE)-[:AFFECTS]->(p:Product {product_id: $product_id})
            RETURN c.cve_id AS cve, c.cvss_score AS score
            ORDER BY score DESC, cve ASC LIMIT 20
        """,
        ngql="""
            USE cti_graph;
            GO FROM $product_id OVER AFFECTS REVERSELY
            YIELD src(edge) AS cve
            | FETCH PROP ON CVE $-.cve YIELD id(vertex) AS cve, CVE.cvss_score AS score
            | ORDER BY $-.score DESC, $-.cve ASC | LIMIT 20;
        """,
        params={"product_id": "apache:log4j"},
    ),

    # Q2: 2-hop traversal with provenance filter (validated=true or confidence > 0.8)
    QueryDef(
        qid="Q2",
        name="2-hop: Provenance-filtered CWEs",
        hops=2,
        description="Weaknesses (CWE) for a product filtered by provenance (validated=true or confidence > 0.8)",
        cypher_edge="""
            MATCH (c:CVE)-[:AFFECTS]->(p:Product {product_id: $product_id}),
                  (c)-[w:HAS_WEAKNESS]->(cwe:CWE)
            WHERE w.validated = true OR w.confidence > 0.8
            RETURN cwe.cwe_id AS cwe, count(DISTINCT c) AS cnt
            ORDER BY cnt DESC, cwe ASC LIMIT 10
        """,
        cypher_reified="""
            MATCH (c:CVE)-[:AFFECTS]->(p:Product {product_id: $product_id}),
                  (st:Statement)-[:SUBJECT]->(c),
                  (st)-[:OBJECT]->(cwe:CWE)
            WHERE st.validated = true OR st.confidence > 0.8
            RETURN cwe.cwe_id AS cwe, count(DISTINCT c) AS cnt
            ORDER BY cnt DESC, cwe ASC LIMIT 10
        """,
        ngql="""
            USE cti_graph;
            GO FROM $product_id OVER AFFECTS REVERSELY
            YIELD src(edge) AS cve
            | GO FROM $-.cve OVER HAS_WEAKNESS
              WHERE properties(edge).validated == true OR properties(edge).confidence > 0.8
              YIELD $-.cve AS cve, dst(edge) AS cwe
            | YIELD $-.cwe AS cwe, count(DISTINCT $-.cve) AS cnt
            | ORDER BY $-.cnt DESC, $-.cwe ASC | LIMIT 10;
        """,
        params={"product_id": "linux:linux_kernel"},
    ),

    # Q3: 2-hop traversal without provenance filter (includes all ML predictions)
    QueryDef(
        qid="Q3",
        name="2-hop: All CWEs (incl. ML)",
        hops=2,
        description="All weaknesses (CWE) for a product including all ML-predicted links",
        cypher_edge="""
            MATCH (c:CVE)-[:AFFECTS]->(p:Product {product_id: $product_id}),
                  (c)-[:HAS_WEAKNESS]->(cwe:CWE)
            RETURN cwe.cwe_id AS cwe, count(DISTINCT c) AS cnt
            ORDER BY cnt DESC, cwe ASC LIMIT 10
        """,
        cypher_reified="""
            MATCH (c:CVE)-[:AFFECTS]->(p:Product {product_id: $product_id}),
                  (st:Statement)-[:SUBJECT]->(c),
                  (st)-[:OBJECT]->(cwe:CWE)
            RETURN cwe.cwe_id AS cwe, count(DISTINCT c) AS cnt
            ORDER BY cnt DESC, cwe ASC LIMIT 10
        """,
        ngql="""
            USE cti_graph;
            GO FROM $product_id OVER AFFECTS REVERSELY
            YIELD src(edge) AS cve
            | GO FROM $-.cve OVER HAS_WEAKNESS
              YIELD $-.cve AS cve, dst(edge) AS cwe
            | YIELD $-.cwe AS cwe, count(DISTINCT $-.cve) AS cnt
            | ORDER BY $-.cnt DESC, $-.cwe ASC | LIMIT 10;
        """,
        params={"product_id": "linux:linux_kernel"},
    ),

    # Q4: 4-hop end-to-end traversal: Product <- CVE -> CWE -> CAPEC -> Technique
    QueryDef(
        qid="Q4",
        name="4-hop: Product to ATT&CK Techniques",
        hops=4,
        description="MITRE ATT&CK techniques reachable through vulnerabilities of a given product",
        cypher_edge="""
            MATCH (p:Product {product_id: $product_id})<-[:AFFECTS]-(c:CVE)
                  -[w:HAS_WEAKNESS]->(cwe:CWE)
                  -[:EXPLOITED_BY]->(cap:CAPEC)
                  -[:MAPS_TO]->(t:Technique)
            WHERE w.validated = true OR w.confidence > 0.8
            RETURN t.tech_id AS tech, t.name AS name, count(DISTINCT c) AS cve_cnt
            ORDER BY cve_cnt DESC, tech ASC LIMIT 15
        """,
        cypher_reified="""
            MATCH (p:Product {product_id: $product_id})<-[:AFFECTS]-(c:CVE)
                  <-[:SUBJECT]-(st:Statement)-[:OBJECT]->(cwe:CWE)
                  -[:EXPLOITED_BY]->(cap:CAPEC)
                  -[:MAPS_TO]->(t:Technique)
            WHERE st.validated = true OR st.confidence > 0.8
            RETURN t.tech_id AS tech, t.name AS name, count(DISTINCT c) AS cve_cnt
            ORDER BY cve_cnt DESC, tech ASC LIMIT 15
        """,
        ngql="""
            USE cti_graph;
            GO FROM $product_id OVER AFFECTS REVERSELY YIELD src(edge) AS cve
            | GO FROM $-.cve OVER HAS_WEAKNESS
              WHERE properties(edge).validated == true OR properties(edge).confidence > 0.8
              YIELD $-.cve AS cve, dst(edge) AS cwe
            | GO FROM $-.cwe OVER EXPLOITED_BY YIELD $-.cve AS cve, dst(edge) AS capec
            | GO FROM $-.capec OVER MAPS_TO
              YIELD $-.cve AS cve, dst(edge) AS tech, $$.Technique.name AS name
            | YIELD $-.tech AS tech, $-.name AS name, count(DISTINCT $-.cve) AS cve_cnt
            | ORDER BY $-.cve_cnt DESC, $-.tech ASC | LIMIT 15;
        """,
        params={"product_id": "apache:log4j"},
    ),

    # Q5: Aggregation per vendor: Vendor <- Product <- CVE -> CWE
    QueryDef(
        qid="Q5",
        name="Aggregation: Top CWEs per Vendor",
        hops=3,
        description="Most frequent CWE weaknesses for a given vendor",
        cypher_edge="""
            MATCH (v:Vendor {vendor_id: $vendor_id})<-[:MADE_BY]-(p:Product)
                  <-[:AFFECTS]-(c:CVE)-[:HAS_WEAKNESS]->(cwe:CWE)
            RETURN cwe.cwe_id AS cwe, count(DISTINCT c) AS cnt
            ORDER BY cnt DESC, cwe ASC LIMIT 10
        """,
        cypher_reified="""
            MATCH (v:Vendor {vendor_id: $vendor_id})<-[:MADE_BY]-(p:Product)
                  <-[:AFFECTS]-(c:CVE)<-[:SUBJECT]-(st:Statement)-[:OBJECT]->(cwe:CWE)
            RETURN cwe.cwe_id AS cwe, count(DISTINCT c) AS cnt
            ORDER BY cnt DESC, cwe ASC LIMIT 10
        """,
        ngql="""
            USE cti_graph;
            GO FROM $vendor_id OVER MADE_BY REVERSELY YIELD src(edge) AS prod
            | GO FROM $-.prod OVER AFFECTS REVERSELY YIELD src(edge) AS cve
            | GO FROM $-.cve OVER HAS_WEAKNESS YIELD $-.cve AS cve, dst(edge) AS cwe
            | YIELD $-.cwe AS cwe, count(DISTINCT $-.cve) AS cnt
            | ORDER BY $-.cnt DESC, $-.cwe ASC | LIMIT 10;
        """,
        params={"vendor_id": "apache"},
    ),

    # Q6: Aggregation of actively exploited vulnerabilities (CISA KEV per CWE)
    QueryDef(
        qid="Q6",
        name="Aggregation: KEV CVEs per CWE",
        hops=1,
        description="Top-10 CWE weaknesses by count of actively exploited CVEs (CISA KEV)",
        cypher_edge="""
            MATCH (c:CVE {is_kev: true})-[:HAS_WEAKNESS]->(cwe:CWE)
            RETURN cwe.cwe_id AS cwe, count(DISTINCT c) AS kev_cnt
            ORDER BY kev_cnt DESC, cwe ASC LIMIT 10
        """,
        cypher_reified="""
            MATCH (c:CVE {is_kev: true})<-[:SUBJECT]-(st:Statement)-[:OBJECT]->(cwe:CWE)
            RETURN cwe.cwe_id AS cwe, count(DISTINCT c) AS kev_cnt
            ORDER BY kev_cnt DESC, cwe ASC LIMIT 10
        """,
        ngql="""
            USE cti_graph;
            LOOKUP ON CVE WHERE CVE.is_kev == true YIELD id(vertex) AS cve
            | GO FROM $-.cve OVER HAS_WEAKNESS YIELD $-.cve AS cve, dst(edge) AS cwe
            | YIELD $-.cwe AS cwe, count(DISTINCT $-.cve) AS kev_cnt
            | ORDER BY $-.kev_cnt DESC, $-.cwe ASC | LIMIT 10;
        """,
        params={},
    ),

    # Q7: Shortest path between two entities (CVE -> ATT&CK Technique)
    QueryDef(
        qid="Q7",
        name="Shortest Path: CVE to Technique",
        hops=3,
        description="Shortest path in the graph from a specific CVE to a MITRE ATT&CK technique",
        cypher_edge="""
            MATCH p = shortestPath(
                (c:CVE {cve_id: $cve_id})-[:HAS_WEAKNESS|EXPLOITED_BY|MAPS_TO*1..5]->(t:Technique {tech_id: $tech_id})
            )
            RETURN length(p) AS hops
        """,
        cypher_reified="""
            MATCH p = shortestPath(
                (c:CVE {cve_id: $cve_id})-[:SUBJECT|OBJECT|EXPLOITED_BY|MAPS_TO*1..6]-(t:Technique {tech_id: $tech_id})
            )
            RETURN length(p) AS hops
        """,
        ngql="""
            USE cti_graph;
            FIND SHORTEST PATH FROM $cve_id TO $tech_id
            OVER HAS_WEAKNESS, EXPLOITED_BY, MAPS_TO UPTO 5 STEPS
            YIELD path AS p;
        """,
        params={"cve_id": "CVE-2025-5182", "tech_id": "T1552.002"},
    ),
]
