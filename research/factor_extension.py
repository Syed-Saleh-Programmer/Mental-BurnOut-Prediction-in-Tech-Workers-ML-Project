"""Run the exploratory manager-support and job-satisfaction comparisons."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

from research.analysis import (fixed_sample, metric_values, paired_bootstrap,
                               profile_direction, relationship_profile)
from research.data import load_data_and_manifest, sha256_file, target_column, write_json
from research.package_run import ROOT, verify_run
from research.training import (_bundle, _environment, _save_bundle, build_estimator,
                               choose_f1_threshold, predict_bundle, probability_logit)


COMPARISONS = (
    ("burnout", "catboost", "manager_support_score"),
    ("burnout", "ebm", "manager_support_score"),
    ("intention", "linear", "manager_support_score"),
    ("intention", "catboost", "manager_support_score"),
    ("intention", "linear", "job_satisfaction_score"),
    ("intention", "catboost", "job_satisfaction_score"),
)


def fit_without(reference, omitted, partitions, seed):
    task, family, parameters = (reference[key] for key in ("task", "family", "parameters"))
    features = [feature for feature in reference["features"] if feature != omitted]
    if len(features) != len(reference["features"]) - 1:
        raise ValueError(f"Expected one occurrence of {omitted} in the reference fit")
    n_jobs = reference["n_jobs"]
    training = partitions["train"]
    target = target_column(task)
    estimator = build_estimator(task, family, features, parameters, seed, n_jobs)
    with threadpool_limits(limits=n_jobs):
        estimator.fit(training[features], training[target])
    reduced = _bundle(task, family, f"without_{omitted}", parameters, features, estimator)
    reduced.update(n_jobs=n_jobs, train_ids=training.employee_id.tolist(),
                   calibration_ids=[], threshold_ids=[])
    if task == "intention":
        calibration = partitions["calibration"]
        decision = partitions["threshold"]
        raw = predict_bundle(reduced, calibration, calibrated=False)
        calibrator = LogisticRegression(C=1e6, solver="lbfgs", max_iter=1000, random_state=seed)
        calibrator.fit(probability_logit(raw), calibration[target])
        reduced.update(calibrator=calibrator, calibration_ids=calibration.employee_id.tolist(),
                       threshold_ids=decision.employee_id.tolist())
        reduced["threshold"] = choose_f1_threshold(decision[target], predict_bundle(reduced, decision))
    for key in ("train_ids", "calibration_ids", "threshold_ids"):
        if reduced[key] != reference[key]:
            raise ValueError(f"Reduced and reference model {key} differ")
    return reduced


def compare_models(run, stage, record, omitted, partitions, seed, resamples):
    task, family = record["task"], record["family"]
    name = f"{task}_{family}_without_{omitted}"
    print(f"Training {name}", flush=True)
    reference = joblib.load(run / record["bundle_path"])
    reduced = fit_without(reference, omitted, partitions, seed)
    test = partitions["test"]
    y = test[target_column(task)].to_numpy()
    existing = pd.read_csv(run / record["prediction_path"])
    np.testing.assert_array_equal(existing.employee_id.to_numpy(), test.employee_id.to_numpy())
    np.testing.assert_allclose(existing.y_true.to_numpy(), y, rtol=0, atol=1e-12)
    full_prediction = existing["probability" if task == "intention" else "prediction"].to_numpy()
    np.testing.assert_allclose(predict_bundle(reference, test), full_prediction, rtol=1e-10, atol=1e-10)
    prediction = predict_bundle(reduced, test)

    model_path = Path("models") / f"{name}.joblib"
    predictions_path = model_path.with_suffix(".predictions.csv")
    _save_bundle(stage / model_path, reduced)
    exported = pd.DataFrame({"employee_id": test.employee_id.to_numpy(), "y_true": y,
                             "prediction": prediction})
    if task == "intention":
        exported = exported.rename(columns={"prediction": "probability"})
        exported["probability_raw"] = predict_bundle(reduced, test, calibrated=False)
        exported["prediction"] = (prediction >= reduced["threshold"]).astype(int)
    exported.to_csv(stage / predictions_path, index=False)

    saved = joblib.load(stage / model_path)
    saved_predictions = pd.read_csv(stage / predictions_path)
    predicted_column = "probability" if task == "intention" else "prediction"
    np.testing.assert_array_equal(saved_predictions.employee_id.to_numpy(), test.employee_id.to_numpy())
    np.testing.assert_allclose(predict_bundle(saved, test), saved_predictions[predicted_column],
                               rtol=1e-10, atol=1e-10)
    if task == "intention":
        np.testing.assert_allclose(predict_bundle(saved, test, calibrated=False),
                                   saved_predictions.probability_raw, rtol=1e-10, atol=1e-10)
        np.testing.assert_array_equal(prediction >= saved["threshold"], saved_predictions.prediction)

    full_scores = metric_values(y, full_prediction, task, reference["threshold"])
    reduced_scores = metric_values(y, prediction, task, reduced["threshold"])
    intervals = paired_bootstrap(y, full_prediction, task, reference["threshold"], other=prediction,
                                 other_threshold=reduced["threshold"], resamples=resamples, seed=seed)
    intervals["comparison"] = "with_factor_minus_without_factor"
    for column, value in (("factor", omitted), ("task", task), ("family", family)):
        intervals.insert(0, column, value)
    metric = "average_precision" if task == "intention" else "mae"
    estimate = intervals.loc[intervals.metric.eq(metric)].iloc[0]

    profile = relationship_profile(reference, fixed_sample(test, 1000, seed), partitions["train"], omitted)
    profile.insert(0, "task", task)
    profile.insert(1, "family", family)
    row = {"factor": omitted, "task": task, "family": family, "primary_metric": metric,
           "with_factor": full_scores[metric], "without_factor": reduced_scores[metric],
           "with_minus_without": float(estimate.estimate), "lower_95": float(estimate.lower_95),
           "upper_95": float(estimate.upper_95), "test_rows": len(test),
           "profile_min": float(profile.value.min()), "profile_max": float(profile.value.max()),
           "profile_n": int(profile.n_background.iloc[0]), **profile_direction(profile)}
    check = {"model": model_path.as_posix(), "predictions": predictions_path.as_posix(),
             "reference_model": record["bundle_path"], "rows_reproduced": len(test),
             "features": saved["features"], "threshold_with": reference["threshold"],
             "threshold_without": saved["threshold"], "metrics_with": full_scores,
             "metrics_without": reduced_scores}
    print(f"Verified {name} on {len(test):,} held-out records", flush=True)
    return row, intervals, profile, check


def write_results(path, rows, resamples):
    lines = ["# Manager support and job satisfaction results", "",
             "These exploratory comparisons use the original study's frozen test records and model settings. "
             "The reduced fits omit one factor each. Every intention model retains the burnout score. "
             f"Intervals are unadjusted 95% paired bootstrap intervals with {resamples:,} resamples.", "",
             "| Factor | Outcome | Model | Metric | With factor | Without factor | With minus without | 95% interval |",
             "| --- | --- | --- | --- | ---: | ---: | ---: | --- |"]
    for row in rows:
        lines.append(f"| {row['factor']} | {row['task']} | {row['family']} | {row['primary_metric']} | "
                     f"{row['with_factor']:.6f} | {row['without_factor']:.6f} | "
                     f"{row['with_minus_without']:+.6f} | {row['lower_95']:+.6f} to {row['upper_95']:+.6f} |")
    lines.extend(["", "Lower mean absolute error (MAE) is better for burnout. Higher average precision is better "
                  "for intention to leave. The comparison measures how much predictive information the factor adds "
                  "given the other recorded inputs. The [factor profiles](factor_profiles.csv) describe how model "
                  "predictions change across factor values. Both analyses use the synthetic benchmark. Workplace "
                  "interventions require follow-up evaluation.", "",
                  "[Comparison table](factor_comparisons.csv) · [All metric intervals](factor_intervals.csv) · "
                  "[Model verification and paths](verification.json)", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def run_extension(csv_path: Path, run: Path, resamples: int = 1000) -> dict:
    if resamples < 1:
        raise ValueError("Bootstrap resamples must be positive")
    csv_path, run = csv_path.resolve(), run.resolve()
    index, _ = verify_run(run, ROOT, csv_path=csv_path)
    frame, manifest = load_data_and_manifest(csv_path, run)
    counts = manifest.partition.value_counts().to_dict()
    if len(manifest) != len(frame) or not manifest.employee_id.is_unique or counts != index["partition_counts"]:
        raise ValueError("The original partitions must assign each source record exactly once")
    partitions = {name: frame.iloc[group.row_index.to_numpy()]
                  for name, group in manifest.groupby("partition", sort=False)}
    baselines = {(r["task"], r["family"]): r for r in index["models"] if r["feature_set"] == "full"}
    identity = {"dataset_sha256": index["dataset_sha256"], "source_sha256": sha256_file(__file__),
                "manifest_sha256": sha256_file(run / "manifest.csv"), "resamples": resamples,
                "environment": _environment(), "seed": index["seed"],
                "reference_artifacts": {baselines[task, family][key]: sha256_file(run / baselines[task, family][key])
                                        for task, family, _ in COMPARISONS
                                        for key in ("bundle_path", "prediction_path")}}
    destination = run / "factor-extension"
    if destination.exists():
        report = json.loads((destination / "verification.json").read_text(encoding="utf-8"))
        if report["identity"] != identity:
            raise ValueError("The saved follow-up uses different data, source, settings or dependencies")
        for relative, expected in report["artifact_sha256"].items():
            if sha256_file(destination / relative) != expected:
                raise ValueError(f"Saved follow-up artifact differs from its verification record: {relative}")
        return report

    with TemporaryDirectory(prefix="factor-extension-", dir=run.parent) as temp:
        stage = Path(temp) / "results"
        stage.mkdir()
        rows, intervals, profiles, checks = zip(*(compare_models(
            run, stage, baselines[task, family], omitted, partitions, index["seed"], resamples)
            for task, family, omitted in COMPARISONS))
        pd.DataFrame(rows).to_csv(stage / "factor_comparisons.csv", index=False)
        pd.concat(intervals, ignore_index=True).to_csv(stage / "factor_intervals.csv", index=False)
        pd.concat(profiles, ignore_index=True).to_csv(stage / "factor_profiles.csv", index=False)
        write_results(stage / "RESULTS.md", rows, resamples)
        report = {"status": "passed", "scope": "exploratory_follow_up", "identity": identity,
                  "partition_counts": counts, "models_verified": len(checks), "models": list(checks),
                  "artifact_sha256": {file.relative_to(stage).as_posix(): sha256_file(file)
                                      for file in sorted(stage.rglob("*")) if file.is_file()}}
        write_json(stage / "verification.json", report)
        stage.rename(destination)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True, help="Completed full experiment directory")
    parser.add_argument("--bootstrap", type=int, default=1000)
    args = parser.parse_args()
    report = run_extension(args.data, args.run, resamples=args.bootstrap)
    print(f"{report['status']}: {report['models_verified']} follow-up models in {args.run / 'factor-extension'}")
