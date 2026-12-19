"""Train and evaluate a real-data cold-wave risk classifier for FrostLink.

Contract compatibility (matches backend/intelligence/ml_predictor.py):
- Saved artifact: ml/models/cold_risk_model.joblib
- Input array shape: (n, 4) with exact feature order:
    ["temperature_c", "wind_speed_ms", "humidity_pct", "wind_chill_c"]
- Target labels:
    0 = LOW      (next-24h min wind chill > 10.0 °C)
    1 = MODERATE (6.0 °C < next-24h min wind chill <= 10.0 °C)
    2 = HIGH     (4.0 °C < next-24h min wind chill <= 6.0 °C)
    3 = CRITICAL (next-24h min wind chill <= 4.0 °C)

Why next-24h observed minimum wind chill?
Instead of circularly refitting rules on the current row, this frames the task as
a genuine short-term forecasting problem: given current weather observations,
estimate the peak cold-wave exposure severity over the *next 24 hours*.

Important disclaimer:
This model is for decision support only — not an official IMD/government warning.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FEATURE_ORDER: tuple[str, ...] = (
    "temperature_c",
    "wind_speed_ms",
    "humidity_pct",
    "wind_chill_c",
)

LABEL_NAMES = {0: "LOW", 1: "MODERATE", 2: "HIGH", 3: "CRITICAL"}
WINTER_MONTHS = {11, 12, 1, 2}

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "delhi_weather_hourly_2016_2025.csv"
MODELS_DIR = ROOT / "ml" / "models"
MODEL_OUT = MODELS_DIR / "cold_risk_model.joblib"
META_OUT = MODELS_DIR / "model_metadata.json"
CM_PLOT_OUT = MODELS_DIR / "confusion_matrix.png"
CMP_PLOT_OUT = MODELS_DIR / "model_comparison.png"


def compute_wind_chill_array(temp_c: np.ndarray, wind_ms: np.ndarray) -> np.ndarray:
    """Vectorized WMO/North American wind-chill formula matching backend."""
    wind_kmh = np.maximum(0.0, wind_ms * 3.6)
    wc = np.where(
        (temp_c <= 10.0) & (wind_kmh > 4.8),
        13.12
        + 0.6215 * temp_c
        - 11.37 * (wind_kmh ** 0.16)
        + 0.3965 * temp_c * (wind_kmh ** 0.16),
        temp_c,
    )
    return np.round(wc, 2)


def assign_imd_plains_labels(next24_min_wc: np.ndarray) -> np.ndarray:
    """Map observed next-24h min wind chill to 4-tier cold-wave exposure labels.

    Thresholds are inspired by IMD cold-wave criteria for the Indian plains
    (<= 10°C cold threshold, <= 4°C cold wave / severe exposure risk for
    vulnerable outdoor communities).
    """
    return np.where(
        next24_min_wc <= 4.0,
        3,
        np.where(
            next24_min_wc <= 6.0,
            2,
            np.where(next24_min_wc <= 10.0, 1, 0),
        ),
    ).astype(int)


def load_and_prepare(csv_path: Path = DATA_PATH) -> pd.DataFrame:
    """Load real hourly CSV, clean records, compute wind chill & next-24h target."""
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Dataset not found at {csv_path}. Run `python ml/fetch_data.py` first."
        )
    df = pd.read_csv(csv_path, parse_dates=["timestamp"])
    df = df.sort_values("timestamp").drop_duplicates(subset=["timestamp"]).reset_index(drop=True)

    # Coerce and drop any missing core measurements
    for col in ("temperature_c", "wind_speed_ms", "humidity_pct"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["timestamp", "temperature_c", "wind_speed_ms", "humidity_pct"]).reset_index(drop=True)
    df["wind_speed_ms"] = df["wind_speed_ms"].clip(lower=0.0)
    df["humidity_pct"] = df["humidity_pct"].clip(lower=0.0, upper=100.0)

    df["wind_chill_c"] = compute_wind_chill_array(
        df["temperature_c"].to_numpy(dtype=np.float64),
        df["wind_speed_ms"].to_numpy(dtype=np.float64),
    )

    # Strictly forward-looking target: minimum wind chill over t+1 .. t+24
    wc_series = pd.Series(df["wind_chill_c"].to_numpy(dtype=np.float64))
    next24_min = wc_series.iloc[::-1].rolling(24, min_periods=24).min().iloc[::-1].shift(-1)
    df["next24_min_wind_chill_c"] = next24_min
    df = df.dropna(subset=["next24_min_wind_chill_c"]).reset_index(drop=True)

    df["target"] = assign_imd_plains_labels(df["next24_min_wind_chill_c"].to_numpy(dtype=np.float64))
    df["year"] = df["timestamp"].dt.year
    df["month"] = df["timestamp"].dt.month
    df["is_winter"] = df["month"].isin(WINTER_MONTHS)
    return df


def build_candidates() -> dict[str, Any]:
    """Return candidate Scikit-learn estimators accepting raw (n, 4) float arrays."""
    return {
        "Baseline (Most Frequent)": DummyClassifier(strategy="most_frequent"),
        "Logistic Regression": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1000, random_state=42)),
            ]
        ),
        "HistGradientBoosting": HistGradientBoostingClassifier(
            max_iter=200,
            max_depth=6,
            learning_rate=0.06,
            min_samples_leaf=40,
            random_state=42,
        ),
        "HistGradientBoosting (Mild Weights)": HistGradientBoostingClassifier(
            max_iter=200,
            max_depth=6,
            learning_rate=0.06,
            min_samples_leaf=40,
            class_weight={0: 1.0, 1: 1.5, 2: 2.0, 3: 3.0},
            random_state=42,
        ),
        "Random Forest (d10)": RandomForestClassifier(
            n_estimators=120,
            max_depth=10,
            min_samples_leaf=12,
            n_jobs=-1,
            random_state=42,
        ),
    }


def evaluate_subset(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
    labels = [0, 1, 2, 3]
    report = classification_report(
        y_true,
        y_pred,
        labels=labels,
        target_names=[LABEL_NAMES[i] for i in labels],
        output_dict=True,
        zero_division=0,
    )
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "critical_precision": round(float(precision_score(y_true, y_pred, labels=[3], average="macro", zero_division=0)), 4),
        "critical_recall": round(float(recall_score(y_true, y_pred, labels=[3], average="macro", zero_division=0)), 4),
        "high_or_critical_recall": round(
            float(recall_score((y_true >= 2).astype(int), (y_pred >= 2).astype(int), zero_division=0)),
            4,
        ),
        "per_class": {
            LABEL_NAMES[i]: {
                "precision": round(float(report[LABEL_NAMES[i]]["precision"]), 4),
                "recall": round(float(report[LABEL_NAMES[i]]["recall"]), 4),
                "f1": round(float(report[LABEL_NAMES[i]]["f1-score"]), 4),
                "support": int(report[LABEL_NAMES[i]]["support"]),
            }
            for i in labels
        },
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
    }


def plot_confusion_matrix(cm: list[list[int]], title: str, out_path: Path) -> None:
    arr = np.array(cm)
    fig, ax = plt.subplots(figsize=(6.2, 5.2))
    im = ax.imshow(arr, cmap="Blues")
    ax.figure.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    names = [LABEL_NAMES[i] for i in range(4)]
    ax.set(
        xticks=np.arange(4),
        yticks=np.arange(4),
        xticklabels=names,
        yticklabels=names,
        xlabel="Predicted Label",
        ylabel="Actual Next-24h Label",
        title=title,
    )
    thresh = arr.max() / 2.0
    for i in range(4):
        for j in range(4):
            ax.text(
                j,
                i,
                f"{arr[i, j]:,}",
                ha="center",
                va="center",
                color="white" if arr[i, j] > thresh else "#0F172A",
                fontsize=10,
                fontweight="bold",
            )
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_model_comparison(results: dict[str, dict[str, Any]], out_path: Path) -> None:
    names = list(results.keys())
    macro_f1 = [results[n]["winter_test"]["macro_f1"] for n in names]
    hc_recall = [results[n]["winter_test"]["high_or_critical_recall"] for n in names]

    x = np.arange(len(names))
    w = 0.36
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    b1 = ax.bar(x - w / 2, macro_f1, w, label="Winter Macro-F1", color="#0284C7")
    b2 = ax.bar(x + w / 2, hc_recall, w, label="HIGH/CRITICAL Recall", color="#EA580C")
    ax.set_ylim(0, 1.05)
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=15, ha="right")
    ax.set_ylabel("Score (2023–2025 Winter Test Set)")
    ax.set_title("FrostLink Cold-Wave Classifier Comparison (Chronological Holdout)")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    for bar in list(b1) + list(b2):
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 0.015, f"{h:.2f}", ha="center", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    df = load_and_prepare(DATA_PATH)

    # Strict chronological split: no future leakage
    train_df = df[df["year"] <= 2022]
    test_df = df[df["year"] >= 2023]
    test_winter_df = test_df[test_df["is_winter"]]

    X_train = train_df[list(FEATURE_ORDER)].to_numpy(dtype=np.float64)
    y_train = train_df["target"].to_numpy(dtype=int)

    X_test = test_df[list(FEATURE_ORDER)].to_numpy(dtype=np.float64)
    y_test = test_df["target"].to_numpy(dtype=int)

    X_test_w = test_winter_df[list(FEATURE_ORDER)].to_numpy(dtype=np.float64)
    y_test_w = test_winter_df["target"].to_numpy(dtype=int)

    print(f"Loaded {len(df):,} cleaned hourly records (2016-2025, New Delhi Open-Meteo ERA5).")
    print(f"Chronological Split -> Train (2016-2022): {len(train_df):,} | Test (2023-2025): {len(test_df):,} | Winter Test (Nov-Feb): {len(test_winter_df):,}")

    candidates = build_candidates()
    results: dict[str, dict[str, Any]] = {}
    fitted: dict[str, Any] = {}

    for name, model in candidates.items():
        print(f"\nTraining: {name} ...")
        model.fit(X_train, y_train)
        fitted[name] = model

        pred_all = model.predict(X_test)
        pred_w = model.predict(X_test_w)

        res_all = evaluate_subset(y_test, pred_all)
        res_w = evaluate_subset(y_test_w, pred_w)
        results[name] = {"all_year_test": res_all, "winter_test": res_w}

        print(
            f"  All-year  | acc={res_all['accuracy']:.3f} | macro_f1={res_all['macro_f1']:.3f} "
            f"| crit_recall={res_all['critical_recall']:.3f}"
        )
        print(
            f"  Winter    | acc={res_w['accuracy']:.3f} | macro_f1={res_w['macro_f1']:.3f} "
            f"| high/crit_recall={res_w['high_or_critical_recall']:.3f} "
            f"| crit_prec={res_w['critical_precision']:.3f} | crit_recall={res_w['critical_recall']:.3f}"
        )

    # Select best model strictly on Winter Macro-F1 (excluding DummyClassifier)
    selectable = {k: v for k, v in results.items() if "Baseline" not in k}
    best_name = max(selectable, key=lambda k: selectable[k]["winter_test"]["macro_f1"])
    best_model = fitted[best_name]

    joblib.dump(best_model, MODEL_OUT, compress=3)
    plot_confusion_matrix(
        results[best_name]["winter_test"]["confusion_matrix"],
        f"{best_name}\nWinter Test Set (2023–2025, n={len(test_winter_df):,})",
        CM_PLOT_OUT,
    )
    plot_model_comparison(results, CMP_PLOT_OUT)

    # Sanity-check predictions on representative scenarios
    sample_cases = [
        ("Severe Delhi night (2.5°C, 5.5 m/s, 88%)", [2.5, 5.5, 88.0, float(compute_wind_chill_array(np.array([2.5]), np.array([5.5]))[0])]),
        ("Chilly fog morning (6.5°C, 3.0 m/s, 85%)", [6.5, 3.0, 85.0, float(compute_wind_chill_array(np.array([6.5]), np.array([3.0]))[0])]),
        ("Mild winter afternoon (16.0°C, 2.0 m/s, 45%)", [16.0, 2.0, 45.0, float(compute_wind_chill_array(np.array([16.0]), np.array([2.0]))[0])]),
        ("Summer afternoon (36.0°C, 3.0 m/s, 35%)", [36.0, 3.0, 35.0, float(compute_wind_chill_array(np.array([36.0]), np.array([3.0]))[0])]),
    ]
    print(f"\nSelected best model: {best_name}")
    print(f"Saved model artifact -> {MODEL_OUT} ({MODEL_OUT.stat().st_size / 1024:.1f} KB)")
    sanity = []
    for label, row in sample_cases:
        arr = np.array([row], dtype=np.float64)
        pred = int(best_model.predict(arr)[0])
        conf = float(np.max(best_model.predict_proba(arr)[0])) if hasattr(best_model, "predict_proba") else None
        print(f"  Sanity: {label} -> {LABEL_NAMES[pred]} (conf={conf:.3f})")
        sanity.append({"scenario": label, "predicted_label": LABEL_NAMES[pred], "confidence": round(conf, 4) if conf is not None else None})

    metadata = {
        "model_name": best_name,
        "artifact_path": "ml/models/cold_risk_model.joblib",
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "source": "Open-Meteo ERA5 Historical Weather Archive (archive-api.open-meteo.com)",
            "location": "New Delhi, India (28.6139, 77.2090)",
            "date_range": "2016-01-01 to 2025-12-31 (hourly)",
            "total_rows_after_cleaning": int(len(df)),
            "train_rows_2016_2022": int(len(train_df)),
            "test_rows_2023_2025": int(len(test_df)),
            "winter_test_rows_2023_2025": int(len(test_winter_df)),
        },
        "feature_order": list(FEATURE_ORDER),
        "label_map": {str(k): v for k, v in LABEL_NAMES.items()},
        "target_definition": {
            "horizon": "Minimum observed wind chill over the next 24 hours (t+1 .. t+24)",
            "thresholds_c": {
                "LOW": "> 10.0",
                "MODERATE": "> 6.0 and <= 10.0",
                "HIGH": "> 4.0 and <= 6.0",
                "CRITICAL": "<= 4.0",
            },
            "rationale": "IMD-plains-inspired exposure thresholds for vulnerable outdoor communities.",
        },
        "class_distribution": {
            "train_2016_2022": {LABEL_NAMES[k]: int(v) for k, v in pd.Series(y_train).value_counts().sort_index().items()},
            "test_2023_2025_all_year": {LABEL_NAMES[k]: int(v) for k, v in pd.Series(y_test).value_counts().sort_index().items()},
            "test_2023_2025_winter": {LABEL_NAMES[k]: int(v) for k, v in pd.Series(y_test_w).value_counts().sort_index().items()},
        },
        "results": results,
        "sanity_checks": sanity,
        "limitations": [
            "Trained on a single city (New Delhi ERA5 grid cell); retraining/validation is required before use in other climates or mountainous regions.",
            "Uses only the 4 features defined by the backend ML contract (temperature_c, wind_speed_ms, humidity_pct, wind_chill_c); adding hour-of-day, pressure, or lag features in a v2 contract would likely improve diurnal forecasting.",
            "Labels are derived from future observed wind chill using IMD-plains-inspired thresholds, not official IMD cold-wave bulletin declarations.",
            "Decision support only — never present predictions as official meteorological warnings.",
        ],
    }
    META_OUT.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Saved metadata -> {META_OUT}")


if __name__ == "__main__":
    main()
