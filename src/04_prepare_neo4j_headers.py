from pathlib import Path

NODES_SRC = Path("data/processed/nodes")
EDGES_SRC = Path("data/processed/edges")
OUT_DIR = Path("data/processed/neo4j_ready")

FILES_CONFIG = {
    "nodes/cve.csv": "cve_id:ID(CVE),cvss_score:float,is_kev:boolean,published,description",
    "nodes/cwe.csv": "cwe_id:ID(CWE),name",
    "nodes/capec.csv": "capec_id:ID(CAPEC),name,severity",
    "nodes/technique.csv": "tech_id:ID(Technique),name,tactics",
    "nodes/group.csv": "group_id:ID(Group),name",
    "nodes/software.csv": "software_id:ID(Software),name,type",
    "nodes/vendor.csv": "vendor_id:ID(Vendor)",
    "nodes/product.csv": "product_id:ID(Product),name,vendor",
    "nodes/source.csv": "source_id:ID(Source),type",
    "nodes/statement.csv": "stmt_id:ID(Statement),confidence:float,validated:boolean",
    "edges/cve_has_cwe.csv": ":START_ID(CVE),:END_ID(CWE),source,confidence:float,validated:boolean",
    "edges/cve_affects_product.csv": ":START_ID(CVE),:END_ID(Product)",
    "edges/product_made_by_vendor.csv": ":START_ID(Product),:END_ID(Vendor)",
    "edges/cwe_child_of_cwe.csv": ":START_ID(CWE),:END_ID(CWE)",
    "edges/cwe_to_capec.csv": ":START_ID(CWE),:END_ID(CAPEC)",
    "edges/capec_to_technique.csv": ":START_ID(CAPEC),:END_ID(Technique)",
    "edges/group_uses_technique.csv": ":START_ID(Group),:END_ID(Technique)",
    "edges/software_uses_technique.csv": ":START_ID(Software),:END_ID(Technique)",
    "edges/stmt_subject.csv": ":START_ID(Statement),:END_ID(CVE)",
    "edges/stmt_object.csv": ":START_ID(Statement),:END_ID(CWE)",
    "edges/stmt_supported_by.csv": ":START_ID(Statement),:END_ID(Source)",
}


def main():
    (OUT_DIR / "nodes").mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "edges").mkdir(parents=True, exist_ok=True)

    for rel_path, new_header in FILES_CONFIG.items():
        src_file = Path("data/processed") / rel_path
        dst_file = OUT_DIR / rel_path
        with open(src_file, "r", encoding="utf-8") as fin, open(dst_file, "w", encoding="utf-8") as fout:
            next(fin)  # Пропускаємо старий заголовок
            fout.write(new_header + "\n")
            for line in fin:
                fout.write(line)

    print(f"Підготовлено 21 CSV-файл для Neo4j у {OUT_DIR}")


if __name__ == "__main__":
    main()