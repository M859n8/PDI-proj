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


def extract_cve_records() -> pd.DataFrame:
    records = []
    files = sorted(NVD_DIR.glob("nvdcve-2.0-*.json.gz"))
    if not files:
        raise FileNotFoundError(f"Не знайдено NVD файлів у {NVD_DIR}. Спочатку запустіть 01_download_data.py")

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

    print("[1/4] Читання та парсинг усіх NVD файлів...")
    df = extract_cve_records()
    print(f"      Готово за {time.time() - t0:.1f} с.")

    total_cves = len(df)
    labeled_df = df.dropna(subset=["cwe"]).copy()
    unlabeled_count = total_cves - len(labeled_df)

    print(f"\nУсього активних CVE: {total_cves}")
    print(f"З відомим CWE (для навчання): {len(labeled_df)}")
    print(f"Без CWE (будуть передбачені ML-моделлю): {unlabeled_count}")

    # Беремо класи, які зустрічаються щонайменше 30 разів
    counts = Counter(labeled_df["cwe"])
    valid_classes = {cwe for cwe, cnt in counts.items() if cnt >= 30}
    filtered_df = labeled_df[labeled_df["cwe"].isin(valid_classes)]

    print(f"Кількість класів CWE (>= 30 прикладів): {len(valid_classes)}")

    X_train, X_test, y_train, y_test = train_test_split(
        filtered_df["description"],
        filtered_df["cwe"],
        test_size=0.2,
        random_state=42,
        stratify=filtered_df["cwe"],
    )

    print(f"\n[2/4] Векторизація тексту (TF-IDF) для {len(X_train)} записів...")
    t1 = time.time()
    vectorizer = TfidfVectorizer(
        max_features=20000,
        ngram_range=(1, 2),
        stop_words="english",
        sublinear_tf=True,
    )
    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec = vectorizer.transform(X_test)
    print(f"      TF-IDF завершено за {time.time() - t1:.1f} с. Розмір матриці: {X_train_vec.shape}")

    print("\n[3/4] Навчання класифікатора (Logistic Regression via SGD, verbose=1)...")
    t2 = time.time()
    clf = SGDClassifier(
        loss="log_loss",      # Логістична регресія (підтримує predict_proba для confidence)
        alpha=1e-5,
        max_iter=20,
        tol=1e-3,
        n_jobs=-1,            # Тут паралелізація по всіх ядрах CPU працює на 100%
        random_state=42,
        verbose=1,            # Друкує прогрес кожної епохи
    )
    clf.fit(X_train_vec, y_train)
    print(f"      Навчання завершено за {time.time() - t2:.1f} с.")

    # Збираємо у єдиний Pipeline для зручного збереження та передбачень
    pipeline = Pipeline([
        ("tfidf", vectorizer),
        ("clf", clf),
    ])

    print("\n[4/4] Оцінка точності на тестовій вибірці...")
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

    print("\n=== Результати оцінки CWE класифікатора ===")
    for k, v in metrics.items():
        print(f"  {k}: {v}")

    joblib.dump(pipeline, MODEL_DIR / "cwe_classifier.joblib")
    with open(MODEL_DIR / "classifier_metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    print(f"\nМодель успішно збережено у {MODEL_DIR / 'cwe_classifier.joblib'} (загальний час: {time.time() - t0:.1f} с)")


if __name__ == "__main__":
    main()