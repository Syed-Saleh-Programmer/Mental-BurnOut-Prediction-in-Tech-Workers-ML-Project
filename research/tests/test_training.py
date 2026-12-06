"""Scientific-contract checks using real source rows, never fabricated results."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from research.data import (SOURCE_COLUMNS, audit_dataset, feature_sets, features_for,
                           make_manifest)
from research.training import (build_estimator, choose_f1_threshold, configurations,
                               predict_bundle, run_training)


SOURCE = Path(__file__).resolve().parents[2] / "data/datasets/mental_health_burnout_tech_2026.csv"


@pytest.fixture(scope="module")
def real_rows():
    return pd.read_csv(SOURCE).sample(n=1200, random_state=42).sort_index()


def test_target_and_identifier_exclusions():
    sets = feature_sets()
    assert [len(sets[key]) for key in ["full", "without_burnout", "workplace"]] == [28, 27, 22]
    forbidden = {"employee_id", "age", "gender", "country", "job_change_intention",
                 "burnout_level", "phq9_category", "gad7_category", "total_mental_load"}
    for features in sets.values():
        assert not forbidden.intersection(features)
    assert "burnout_score" not in features_for("burnout")
    assert "burnout_score" in features_for("intention")
    assert "burnout_score" not in features_for("intention", "without_burnout")


def test_partition_counts_no_overlap_and_reproducibility(real_rows):
    first = make_manifest(real_rows)
    second = make_manifest(real_rows)
    pd.testing.assert_frame_equal(first, second)
    assert first.partition.value_counts().to_dict() == {
        "train": 720, "test": 240, "calibration": 120, "threshold": 120,
    }
    assert first.employee_id.is_unique
    assert set(first.employee_id) == set(real_rows.employee_id)
    assert np.array_equal(real_rows.loc[first.row_index, "employee_id"], first.employee_id)


def test_audit_rejects_changed_schema_duplicate_ids_and_invalid_targets(real_rows):
    audit = audit_dataset(real_rows, strict_source=False)
    assert audit["columns"] == 36
    assert audit["score_category_mismatches"] == {
        "burnout_level": 0, "phq9_category": 0, "gad7_category": 0,
    }
    with pytest.raises(ValueError, match="schema mismatch"):
        audit_dataset(real_rows.assign(unexpected_feature=1), strict_source=False)
    duplicate = real_rows.copy()
    duplicate.iloc[1, duplicate.columns.get_loc("employee_id")] = duplicate.iloc[0].employee_id
    with pytest.raises(ValueError, match="unique"):
        audit_dataset(duplicate, strict_source=False)
    invalid = real_rows.copy()
    invalid.iloc[0, invalid.columns.get_loc("job_change_intention")] = 2
    with pytest.raises(ValueError, match="only 0 and 1"):
        audit_dataset(invalid, strict_source=False)
    with pytest.raises(ValueError, match="100000-row"):
        audit_dataset(real_rows, strict_source=True)


def test_category_inconsistency_is_audited_not_silently_corrected(real_rows):
    changed = real_rows.copy()
    changed.iloc[0, changed.columns.get_loc("burnout_level")] = "not-the-derived-category"
    result = audit_dataset(changed, strict_source=False)
    assert result["score_category_mismatches"]["burnout_level"] == 1


def test_f1_ties_choose_the_higher_threshold():
    # Both the all-positive threshold .1 and threshold .4 obtain F1=2/3.
    assert choose_f1_threshold([1, 0, 0, 1], [.1, .2, .3, .4]) == .4


def test_preprocessing_fits_training_statistics_only(real_rows):
    features = features_for("intention")
    training = real_rows.iloc[:100].copy()
    estimator = build_estimator("intention", "linear", features, configurations("linear")[0])
    estimator.fit(training[features], training.job_change_intention)
    numeric = [column for column in features if pd.api.types.is_numeric_dtype(training[column])]
    fitted = estimator.named_steps["preprocessing"].named_transformers_["numeric"]
    np.testing.assert_allclose(fitted.named_steps["scale"].mean_, training[numeric].mean())
    held_out = real_rows.iloc[100:105].copy()
    held_out.salary_usd = 1e12
    before = fitted.named_steps["scale"].mean_.copy()
    estimator.predict_proba(held_out[features])
    np.testing.assert_array_equal(before, fitted.named_steps["scale"].mean_)


@pytest.fixture(scope="module")
def small_run(tmp_path_factory, real_rows):
    root = tmp_path_factory.mktemp("research_training")
    csv = root / "real-source-subset.csv"
    real_rows.to_csv(csv, index=False)
    output = root / "run"
    index = run_training(csv, output, mode="smoke", families=["linear"], include_sensitivity=True)
    return csv, output, index


def test_saved_bundles_preserve_partition_boundaries_and_roundtrip(small_run):
    csv, output, index = small_run
    frame = pd.read_csv(csv)
    manifest = pd.read_csv(output / "manifest.csv")
    partitions = {name: set(rows.employee_id) for name, rows in manifest.groupby("partition")}
    assert index["training_complete"]
    assert index["result_status"] == "validation-only"
    assert not index["research_results"]
    for record in index["models"]:
        bundle = joblib.load(output / record["bundle_path"])
        assert set(bundle["train_ids"]) == partitions["train"]
        assert not set(bundle["train_ids"]).intersection(partitions["test"])
        if record["task"] == "intention":
            assert set(bundle["calibration_ids"]) == partitions["calibration"]
            assert set(bundle["threshold_ids"]) == partitions["threshold"]
            assert not set(bundle["calibration_ids"]).intersection(bundle["threshold_ids"])
        predictions = pd.read_csv(output / record["prediction_path"])
        held_out = frame.set_index("employee_id").loc[predictions.employee_id].reset_index()
        expected = predictions.probability if record["task"] == "intention" else predictions.prediction
        np.testing.assert_allclose(predict_bundle(bundle, held_out), expected, atol=1e-10)
        for relative in record["cv_bundle_paths"]:
            fold = joblib.load(output / relative)
            assert set(fold["fold_train_ids"]).issubset(partitions["train"])
            assert set(fold["fold_validation_ids"]).issubset(partitions["train"])
            assert not set(fold["fold_train_ids"]).intersection(fold["fold_validation_ids"])


def test_tenure_sensitivity_compares_identical_clean_test_people(small_run):
    csv, output, index = small_run
    frame = pd.read_csv(csv).set_index("employee_id")
    manifest = pd.read_csv(output / "manifest.csv")
    test_ids = set(manifest.loc[manifest.partition == "test", "employee_id"])
    expected_ids = {employee_id for employee_id in test_ids
                    if frame.loc[employee_id, "years_at_company"] <= frame.loc[employee_id, "years_experience"]}
    assert len(index["sensitivity_models"]) == 2
    for record in index["sensitivity_models"]:
        predictions = pd.read_csv(output / record["prediction_path"])
        assert set(predictions.employee_id) == expected_ids
        assert "original_on_same_clean_test" in record


def test_resume_preserves_models_and_rejects_changed_identity(small_run):
    csv, output, index = small_run
    files = [output / record["bundle_path"] for record in index["models"]]
    before = {path: path.stat().st_mtime_ns for path in files}
    repeated = run_training(csv, output, mode="smoke", families=["linear"], include_sensitivity=True)
    assert repeated["preferred_families"] == index["preferred_families"]
    assert before == {path: path.stat().st_mtime_ns for path in files}
    with pytest.raises(ValueError, match="Checkpoint identity differs"):
        run_training(csv, output, mode="smoke", families=["linear"], seed=43)
