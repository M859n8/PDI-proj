import csv
import shutil
from pathlib import Path

SRC_DIR = Path("data/processed")
DST_FULL = Path("data/processed/nebula_ready")
DST_SAMPLE = Path("data/processed/nebula_sample")

NODE_FILES = {
    "nodes/cve.csv",
    "nodes/cwe.csv",
    "nodes/capec.csv",
    "nodes/technique.csv",
    "nodes/group.csv",
    "nodes/software.csv",
    "nodes/vendor.csv",
    "nodes/product.csv",
}

EDGE_FILES = {
    "edges/cve_has_cwe.csv",
    "edges/cve_affects_product.csv",
    "edges/product_made_by_vendor.csv",
    "edges/cwe_child_of_cwe.csv",
    "edges/cwe_to_capec.csv",
    "edges/capec_to_technique.csv",
    "edges/group_uses_technique.csv",
    "edges/software_uses_technique.csv",
}

ALL_FILES = sorted(NODE_FILES | EDGE_FILES)


def truncate_utf8(text: str, max_bytes: int = 255) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def sanitize_row(row: list[str], is_edge: bool) -> list[str]:
    clean = [cell.replace("\\", "/") for cell in row]
    if clean:
        clean[0] = truncate_utf8(clean[0])
    if is_edge and len(clean) > 1:
        clean[1] = truncate_utf8(clean[1])
    return clean


def prepare():
    for base in (DST_FULL, DST_SAMPLE):
        if base.exists():
            shutil.rmtree(base)
        (base / "nodes").mkdir(parents=True, exist_ok=True)
        (base / "edges").mkdir(parents=True, exist_ok=True)
        (base / "err").mkdir(parents=True, exist_ok=True)

    total_rows = 0
    for rel_path in ALL_FILES:
        is_edge = rel_path in EDGE_FILES
        src_file = SRC_DIR / rel_path
        full_file = DST_FULL / rel_path
        sample_file = DST_SAMPLE / rel_path

        with open(src_file, "r", encoding="utf-8", newline="") as fin, \
             open(full_file, "w", encoding="utf-8", newline="") as fout_full, \
             open(sample_file, "w", encoding="utf-8", newline="") as fout_sample:

            reader = csv.reader(fin)
            writer_full = csv.writer(fout_full)
            writer_sample = csv.writer(fout_sample)

            next(reader, None)

            for idx, row in enumerate(reader):
                clean = sanitize_row(row, is_edge=is_edge)
                writer_full.writerow(clean)
                if idx < 1000:
                    writer_sample.writerow(clean)
                total_rows += 1

    print(f"Підготовлено {len(ALL_FILES)} CSV-файлів без заголовків ({total_rows:,} рядків).")


if __name__ == "__main__":
    prepare()
