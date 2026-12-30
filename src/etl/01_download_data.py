import argparse
import gzip
import json
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
import requests
from tqdm import tqdm

RAW_DIR = Path("data/raw")
NVD_DIR = RAW_DIR / "nvd"

STATIC_SOURCES = {
    "mitre_attack_enterprise.json": "https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/enterprise-attack/enterprise-attack.json",
    "cwe_latest.xml.zip": "https://cwe.mitre.org/data/xml/cwec_latest.xml.zip",
    "capec_latest.xml": "https://capec.mitre.org/data/xml/capec_latest.xml",
    "cisa_kev.json": "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
}


# Downloads a file from the given URL to the specified destination path.
def download_file(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 0:
        print(f"[SKIP] {dest.name} already exists.")
        return True

    try:
        with requests.get(url, stream=True, timeout=90) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0))
            with open(dest, "wb") as f, tqdm(
                desc=dest.name,
                total=total,
                unit="B",
                unit_scale=True,
                unit_divisor=1024,
            ) as bar:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)
                    bar.update(len(chunk))
        return True
    except requests.RequestException as e:
        print(f"[ERROR] Failed to download {url}: {e}")
        return False

# Extracts version information from the downloaded data
def extract_source_versions() -> dict:
    """Extracts exact version numbers and release dates from downloaded files."""
    versions = {}

    # 1. MITRE ATT&CK
    attack_path = RAW_DIR / "mitre_attack_enterprise.json"
    if attack_path.exists():
        with open(attack_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for obj in data.get("objects", []):
            if obj.get("type") == "x-mitre-collection":
                versions["MITRE_ATT&CK"] = {
                    "version": obj.get("x_mitre_version", "unknown"),
                    "modified": obj.get("modified", "unknown"),
                }
                break

    # 2. CAPEC (attributes Version and Date in the root element Attack_Pattern_Catalog)
    capec_path = RAW_DIR / "capec_latest.xml"
    if capec_path.exists():
        for _, elem in ET.iterparse(capec_path, events=("start",)):
            if elem.tag.endswith("Attack_Pattern_Catalog"):
                versions["CAPEC"] = {
                    "version": elem.attrib.get("Version", "unknown"),
                    "date": elem.attrib.get("Date", "unknown"),
                }
                break

    # 3. CWE (inside the zip archive lies cwec_vX.Y.xml)
    cwe_zip_path = RAW_DIR / "cwe_latest.xml.zip"
    if cwe_zip_path.exists():
        with zipfile.ZipFile(cwe_zip_path, "r") as zf:
            xml_names = [n for n in zf.namelist() if n.endswith(".xml")]
            if xml_names:
                with zf.open(xml_names[0]) as xml_file:
                    for _, elem in ET.iterparse(xml_file, events=("start",)):
                        if elem.tag.endswith("Weakness_Catalog"):
                            versions["CWE"] = {
                                "version": elem.attrib.get("Version", "unknown"),
                                "date": elem.attrib.get("Date", "unknown"),
                            }
                            break

    # 4. CISA KEV
    kev_path = RAW_DIR / "cisa_kev.json"
    if kev_path.exists():
        with open(kev_path, "r", encoding="utf-8") as f:
            kev_data = json.load(f)
        versions["CISA_KEV"] = {
            "version": kev_data.get("catalogVersion", "unknown"),
            "date_released": kev_data.get("dateReleased", "unknown"),
            "count": kev_data.get("count", 0),
        }

    # 5. NVD CVE (the latest downloaded file contains the timestamp and version)
    nvd_files = sorted(NVD_DIR.glob("nvdcve-2.0-*.json.gz"))
    if nvd_files:
        with gzip.open(nvd_files[-1], "rt", encoding="utf-8") as f:
            nvd_sample = json.load(f)
        versions["NVD_CVE"] = {
            "format": nvd_sample.get("format", "NVD_CVE"),
            "version": nvd_sample.get("version", "2.0"),
            "latest_feed_timestamp": nvd_sample.get("timestamp", "unknown"),
            "years_downloaded": f"{nvd_files[0].stem.split('-')[-1]}–{nvd_files[-1].stem.split('-')[-1]}",
        }

    return versions


def main():
    parser = argparse.ArgumentParser(description="Downloading the full set of CTI datasets")
    parser.add_argument(
        "--test-year",
        type=int,
        default=None,
        help="Optional: download NVD only for a single year (default is to download all years from 2002 to 2026)",
    )
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    NVD_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Downloading static catalogs
    for filename, url in STATIC_SOURCES.items():
        dest = RAW_DIR / filename
        download_file(url, dest)

    # 2. Downloading all yearly feeds of NVD CVE 2.0 (2002 - 2026)
    years = [args.test_year] if args.test_year else list(range(2002, 2027))
    print(f"\nDownloading NVD CVE feeds for years: {years[0]}–{years[-1]} ({len(years)} files)...")
    for year in years:
        filename = f"nvdcve-2.0-{year}.json.gz"
        url = f"https://nvd.nist.gov/feeds/json/cve/2.0/{filename}"
        dest = NVD_DIR / filename
        download_file(url, dest)

    # 3. Extracting version information from all downloaded files
    print("\nExtracting version information from downloaded datasets...")
    versions = extract_source_versions()

    metadata = {
        "downloaded_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "sources": STATIC_SOURCES,
        "versions": versions,
    }

    meta_path = RAW_DIR / "download_metadata.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)

    print("\n=== Summary of Downloaded Versions (for README.md) ===")
    print(f"Download Date: {metadata['downloaded_at_utc']}")
    for src, info in versions.items():
        print(f"  * {src}: {info}")


if __name__ == "__main__":
    main()