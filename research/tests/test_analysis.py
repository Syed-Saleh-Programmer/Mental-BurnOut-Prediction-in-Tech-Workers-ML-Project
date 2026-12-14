"""Scientific interpretation and evaluation checks for the novelty analysis."""
import numpy as np
import pandas as pd
import pytest

from research.analysis import (
    four_point_contrast, interaction_bins, paired_bootstrap, profile_direction, protective_status,
    recommendation_matrix, subgroup_table,
)


def test_paired_bootstrap_identical_predictions_have_zero_difference():
    y = np.array([0, 0, 1, 1] * 15)
    p = np.array([.1, .4, .6, .9] * 15)
    result = paired_bootstrap(y, p, "intention", other=p.copy(), resamples=20)
    assert (result[["estimate", "lower_95", "upper_95"]] == 0).all().all()
    assert result["metric"].str.contains("average_precision").any()


def test_failed_analysis_rerun_invalidates_old_completion_certificate(tmp_path, monkeypatch):
    import hashlib
    import json
    import research.analysis as analysis
    import research.training as training
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "matplotlib"))
    frame = pd.DataFrame({"employee_id": range(1, 41),
                          "job_change_intention": [0, 1] * 20,
                          "burnout_score": [3., 7.] * 20})
    source = tmp_path / "test-fixture.csv"
    frame.to_csv(source, index=False)
    run = tmp_path / "run"
    (run / "analysis").mkdir(parents=True)
    (run / "analysis/analysis_manifest.json").write_text(json.dumps({"status": "completed"}))
    pd.DataFrame({"employee_id": frame.employee_id,
                  "partition": ["train"] * 20 + ["test"] * 20}).to_csv(run / "manifest.csv", index=False)
    index = {"training_complete": True, "mode": "smoke", "research_results": False,
             "dataset_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
             "models": [{"task": "intention", "feature_set": "full", "family": "linear",
                         "bundle_path": "test-placeholder.joblib"}]}
    (run / "run_index.json").write_text(json.dumps(index))
    monkeypatch.setattr(analysis, "_load_bundle", lambda *args: {})
    def fail_prediction(*args, **kwargs):
        raise RuntimeError("injected analysis failure")
    monkeypatch.setattr(training, "predict_bundle", fail_prediction)
    with pytest.raises(RuntimeError, match="injected analysis failure"):
        analysis.run_analysis(source, run, bootstrap=2, explanation_rows=10)
    certificate = json.loads((run / "analysis/analysis_manifest.json").read_text())
    assert certificate["status"] == "in_progress"


def test_bootstrap_rejects_unpaired_input_and_is_reproducible():
    y, p = np.arange(20.), np.arange(20.) + .2
    with pytest.raises(ValueError, match="equal length"):
        paired_bootstrap(y, p, "burnout", other=p[:-1], resamples=10)
    a = paired_bootstrap(y, p, "burnout", resamples=10)
    b = paired_bootstrap(y, p, "burnout", resamples=10)
    pd.testing.assert_frame_equal(a, b)


def test_protection_requires_direction_importance_and_independent_fold_agreement():
    lowering = "lower_at_higher_values"
    assert protective_status(lowering, .03, [lowering] * 3) == "potentially_protective_association"
    assert protective_status(lowering, -.01, [lowering] * 3) == "insufficient_or_nonmonotonic_evidence"
    assert protective_status(lowering, .03, [lowering]) == "insufficient_stability_evidence"
    assert protective_status(lowering, .03, [lowering, "approximately_flat", "approximately_flat"]) == "inconsistent_across_folds"
    assert protective_status(lowering, .03, [lowering] * 3, validation_only=True).startswith("validation_only")
    assert protective_status("higher_at_higher_values", .03, [lowering] * 3) == "contrary_association"
    assert protective_status(lowering, .03, [lowering] * 3,
                             fold_importances=[.1, -.1, -.1]) == "inconsistent_importance_across_folds"


