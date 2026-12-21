"""Train, evaluate, and export RiskVision AI or score a new application CSV."""

import argparse
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from dataset import (
    CATEGORICAL,
    FEATURES,
    NUMERIC,
    clean_features,
    clean_loans,
    generate,
)
from powerbi import export_powerbi
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parent
LOW_BAND_LIMIT = 0.10
HIGH_BAND_LIMIT = 0.30


def build_pipeline(estimator):
    preprocess = ColumnTransformer(
        [
            (
                "numeric",
                make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler()),
                list(NUMERIC),
            ),
            (
                "category",
                make_pipeline(
                    SimpleImputer(strategy="constant", fill_value="Unknown"),
                    OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                ),
                CATEGORICAL,
            ),
        ]
    )
    return make_pipeline(preprocess, estimator)


def get_threshold(labels, scores):
    precision, recall, thresholds = precision_recall_curve(labels, scores)
    # The last point on this curve has no matching threshold.
    denom = precision[:-1] + recall[:-1]
    f1 = np.divide(2 * precision[:-1] * recall[:-1], denom, out=np.zeros_like(denom), where=denom > 0)
    return float(thresholds[np.argmax(f1)])


def evaluate(labels, scores, threshold):
    predicted = (scores >= threshold).astype(int)
    return {
        "accuracy": accuracy_score(labels, predicted),
        "roc_auc": roc_auc_score(labels, scores),
        "precision": precision_score(labels, predicted, zero_division=0),
        "recall": recall_score(labels, predicted, zero_division=0),
        "f1": f1_score(labels, predicted, zero_division=0),
        "average_precision": average_precision_score(labels, scores),
    }


def risk_band(scores):
    return np.select(
        [scores < LOW_BAND_LIMIT, scores < HIGH_BAND_LIMIT], ["Low", "Medium"], default="High"
    )


def train_models(loans, validation_start, test_start):
    dates = loans["origination_date"]
    cohorts = np.select(
        [dates < validation_start, dates < test_start], ["Train", "Validation"], default="Test"
    )
    splits = {name: loans.loc[cohorts == name] for name in ["Train", "Validation", "Test"]}
    for name, subset in splits.items():
        if subset["defaulted"].nunique() != 2:
            raise ValueError(f"{name} must contain both label classes. Check split dates and data.")
    training, validation, test = splits.values()
    candidates = {
        "Logistic regression": LogisticRegression(max_iter=1000, random_state=42),
        "Gradient boosting": HistGradientBoostingClassifier(
            max_iter=220, max_leaf_nodes=15, l2_regularization=1, random_state=42
        ),
    }
    models, results = {}, {}
    for name, estimator in candidates.items():
        pipeline = build_pipeline(estimator)
        pipeline.fit(training[FEATURES], training["defaulted"])
        validation_scores = pipeline.predict_proba(validation[FEATURES])[:, 1]
        threshold = get_threshold(validation["defaulted"], validation_scores)
        results[name] = {
            "threshold": threshold,
            "validation": evaluate(validation["defaulted"], validation_scores, threshold),
        }
        models[name] = pipeline

    # Choose the model before computing any test metrics.
    selected = max(results, key=lambda name: results[name]["validation"]["average_precision"])
    test_labels = test["defaulted"]
    for name, pipeline in models.items():
        test_scores = pipeline.predict_proba(test[FEATURES])[:, 1]
        results[name]["test"] = evaluate(test_labels, test_scores, results[name]["threshold"])

    threshold = results[selected]["threshold"]
    scores = models[selected].predict_proba(test[FEATURES])[:, 1]
    predicted = (scores >= threshold).astype(int)
    matrix = confusion_matrix(test_labels, predicted, labels=[0, 1]).tolist()
    report = {
        "selected_model": selected,
        "threshold": threshold,
        "results": results,
        "splits": {
            name: {
                "rows": len(subset),
                "from": str(subset.origination_date.min().date()),
                "through": str(subset.origination_date.max().date()),
            }
            for name, subset in splits.items()
        },
        "test_default_rate": float(test_labels.mean()),
        "majority_accuracy": accuracy_score(
            test_labels, np.full(len(test), training["defaulted"].mode().iloc[0])
        ),
        "confusion_matrix": matrix,
    }
    portfolio = loans.copy()
    portfolio["origination_date"] = dates.dt.strftime("%Y-%m-%d")
    portfolio["origination_month"] = dates.dt.strftime("%Y-%m")
    portfolio["cohort"] = cohorts
    # Populate model outputs only for loans held back from training and selection.
    portfolio["risk_band"] = "Unscored"
    portfolio.loc[test.index, "risk_band"] = risk_band(scores)
    portfolio["default_probability"] = np.nan
    portfolio.loc[test.index, "default_probability"] = scores
    portfolio["predicted_default"] = pd.Series(pd.NA, index=portfolio.index, dtype="Int64")
    portfolio.loc[test.index, "predicted_default"] = predicted
    return portfolio, report, models[selected]


