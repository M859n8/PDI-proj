import csv
from pathlib import Path
# ЦЕ ДЛЯ ДЕБАГУ 
NODES = Path("data/processed/nodes")
EDGES = Path("data/processed/edges")


def load_map(path: Path, key_col: str, val_col: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return {r[key_col]: r[val_col] for r in csv.DictReader(f)}


def load_edges(path: Path, src_col: str, dst_col: str) -> list[tuple[str, str]]:
    with open(path, encoding="utf-8") as f:
        return [(r[src_col], r[dst_col]) for r in csv.DictReader(f)]


def main():
    cwe_names = load_map(NODES / "cwe.csv", "cwe_id", "name")
    capec_names = load_map(NODES / "capec.csv", "capec_id", "name")
    tech_names = load_map(NODES / "technique.csv", "tech_id", "name")
    prod_names = load_map(NODES / "product.csv", "product_id", "name")
    group_names = load_map(NODES / "group.csv", "group_id", "name")

    # 1. Перевірка ієрархії CWE (ChildOf)
    child_of = load_edges(EDGES / "cwe_child_of_cwe.csv", "child_cwe_id", "parent_cwe_id")
    parent_map = dict(child_of)
    print("=== 1. Приклад дерева ієрархії CWE ===")
    sample_cwe = "CWE-79" if "CWE-79" in parent_map else child_of[0][0]
    curr = sample_cwe
    chain = []
    for _ in range(4):
        if curr in cwe_names:
            chain.append(f"{curr} ({cwe_names[curr]})")
        if curr not in parent_map:
            break
        curr = parent_map[curr]
    print("  " + "  --[CHILD_OF]-->  ".join(chain))

    # 2. Перевірка наскрізного мосту Product <- CVE -> CWE -> CAPEC -> Technique <- Group
    print("\n=== 2. Приклад наскрізного ланцюжка Product <- CVE -> CWE -> CAPEC -> Technique <- Group ===")
    cwe_to_capec = dict(load_edges(EDGES / "cwe_to_capec.csv", "cwe_id", "capec_id"))
    capec_to_tech = dict(load_edges(EDGES / "capec_to_technique.csv", "capec_id", "tech_id"))
    tech_to_group = {t: g for g, t in load_edges(EDGES / "group_uses_technique.csv", "group_id", "tech_id")}
    cve_to_prod = dict(load_edges(EDGES / "cve_affects_product.csv", "cve_id", "product_id"))

    with open(EDGES / "cve_has_cwe.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cve, cwe = row["cve_id"], row["cwe_id"]
            if cve in cve_to_prod and cwe in cwe_to_capec:
                capec = cwe_to_capec[cwe]
                if capec in capec_to_tech:
                    tech = capec_to_tech[capec]
                    if tech in tech_to_group:
                        prod = cve_to_prod[cve]
                        grp = tech_to_group[tech]
                        print(f"  Product:   {prod} ({prod_names.get(prod)})")
                        print(f"  <- CVE:    {cve} (source={row['source']}, conf={row['confidence']})")
                        print(f"  -> CWE:    {cwe} ({cwe_names.get(cwe)})")
                        print(f"  -> CAPEC:  {capec} ({capec_names.get(capec)})")
                        print(f"  -> Tech:   {tech} ({tech_names.get(tech)})")
                        print(f"  <- Group:  {grp} ({group_names.get(grp)})")
                        break

    # 3. Перевірка на «биті» посилання (referential integrity)
    print("\n=== 3. Перевірка цілісності посилань (чи всі кінці ребер існують у вершинах) ===")
    checks = [
        ("cve_to_capec (CWE)", load_edges(EDGES / "cwe_to_capec.csv", "cwe_id", "capec_id"), cwe_names, capec_names),
        ("capec_to_technique", load_edges(EDGES / "capec_to_technique.csv", "capec_id", "tech_id"), capec_names, tech_names),
        ("group_uses_technique", load_edges(EDGES / "group_uses_technique.csv", "group_id", "tech_id"), group_names, tech_names),
    ]
    for label, edges, src_set, dst_set in checks:
        bad = sum(1 for s, d in edges if s not in src_set or d not in dst_set)
        print(f"  {label}: усього={len(edges)}, битих посилань={bad}")


if __name__ == "__main__":
    main()