def test_model_interaction_contrast_distinguishes_addition_from_product():
    background = pd.DataFrame({"x": [0., 1., 2.], "z": [1., 2., 3.]})
    additive = four_point_contrast(lambda rows: rows.x + 2 * rows.z,
                                   background, "x", "z", 1, 3, 2, 5)
    product = four_point_contrast(lambda rows: rows.x * rows.z,
                                  background, "x", "z", 1, 3, 2, 5)
    assert additive["interaction_contrast"] == pytest.approx(0)
    assert product["interaction_contrast"] == pytest.approx(6)


def test_protection_and_recommendations_require_same_fold_direction_and_importance():
    lowering, raising = "lower_at_higher_values", "higher_at_higher_values"
    directions, importances = [lowering, lowering, raising], [-.1, .1, .1]
    assert protective_status(lowering, .03, directions,
                             fold_importances=importances) == "inconsistent_joint_evidence_across_folds"
    evidence = pd.DataFrame([{"feature": "manager_support_score", "direction": lowering,
                              "importance_mean": .03, "fold_directions": directions,
                              "fold_importances": importances,
                              "model": "intention__full__catboost"}])
    manager = recommendation_matrix(evidence).query("condition == 'Manager support'").iloc[0]
    assert manager["supporting_finding_count"] == 0
    assert manager["priority_status"] == "insufficient_model_evidence_not_prioritized"


def test_nonmonotonic_relationship_is_not_labeled_protective():
    profile = pd.DataFrame({"value": [1, 2, 3, 4, 5], "prediction": [2, 1, 0, 1, 2]})
    assert profile_direction(profile)["direction"] == "nonlinear_or_inconsistent"


def test_recommendations_remain_unverified_and_unprioritized_without_evidence():
    evidence = pd.DataFrame(columns=["feature", "direction", "importance_mean", "fold_directions"])
    table = recommendation_matrix(evidence)
    assert len(table) == 4
    assert table["priority_status"].str.startswith("insufficient_model_evidence").all()
    assert table["employee_relevance"].str.contains("Unverified").all()
    assert table["effectiveness"].str.contains("Not evaluated").all()


def test_recommendation_links_a_supported_model_finding_without_claiming_effectiveness():
    direction = "lower_at_higher_values"
    evidence = pd.DataFrame([{"feature": "manager_support_score", "direction": direction,
                              "importance_mean": .02, "fold_directions": [direction] * 3,
                              "model": "intention__full__catboost"}])
    table = recommendation_matrix(evidence)
    manager = table[table["condition"] == "Manager support"].iloc[0]
    assert manager["priority_status"] == "provisional_model_supported_review_candidate"
    assert "manager_support_score" in manager["supporting_findings"]
    assert manager["feasibility"].startswith("Unverified")
    assert recommendation_matrix(evidence, validation_only=True)["priority_status"].str.startswith("validation_only").all()


def test_small_subgroups_do_not_export_performance_metrics():
    frame = pd.DataFrame({"job_role": ["A"] * 20, "gender": ["X"] * 20,
                          "job_change_intention": [0, 1] * 10})
    table = subgroup_table(frame, np.array([.2, .8] * 10), "intention")
    assert table["status"].eq("suppressed_small_group").all()
    assert "average_precision" not in table.columns


def test_interaction_uses_only_complete_pairs_and_suppresses_small_cells():
    frame = pd.DataFrame({"x": [1., 2., np.nan, 3., 4.], "z": [1., 2., 2., 3., 4.],
                          "y": [0., 1., 8., 2., 3.]})
    table = interaction_bins(frame, "x", "z", "y", bins=2, minimum_cell_n=3)
    assert table["n"].sum() == 4
    assert table["reported_mean"].isna().all()
    assert table["mean_outcome"].isna().all()
    empty = interaction_bins(frame.assign(x=np.nan), "x", "z", "y")
    assert empty.empty
