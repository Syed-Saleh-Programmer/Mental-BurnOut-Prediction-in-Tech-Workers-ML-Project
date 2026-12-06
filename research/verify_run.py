"""Verify a full experiment's partitions, predictions, and exported evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from research.data import write_json
from research.package_run import verify_run as verify_provenance
from research.training import predict_bundle


def verify_predictions(csv_path: Path, run_dir: Path, rows: int = 64) -> dict:
    root = Path(__file__).resolve().parents[1]
    csv_path, run_dir = csv_path.resolve(), run_dir.resolve()
    index, analysis = verify_provenance(run_dir, root, csv_path=csv_path)
    frame = pd.read_csv(csv_path).set_index("employee_id", drop=False)
    manifest = pd.read_csv(run_dir / "manifest.csv")
    assert manifest.employee_id.is_unique and len(manifest) == len(frame)
    partitions = {name: set(group.employee_id) for name, group in manifest.groupby("partition")}
    assert {key: len(value) for key, value in partitions.items()} == index["partition_counts"]
    assert set.union(*partitions.values()) == set(frame.index)
    expected_folds, checked_folds, checked = {}, set(), []
    for record in [*index["models"], *index["sensitivity_models"]]:
        bundle = joblib.load(run_dir / record["bundle_path"])
        exported = pd.read_csv(run_dir / record["prediction_path"])
        expected_test = partitions["test"]
        expected_train = partitions["train"]
        if record.get("sensitivity"):
            clean_ids = set(frame.index[frame.years_at_company <= frame.years_experience])
            expected_test = expected_test & clean_ids
            expected_train = expected_train & clean_ids
        assert set(exported.employee_id) == expected_test
        assert set(bundle["train_ids"]) == expected_train
        forbidden = {"employee_id", "age", "gender", "country", "job_change_intention",
                     "burnout_level", "phq9_category", "gad7_category", "total_mental_load"}
        assert not forbidden.intersection(bundle["features"])
        if bundle["task"] == "burnout":
            assert "burnout_score" not in bundle["features"]
        else:
            for key in ("calibration", "threshold"):
                expected = partitions[key].copy()
                if record.get("sensitivity"):
                    expected &= clean_ids
                assert set(bundle[f"{key}_ids"]) == expected
        sample = exported.head(rows)
        inputs = frame.loc[sample.employee_id]
        actual = predict_bundle(bundle, inputs)
        column = "probability" if bundle["task"] == "intention" else "prediction"
        np.testing.assert_allclose(actual, sample[column], rtol=1e-10, atol=1e-10)
        if bundle["task"] == "intention":
            np.testing.assert_array_equal(actual >= bundle["threshold"], sample.prediction.astype(bool))
            np.testing.assert_allclose(predict_bundle(bundle, inputs, calibrated=False),
                                       sample.probability_raw, rtol=1e-10, atol=1e-10)
        checked.append({"bundle": record["bundle_path"], "held_out_rows": len(exported),
                        "roundtrip_rows": len(sample),
                        "maximum_absolute_error": float(np.max(np.abs(actual - sample[column])))})
        for relative in record.get("cv_bundle_paths", []):
            if relative in checked_folds:
                continue
            fold = joblib.load(run_dir / relative)
            fit_ids, validation_ids = set(fold["fold_train_ids"]), set(fold["fold_validation_ids"])
            assert not fit_ids.intersection(validation_ids)
            assert fit_ids | validation_ids == partitions["train"]
            pair = (fit_ids, validation_ids)
            if fold["fold"] in expected_folds:
                assert expected_folds[fold["fold"]] == pair
            else:
                expected_folds[fold["fold"]] = pair
            checked_folds.add(relative)
    assert analysis["bootstrap_resamples"] == 1000 and analysis["explanation_rows"] == 1000
    for name in ("metric_intervals", "burnout_information_ablation", "tenure_sensitivity"):
        table = pd.read_csv(run_dir / f"analysis/{name}.csv")
        assert table.resamples.eq(1000).all()
    native = analysis["native_explanations"]
    shap = [value for value in native.values() if value.get("method") == "CatBoost native SHAP"]
    assert len(shap) == 4 and all(value["maximum_additivity_error"] < 1e-5 for value in shap)
    assert len(analysis["novelty_components"]) == 5
    actions = pd.read_csv(run_dir / "analysis/preventive_recommendations.csv")
    assert len(actions) == 4 and actions.feasibility.str.contains("Unverified").all()
    assert actions.employee_relevance.str.contains("Unverified").all()
    report = {"status": "passed", "dataset_sha256": index["dataset_sha256"],
              "rows": len(frame), "model_bundles_checked": len(checked),
              "selected_cv_bundles_checked": len(checked_folds),
              "bootstrap_resamples": 1000, "explanation_rows": 1000,
              "shap_additivity_checks": len(shap), "prediction_roundtrips": checked}
    write_json(run_dir / "verification.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    result = verify_predictions(args.data, args.run)
    print(json.dumps({key: value for key, value in result.items() if key != "prediction_roundtrips"}, indent=2))
