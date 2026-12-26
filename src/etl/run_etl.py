"""Run the full ETL pipeline (steps 01 through 05) sequentially."""

import subprocess
import sys
from pathlib import Path

ETL_DIR = Path(__file__).resolve().parent

STEPS = [
    "01_download_data.py",
    "02_train_cwe_classifier.py",
    "03_build_graph_csv.py",
    "04_prepare_neo4j_headers.py",
    "05_prepare_nebula_csv.py",
]


def main() -> None:
    for idx, script in enumerate(STEPS, start=1):
        path = ETL_DIR / script
        print(f"\n=== [{idx}/{len(STEPS)}] Running {script} ===")
        subprocess.run([sys.executable, str(path)], check=True)
    print("\nETL pipeline completed successfully.")


if __name__ == "__main__":
    main()