def write_outputs(output, portfolio, report, pipeline):
    output.mkdir(parents=True, exist_ok=True)
    # Write the database separately and replace it only after all SQL has succeeded.
    with tempfile.TemporaryDirectory(dir=output) as temp:
        database = Path(temp) / "riskvision.sqlite"
        with closing(sqlite3.connect(database)) as connection, connection:
            portfolio.to_sql("loans", connection, index=False)
            connection.executescript((ROOT / "sql" / "reporting.sql").read_text(encoding="utf-8"))
            segments = pd.read_sql_query("SELECT * FROM preview_segments ORDER BY 1, 2, 3", connection)
        database.replace(output / "riskvision.sqlite")
    portfolio.to_csv(output / "loan_portfolio.csv", index=False)
    joblib.dump(
        {"pipeline": pipeline, "threshold": report["threshold"]}, output / "model.joblib", compress=3
    )
    (output / "metrics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    payload = json.dumps(
        {"segments": segments.to_dict("records"), "report": report}, allow_nan=False
    ).replace("<", "\\u003c")
    preview = (
        (ROOT / "templates" / "dashboard.html")
        .read_text(encoding="utf-8")
        .replace("/* RISK_DATA */ null", payload)
    )
    (output / "dashboard.html").write_text(preview, encoding="utf-8")
    export_powerbi(output / "powerbi", segments, report)


def run(args):
    raw = pd.read_csv(args.csv, dtype={"loan_id": "string"}) if args.csv else generate()
    loans = clean_loans(raw)
    validation_start = pd.Timestamp(args.validation_start)
    test_start = pd.Timestamp(args.test_start)
    if validation_start >= test_start:
        raise ValueError("Validation must begin before test")
    portfolio, report, pipeline = train_models(loans, validation_start, test_start)
    report.update(
        {
            "data_source": "Uploaded labeled CSV" if args.csv else "Synthetic demo",
            "raw_rows": len(raw),
            "clean_rows": len(loans),
            "identical_duplicates_removed": len(raw) - len(loans),
            "missing_feature_cells": {name: int(loans[name].isna().sum()) for name in FEATURES},
        }
    )
    write_outputs(args.output, portfolio, report, pipeline)
    print(json.dumps(report, indent=2))


def score(args):
    records = pd.read_csv(args.csv, dtype={"application_id": "string"})
    features = clean_features(records)
    if features.empty:
        raise ValueError("The scoring CSV needs at least one application")
    artifact = joblib.load(args.model)
    scores = artifact["pipeline"].predict_proba(features)[:, 1]
    results = records.copy()
    results["default_probability"] = scores
    results["risk_band"] = risk_band(scores)
    results["predicted_default"] = (scores >= artifact["threshold"]).astype(int)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    results.to_csv(args.output, index=False)
    print(f"Scored {len(results):,} applications to {args.output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    train = commands.add_parser("train")
    train.add_argument("--csv", type=Path)
    train.add_argument("--validation-start", default="2024-01-01")
    train.add_argument("--test-start", default="2025-01-01")
    train.add_argument("--output", type=Path, default=Path("outputs"))
    train.set_defaults(handler=run)
    predict = commands.add_parser("score")
    predict.add_argument("--csv", required=True, type=Path)
    predict.add_argument("--model", type=Path, default=Path("outputs/model.joblib"))
    predict.add_argument("--output", type=Path, default=Path("outputs/scored_applications.csv"))
    predict.set_defaults(handler=score)
    args = parser.parse_args()
    try:
        args.handler(args)
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
