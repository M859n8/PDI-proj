import gzip
import json
import time
from collections import Counter
from pathlib import Path
import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

NVD_DIR = Path("data/raw/nvd")
MODEL_DIR = Path("models")
IGNORED_CWES = {"NVD-CWE-noinfo", "NVD-CWE-Other"}


# Extrcacts CVE records from the NVD JSON files with primary CWE
def extract_cve_records() -> pd.DataFrame:
    records = []
    files = sorted(NVD_DIR.glob("nvdcve-2.0-*.json.gz"))
    if not files:
        raise FileNotFoundError(f"Files not found in {NVD_DIR}. Please run 01_download_data.py first.")

    for gz_path in files:
        with gzip.open(gz_path, "rt", encoding="utf-8") as f:
            data = json.load(f)

        for item in data.get("vulnerabilities", []):
            cve = item.get("cve", {})
            cve_id = cve.get("id")

            descriptions = cve.get("descriptions", [])
            desc_en = next((d["value"] for d in descriptions if d.get("lang") == "en"), "")
            if not desc_en or desc_en.startswith("** REJECT **"):
                continue

            cwes = []
            for weakness in cve.get("weaknesses", []):
                for desc in weakness.get("description", []):
                    val = desc.get("value", "")
                    if val.startswith("CWE-") and val not in IGNORED_CWES:
                        cwes.append(val)

            primary_cwe = cwes[0] if cwes else None
            records.append({"cve_id": cve_id, "description": desc_en, "cwe": primary_cwe})

    return pd.DataFrame(records)


def main():
    t0 = time.time()
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/4] Reading and parsing all NVD files...")
    df = extract_cve_records()
    print(f"      Done in {time.time() - t0:.1f} s.")

    total_cves = len(df)
    #CVE with known CWE
    labeled_df = df.dropna(subset=["cwe"]).copy()
    # CVE without known CWE (will be predicted by the ML model)
    unlabeled_count = total_cves - len(labeled_df)

    print(f"\nTotal active CVEs: {total_cves}")
    print(f"With known CWE (for training): {len(labeled_df)}")
    print(f"Without CWE (will be predicted by the ML model): {unlabeled_count}")

    # Filter out classes with fewer than 30 examples to ensure sufficient training data
    counts = Counter(labeled_df["cwe"])
    valid_classes = {cwe for cwe, cnt in counts.items() if cnt >= 30}
    filtered_df = labeled_df[labeled_df["cwe"].isin(valid_classes)]

    print(f"Number of CWE classes (>= 30 examples): {len(valid_classes)}")

    X_train, X_test, y_train, y_test = train_test_split(
        filtered_df["description"],
        filtered_df["cwe"],
        test_size=0.2,
        random_state=42,
        stratify=filtered_df["cwe"],
    )

    print(f"\n[2/4] Vectorizing text (TF-IDF) for {len(X_train)} records...")
    t1 = time.time()
    # transform the text data into TF-IDF features
    vectorizer = TfidfVectorizer(
        max_features=20000,
        ngram_range=(1, 2),
        stop_words="english",
        sublinear_tf=True,
    )
    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec = vectorizer.transform(X_test)
    print(f"      TF-IDF completed in {time.time() - t1:.1f} s. Matrix size: {X_train_vec.shape}")

    print("\n[3/4] Training the classifier (Logistic Regression via SGD, verbose=0)...")
    t2 = time.time()
    clf = SGDClassifier(
        loss="log_loss",      # Logistic regression (supports predict_proba for confidence)
        alpha=1e-5,
        max_iter=20,
        tol=1e-3,
        n_jobs=-1,            
        random_state=42,
        verbose=0,            # disables Prints progress of each epoch
    )
    clf.fit(X_train_vec, y_train)
    print(f"      Training completed in {time.time() - t2:.1f} s.")

    # Combine into a single Pipeline for easy saving and prediction
    pipeline = Pipeline([
        ("tfidf", vectorizer),
        ("clf", clf),
    ])

    print("\n[4/4] Evaluating accuracy on the test set...")
    y_pred = pipeline.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    report = classification_report(y_test, y_pred, output_dict=True, zero_division=0)

    metrics = {
        "accuracy": round(acc, 4),
        "macro_f1": round(report["macro avg"]["f1-score"], 4),
        "weighted_f1": round(report["weighted avg"]["f1-score"], 4),
        "num_classes": len(valid_classes),
        "train_size": len(X_train),
        "test_size": len(X_test),
    }

    print("\n=== Classification Metrics ===")
    for k, v in metrics.items():
        print(f"  {k}: {v}")

    joblib.dump(pipeline, MODEL_DIR / "cwe_classifier.joblib")
    with open(MODEL_DIR / "classifier_metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    print(f"\nModel successfully saved to {MODEL_DIR / 'cwe_classifier.joblib'} (total time: {time.time() - t0:.1f} s)")


if __name__ == "__main__":
    main()