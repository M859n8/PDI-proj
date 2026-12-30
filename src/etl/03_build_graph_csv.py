import csv
import gzip
import json
import re
import time
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
import joblib
import numpy as np

RAW_DIR = Path("data/raw")
NVD_DIR = RAW_DIR / "nvd"
MODEL_PATH = Path("models/cwe_classifier.joblib")
OUT_DIR = Path("data/processed")
NODES_DIR = OUT_DIR / "nodes"
EDGES_DIR = OUT_DIR / "edges"

IGNORED_CWES = {"NVD-CWE-noinfo", "NVD-CWE-Other"}

# heplper function to clean text
def clean_text(text: str, max_len: int = 300) -> str:
    """Cleans and truncates text to a maximum length. Removes excessive whitespace."""
    if not text:
        return ""
    cleaned = re.sub(r"\s+", " ", text).strip()
    return cleaned[:max_len]

# helper
def load_cisa_kev() -> dict:
    """Returns a dictionary {cve_id: date_added} for vulnerabilities in the CISA KEV catalog."""
    kev_path = RAW_DIR / "cisa_kev.json"
    with open(kev_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {
        v["cveID"]: v.get("dateAdded", "")
        for v in data.get("vulnerabilities", [])
        if "cveID" in v
    }

# Creates cwe nodes and hierarchy edges (child_cwe_id, parent_cwe_id)
def parse_cwe() -> tuple[dict, list]:
    """Parses CWE from a zip archive. Returns a dictionary of CWE nodes and a list of hierarchy edges."""
    cwe_nodes = {}
    cwe_edges = []
    zip_path = RAW_DIR / "cwe_latest.xml.zip"

    with zipfile.ZipFile(zip_path, "r") as zf:
        xml_name = [n for n in zf.namelist() if n.endswith(".xml")][0]
        with zf.open(xml_name) as f:
            tree = ET.parse(f)
            root = tree.getroot()

    ns = {"cwe": "http://cwe.mitre.org/cwe-7"}
    # If the root tag has a namespace, extract it and update the namespace dictionary
    if root.tag.startswith("{"):
        uri = root.tag[1:].split("}")[0]
        ns = {"cwe": uri}

    for w in root.findall(".//cwe:Weaknesses/cwe:Weakness", ns):
        status = w.attrib.get("Status", "")
        if status in ("Deprecated", "Obsolete"):
            continue
        cwe_id = f"CWE-{w.attrib['ID']}"
        name = clean_text(w.attrib.get("Name", ""), 200)
        cwe_nodes[cwe_id] = {"cwe_id": cwe_id, "name": name}

        for rel in w.findall(".//cwe:Related_Weaknesses/cwe:Related_Weakness", ns):
            if rel.attrib.get("Nature") == "ChildOf":
                parent_id = f"CWE-{rel.attrib['CWE_ID']}"
                cwe_edges.append((cwe_id, parent_id))

    # Filter edges to only include existing nodes
    cwe_edges = [(src, dst) for src, dst in cwe_edges if src in cwe_nodes and dst in cwe_nodes]
    return cwe_nodes, cwe_edges

# Creates CAPEC nodes and edges to CWE and MITRE ATT&CK techniques
def parse_capec() -> tuple[dict, list, list]:
    """Parses CAPEC XML. Returns CAPEC nodes, CWE->CAPEC edges, and CAPEC->Technique edges."""
    capec_nodes = {}
    cwe_to_capec = []
    capec_to_tech = []

    capec_path = RAW_DIR / "capec_latest.xml"
    tree = ET.parse(capec_path)
    root = tree.getroot()

    uri = root.tag[1:].split("}")[0] if root.tag.startswith("{") else ""
    ns = {"capec": uri} if uri else {}
    prefix = "capec:" if uri else ""

    for ap in root.findall(f".//{prefix}Attack_Patterns/{prefix}Attack_Pattern", ns):
        if ap.attrib.get("Status") in ("Deprecated", "Obsolete"):
            continue
        capec_id = f"CAPEC-{ap.attrib['ID']}"
        name = clean_text(ap.attrib.get("Name", ""), 200)
        severity = ap.findtext(f"{prefix}Typical_Severity", default="Unknown", namespaces=ns)
        capec_nodes[capec_id] = {
            "capec_id": capec_id,
            "name": name,
            "severity": severity,
        }

        # Link CWE -> CAPEC
        for rw in ap.findall(f".//{prefix}Related_Weaknesses/{prefix}Related_Weakness", ns):
            cwe_id = f"CWE-{rw.attrib['CWE_ID']}"
            cwe_to_capec.append((cwe_id, capec_id))

        # Link CAPEC -> MITRE ATT&CK Technique
        for tm in ap.findall(f".//{prefix}Taxonomy_Mappings/{prefix}Taxonomy_Mapping", ns):
            if tm.attrib.get("Taxonomy_Name") == "ATTACK":
                entry_id = tm.findtext(f"{prefix}Entry_ID", default="", namespaces=ns).strip()
                if entry_id:
                    tech_ext_id = f"T{entry_id}" if not entry_id.startswith("T") else entry_id
                    capec_to_tech.append((capec_id, tech_ext_id))

    return capec_nodes, cwe_to_capec, capec_to_tech

# Create MITRE ATT&CK nodes and edges for groups and software using techniques
def parse_attack() -> tuple[dict, dict, dict, list, list]:
    """Parses MITRE ATT&CK STIX 2.1 JSON."""
    attack_path = RAW_DIR / "mitre_attack_enterprise.json"
    with open(attack_path, "r", encoding="utf-8") as f:
        bundle = json.load(f)

    techniques = {}   # ext_id (T1059) -> dict
    stix_to_tech = {} # stix_id -> ext_id
    groups = {}       # stix_id -> dict
    software = {}     # stix_id -> dict
    raw_rels = []

    for obj in bundle.get("objects", []):
        if obj.get("revoked") or obj.get("x_mitre_deprecated"):
            continue
        otype = obj.get("type")
        stix_id = obj.get("id")

        if otype == "attack-pattern":
            ext_refs = obj.get("external_references", [])
            mitre_ref = next((r for r in ext_refs if r.get("source_name") == "mitre-attack"), None)
            if mitre_ref and "external_id" in mitre_ref:
                ext_id = mitre_ref["external_id"]
                tactics = [p["phase_name"] for p in obj.get("kill_chain_phases", [])]
                techniques[ext_id] = {
                    "tech_id": ext_id,
                    "name": clean_text(obj.get("name", ""), 200),
                    "tactics": "|".join(tactics),
                }
                stix_to_tech[stix_id] = ext_id

        elif otype == "intrusion-set":
            ext_refs = obj.get("external_references", [])
            mitre_ref = next((r for r in ext_refs if r.get("source_name") == "mitre-attack"), None)
            ext_id = mitre_ref["external_id"] if mitre_ref and "external_id" in mitre_ref else stix_id
            groups[stix_id] = {
                "group_id": ext_id,
                "name": clean_text(obj.get("name", ""), 200),
            }

        elif otype in ("malware", "tool"):
            ext_refs = obj.get("external_references", [])
            mitre_ref = next((r for r in ext_refs if r.get("source_name") == "mitre-attack"), None)
            ext_id = mitre_ref["external_id"] if mitre_ref and "external_id" in mitre_ref else stix_id
            software[stix_id] = {
                "software_id": ext_id,
                "name": clean_text(obj.get("name", ""), 200),
                "type": otype,
            }

        elif otype == "relationship" and obj.get("relationship_type") == "uses":
            raw_rels.append((obj.get("source_ref"), obj.get("target_ref")))

    group_uses_tech = []
    software_uses_tech = []
    for src, dst in raw_rels:
        if dst in stix_to_tech:
            tech_id = stix_to_tech[dst]
            if src in groups:
                group_uses_tech.append((groups[src]["group_id"], tech_id))
            elif src in software:
                software_uses_tech.append((software[src]["software_id"], tech_id))

    group_nodes = {v["group_id"]: v for v in groups.values()}
    software_nodes = {v["software_id"]: v for v in software.values()}
    return techniques, group_nodes, software_nodes, list(set(group_uses_tech)), list(set(software_uses_tech))

# Helper function to extract unique (vendor, product) pairs from NVD configurations
def extract_cpe_vendors_products(configurations: list) -> set[tuple[str, str]]:
    """Extracts unique (vendor, product) pairs from NVD configurations."""
    pairs = set()

    def walk_nodes(nodes):
        for node in nodes:
            for match in node.get("cpeMatch", []):
                crit = match.get("criteria", "")
                # Format: cpe:2.3:part:vendor:product:version:...
                parts = crit.split(":")
                if len(parts) >= 5 and parts[0] == "cpe" and parts[1] == "2.3":
                    vendor = parts[3].strip()
                    product = parts[4].strip()
                    if vendor and product and vendor != "*" and product != "*":
                        pairs.add((vendor, product))
            if "children" in node:
                walk_nodes(node["children"])

    for cfg in configurations:
        walk_nodes(cfg.get("nodes", []))
    return pairs

# Process all CVEs, extract products/vendors, and add ML-predicted CWEs
def process_nvd_and_ml(kev_map: dict, valid_cwes: set, clf_pipeline):
    """Processes all CVEs, extracts products/vendors, and adds ML-predicted CWEs."""
    cve_nodes = []
    vendors = set()
    products = {}  # product_id ("vendor:product") -> {"product_id", "name", "vendor"}
    cve_affects_product = []
    cve_cwe_facts = []  # (cve_id, cwe_id, source, confidence, validated)

    unlabeled_cves = []  # (cve_id, description)

    nvd_files = sorted(NVD_DIR.glob("nvdcve-2.0-*.json.gz"))
    for gz_path in nvd_files:
        with gzip.open(gz_path, "rt", encoding="utf-8") as f:
            data = json.load(f)

        for item in data.get("vulnerabilities", []):
            cve = item.get("cve", {})
            cve_id = cve.get("id")
            descriptions = cve.get("descriptions", [])
            desc_en = next((d["value"] for d in descriptions if d.get("lang") == "en"), "")
            if not desc_en or desc_en.startswith("** REJECT **"):
                continue

            # CVSS score (from CVSS v3.1, v3.0, or v2)
            metrics = cve.get("metrics", {})
            cvss_score = 0.0
            for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
                if key in metrics and metrics[key]:
                    cvss_score = float(metrics[key][0].get("cvssData", {}).get("baseScore", 0.0))
                    break

            is_kev = cve_id in kev_map
            published = cve.get("published", "")[:10]

            cve_nodes.append({
                "cve_id": cve_id,
                "cvss_score": cvss_score,
                "is_kev": str(is_kev).lower(),
                "published": published,
                "description": clean_text(desc_en, 250),
            })

            # Products and vendors from CPE
            vp_pairs = extract_cpe_vendors_products(cve.get("configurations", []))
            for vendor, prod_name in vp_pairs:
                vendors.add(vendor)
                prod_id = f"{vendor}:{prod_name}"
                if prod_id not in products:
                    products[prod_id] = {
                        "product_id": prod_id,
                        "name": prod_name,
                        "vendor": vendor,
                    }
                cve_affects_product.append((cve_id, prod_id))

            # Known CWEs from NVD
            known_cwes = set()
            for weakness in cve.get("weaknesses", []):
                for desc in weakness.get("description", []):
                    val = desc.get("value", "")
                    if val in valid_cwes and val not in IGNORED_CWES:
                        known_cwes.add(val)

            if known_cwes:
                for cwe_id in known_cwes:
                    cve_cwe_facts.append((cve_id, cwe_id, "NVD", 1.0, "true"))
            else:
                unlabeled_cves.append((cve_id, desc_en))

    # ML-predictions for CVEs without known CWEs (in batches to avoid overloading RAM)
    print(f"      Running ML classifier for {len(unlabeled_cves)} CVEs without CWE...")
    batch_size = 10000
    classes = clf_pipeline.classes_
    ml_confidences = []

    for i in range(0, len(unlabeled_cves), batch_size):
        batch = unlabeled_cves[i : i + batch_size]
        texts = [b[1] for b in batch]
        probs = clf_pipeline.predict_proba(texts)
        best_idx = np.argmax(probs, axis=1)
        best_probs = probs[np.arange(len(batch)), best_idx]

        for (cve_id, _), idx, conf in zip(batch, best_idx, best_probs):
            pred_cwe = classes[idx]
            if pred_cwe in valid_cwes:
                conf_val = round(float(conf), 4)
                ml_confidences.append(conf_val)
                cve_cwe_facts.append((cve_id, pred_cwe, "model", conf_val, "false"))

    return cve_nodes, vendors, products, cve_affects_product, cve_cwe_facts, ml_confidences


def write_csv(path: Path, fieldnames: list, rows: list[dict]):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    t0 = time.time()
    NODES_DIR.mkdir(parents=True, exist_ok=True)
    EDGES_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/5] Loading CISA KEV, CWE, CAPEC and MITRE ATT&CK...")
    kev_map = load_cisa_kev()
    cwe_nodes, cwe_hierarchy = parse_cwe()
    capec_nodes, cwe_to_capec, capec_to_tech = parse_capec()
    tech_nodes, group_nodes, software_nodes, group_uses_tech, sw_uses_tech = parse_attack()

    # filter out any edges that reference non-existent nodes
    valid_cwes = set(cwe_nodes.keys())
    valid_techs = set(tech_nodes.keys())
    cwe_to_capec = [(c, cap) for c, cap in set(cwe_to_capec) if c in valid_cwes and cap in capec_nodes]
    capec_to_tech = [(cap, t) for cap, t in set(capec_to_tech) if cap in capec_nodes and t in valid_techs]

    print("[2/5] Loading ML model and processing all NVD CVEs...")
    clf_pipeline = joblib.load(MODEL_PATH)
    cve_nodes, vendors, products, cve_affects_product, cve_cwe_facts, ml_confs = process_nvd_and_ml(
        kev_map, valid_cwes, clf_pipeline
    )

    print("[3/5] Writing CSV files for nodes...")
    write_csv(NODES_DIR / "cve.csv", ["cve_id", "cvss_score", "is_kev", "published", "description"], cve_nodes)
    write_csv(NODES_DIR / "cwe.csv", ["cwe_id", "name"], list(cwe_nodes.values()))
    write_csv(NODES_DIR / "capec.csv", ["capec_id", "name", "severity"], list(capec_nodes.values()))
    write_csv(NODES_DIR / "technique.csv", ["tech_id", "name", "tactics"], list(tech_nodes.values()))
    write_csv(NODES_DIR / "group.csv", ["group_id", "name"], list(group_nodes.values()))
    write_csv(NODES_DIR / "software.csv", ["software_id", "name", "type"], list(software_nodes.values()))
    write_csv(NODES_DIR / "vendor.csv", ["vendor_id"], [{"vendor_id": v} for v in sorted(vendors)])
    write_csv(NODES_DIR / "product.csv", ["product_id", "name", "vendor"], list(products.values()))

    print("[4/5] Writing CSV files for edges (Model 1: Edge Properties)...")
    write_csv(
        EDGES_DIR / "cve_has_cwe.csv",
        ["cve_id", "cwe_id", "source", "confidence", "validated"],
        [
            {"cve_id": c, "cwe_id": w, "source": s, "confidence": conf, "validated": val}
            for c, w, s, conf, val in cve_cwe_facts
        ],
    )
    write_csv(
        EDGES_DIR / "cve_affects_product.csv",
        ["cve_id", "product_id"],
        [{"cve_id": c, "product_id": p} for c, p in set(cve_affects_product)],
    )
    write_csv(
        EDGES_DIR / "product_made_by_vendor.csv",
        ["product_id", "vendor_id"],
        [{"product_id": p["product_id"], "vendor_id": p["vendor"]} for p in products.values()],
    )
    write_csv(
        EDGES_DIR / "cwe_child_of_cwe.csv",
        ["child_cwe_id", "parent_cwe_id"],
        [{"child_cwe_id": c, "parent_cwe_id": p} for c, p in set(cwe_hierarchy)],
    )
    write_csv(
        EDGES_DIR / "cwe_to_capec.csv",
        ["cwe_id", "capec_id"],
        [{"cwe_id": c, "capec_id": cap} for c, cap in cwe_to_capec],
    )
    write_csv(
        EDGES_DIR / "capec_to_technique.csv",
        ["capec_id", "tech_id"],
        [{"capec_id": cap, "tech_id": t} for cap, t in capec_to_tech],
    )
    write_csv(
        EDGES_DIR / "group_uses_technique.csv",
        ["group_id", "tech_id"],
        [{"group_id": g, "tech_id": t} for g, t in group_uses_tech],
    )
    write_csv(
        EDGES_DIR / "software_uses_technique.csv",
        ["software_id", "tech_id"],
        [{"software_id": s, "tech_id": t} for s, t in sw_uses_tech],
    )

    print("[5/5] Generating additional CSV files for Model 2: Reified Statements (Neo4j)...")
    sources_rows = [
        {"source_id": "NVD", "type": "official_database"},
        {"source_id": "model", "type": "ml_classifier"},
        {"source_id": "CISA_KEV", "type": "exploit_catalog"},
    ]
    write_csv(NODES_DIR / "source.csv", ["source_id", "type"], sources_rows)

    stmt_nodes = []
    stmt_subj = []
    stmt_obj = []
    stmt_src = []

    for idx, (cve_id, cwe_id, source, conf, val) in enumerate(cve_cwe_facts, start=1):
        stmt_id = f"STMT-{idx}"
        stmt_nodes.append({"stmt_id": stmt_id, "confidence": conf, "validated": val})
        stmt_subj.append({"stmt_id": stmt_id, "cve_id": cve_id})
        stmt_obj.append({"stmt_id": stmt_id, "cwe_id": cwe_id})
        stmt_src.append({"stmt_id": stmt_id, "source_id": source})

    write_csv(NODES_DIR / "statement.csv", ["stmt_id", "confidence", "validated"], stmt_nodes)
    write_csv(EDGES_DIR / "stmt_subject.csv", ["stmt_id", "cve_id"], stmt_subj)
    write_csv(EDGES_DIR / "stmt_object.csv", ["stmt_id", "cwe_id"], stmt_obj)
    write_csv(EDGES_DIR / "stmt_supported_by.csv", ["stmt_id", "source_id"], stmt_src)

    # Save statistics about the graph and ML confidence distribution
    ml_arr = np.array(ml_confs) if ml_confs else np.array([0.0])
    stats = {
        "nodes": {
            "CVE": len(cve_nodes),
            "CWE": len(cwe_nodes),
            "CAPEC": len(capec_nodes),
            "Technique": len(tech_nodes),
            "Group": len(group_nodes),
            "Software": len(software_nodes),
            "Vendor": len(vendors),
            "Product": len(products),
            "Statement_reified": len(stmt_nodes),
        },
        "edges": {
            "HAS_WEAKNESS_total": len(cve_cwe_facts),
            "HAS_WEAKNESS_nvd": sum(1 for f in cve_cwe_facts if f[2] == "NVD"),
            "HAS_WEAKNESS_ml": len(ml_confs),
            "AFFECTS": len(set(cve_affects_product)),
            "MADE_BY": len(products),
            "CHILD_OF": len(set(cwe_hierarchy)),
            "EXPLOITED_BY_CAPEC": len(cwe_to_capec),
            "MAPS_TO_TECHNIQUE": len(capec_to_tech),
            "GROUP_USES_TECHNIQUE": len(group_uses_tech),
            "SOFTWARE_USES_TECHNIQUE": len(sw_uses_tech),
        },
        "ml_confidence_distribution": {
            "mean": round(float(np.mean(ml_arr)), 4),
            "median_p50": round(float(np.percentile(ml_arr, 50)), 4),
            "p90": round(float(np.percentile(ml_arr, 90)), 4),
            "gt_0_8_count": int(np.sum(ml_arr > 0.8)),
            "gt_0_5_count": int(np.sum(ml_arr > 0.5)),
        },
    }

    with open(OUT_DIR / "graph_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    print(f"\n=== CSV Generation Completed in {time.time() - t0:.1f} s! ===")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()