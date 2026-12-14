"""Run the verified research models on the application's fixed demo inputs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from research.data import load_data_and_manifest, sha256_file, write_json
from research.package_run import ROOT, verify_run
from research.training import predict_bundle


FAMILIES = {"linear": "Logistic regression", "catboost": "CatBoost", "ebm": "Explainable Boosting Machine",
            "random_forest": "Random Forest", "hist_gradient_boosting": "Histogram Gradient Boosting",
            "dummy": "Dummy baseline"}
LABELS = {"work_hours_per_week": "Weekly work hours", "sleep_hours_per_night": "Nightly sleep",
          "manager_support_score": "Manager support", "job_satisfaction_score": "Job satisfaction",
          "work_life_balance_score": "Work–life balance", "phq9_score": "PHQ-9 score",
          "gad7_score": "GAD-7 score", "ai_tools_daily": "Daily AI tool use"}
GUIDANCE_FACTORS = ("job_satisfaction_score", "manager_support_score", "work_hours_per_week",
                    "sleep_hours_per_night", "deadline_pressure_score", "work_life_balance_score", "autonomy_score")
PRIMARY = {"burnout": "burnout_catboost_full", "intention": "intention_linear_full"}
COHORT_REFERENCES = {*PRIMARY.values(), "burnout_ebm_full", "intention_catboost_full"}
METRICS = {"burnout": ("mae", "rmse", "r2"), "intention": ("average_precision", "roc_auc", "brier", "f1")}


def label(feature):
    return LABELS.get(feature, feature.removesuffix("_score").replace("_", " ").capitalize())


def rows(path, columns):
    data = pd.read_csv(path)[columns]
    return json.loads(data.to_json(orient="records", double_precision=10))


def examples(train, test):
    hours, sleep, support, satisfaction = (train[c] for c in
        ("work_hours_per_week", "sleep_hours_per_night", "manager_support_score", "job_satisfaction_score"))
    groups = (
        ("typical", "Near training medians", test, list(GUIDANCE_FACTORS)),
        ("workload", "Long hours, shorter sleep", test[(test.work_hours_per_week >= hours.quantile(.75)) &
                                                       (test.sleep_hours_per_night <= sleep.quantile(.25))],
         ["work_hours_per_week", "sleep_hours_per_night"]),
        ("support", "Lower manager support", test[test.manager_support_score <= support.quantile(.25)],
         ["manager_support_score"]),
        ("satisfaction", "Lower job satisfaction", test[test.job_satisfaction_score <= satisfaction.quantile(.25)],
         ["job_satisfaction_score"]),
    )
    selected, initial = [], []
    for key, title, candidates, fields in groups:
        candidates = candidates.drop(index=initial, errors="ignore")
        distance = ((candidates[fields] - train[fields].median()).abs() / train[fields].std().replace(0, 1)).sum(axis=1)
        picked = distance.idxmin() if key == "typical" else distance.sort_values().head(40).sample(1, random_state=42).index[0]
        initial.append(picked)
        row = test.loc[picked]
        selected.append({"id": key, "label": title, "work_mode": row.work_mode,
                         "burnout": float(row.burnout_score), "intention": bool(row.job_change_intention)})
    return selected, test.loc[initial]


def feature_references(train, features):
    result = {}
    for feature in features:
        values = train[feature].dropna()
        if pd.api.types.is_numeric_dtype(values):
            points = [float(value) for value in values.quantile([.1, .25, .5, .75, .9]).round(3)]
            if pd.api.types.is_integer_dtype(values):
                points = [int(round(value)) for value in points]
            result[feature] = (points[2], sorted(set(points)))
        else:
            points = values.value_counts().head(5).index.tolist()
            result[feature] = (points[0], points)
    return result


def cohort_sets(test):
    groups = (("all", "Mixed work settings", test),
              *((mode.lower().replace("-", ""), f"{mode} sample", test[test.work_mode == mode])
                for mode in ("Hybrid", "Remote", "On-site")))
    return [(key, title, group.sample(n=240, random_state=42)) for key, title, group in groups]


def sample_curves(bundle, selected, profiles, references):
    output = {}
    for meta, (_, row) in zip(selected, profiles.iterrows(), strict=True):
        variants = [row]
        slices = []
        for name in bundle["features"]:
            reference, grid = references[name]
            start = len(variants)
            for point in grid:
                changed = row.copy()
                changed[name] = point
                variants.append(changed)
            slices.append((name, reference, grid, start))
        predicted = predict_bundle(bundle, pd.DataFrame(variants)).round(8)
        value = float(predicted[0])
        result = []
        for name, reference, grid, start in slices:
            estimate = float(predicted[start + grid.index(reference)])
            observed = row[name]
            result.append({"id": name, "label": label(name), "observed": observed if isinstance(observed, str) else float(observed),
                           "reference": reference, "estimate": estimate, "delta": round(estimate - value, 8),
                           "curve": [[point, float(p)] for point, p in zip(grid, predicted[start:start + len(grid)])]})
        output[meta["id"]] = {"value": value, "factors": sorted(result, key=lambda f: -abs(f["delta"]))}
    return output


def cohort_predictions(bundle, cohort, references, compare_factors):
    used = [name for name in GUIDANCE_FACTORS if name in bundle["features"] and compare_factors]
    frames = [cohort, *(cohort.assign(**{name: references[name][0]}) for name in used)]
    estimates = predict_bundle(bundle, pd.concat(frames, ignore_index=True)).reshape(len(frames), len(cohort)).mean(axis=1)
    return float(estimates[0]), {name: round(float(estimate - estimates[0]), 8)
                                 for name, estimate in zip(used, estimates[1:], strict=True)}


def export_demo(source, run, output):
    index, _ = verify_run(run, ROOT, csv_path=source)
    extension = run / "factor-extension"
    followup = json.loads((extension / "verification.json").read_text(encoding="utf-8"))
    if (followup["status"] != "passed" or followup["identity"]["dataset_sha256"] != index["dataset_sha256"]
            or followup["identity"]["manifest_sha256"] != sha256_file(run / "manifest.csv")):
        raise ValueError("The follow-up must match the verified full run")
    for relative, expected in followup["artifact_sha256"].items():
        if sha256_file(extension / relative) != expected:
            raise ValueError(f"Follow-up artifact hash mismatch: {relative}")

    frame, manifest = load_data_and_manifest(source, run)
    train, test = (frame.iloc[manifest.loc[manifest.partition.eq(name), "row_index"].to_numpy()]
                   for name in ("train", "test"))
    selected, profiles = examples(train, test[test.years_at_company <= test.years_experience])
    cohort_frames = cohort_sets(test)
    records = [{**record, "path": run / record["bundle_path"], "n": len(test) if not record.get("sensitivity")
                else int((test.years_at_company <= test.years_experience).sum())}
               for record in [*index["models"], *index["sensitivity_models"]]]
    records.extend({"path": extension / record["model"], "metrics": record["metrics_without"],
                    "reference": Path(record["reference_model"]).stem,
                    "prediction_path": extension / record["predictions"],
                    "features": record["features"], "n": record["rows_reproduced"], "followup": True}
                   for record in followup["models"])
    references = feature_references(train, sorted({f for record in records for f in record["features"]}))
    cohorts = {key: {"id": key, "label": title, "n": len(group), "predictions": {}, "signals": [
        {"id": name, "label": label(name), "mean": round(float(group[name].mean()), 4),
         "reference": references[name][0], "burnout_delta": None, "intention_delta": None}
        for name in GUIDANCE_FACTORS]} for key, title, group in cohort_frames}
    models, outputs = [], {}
    for record in records:
        path = record["path"]
        bundle = joblib.load(path)
        model_id, task, family = path.stem, bundle["task"], bundle["family"]
        family_name = "Ridge regression" if task == "burnout" and family == "linear" else FAMILIES[family]
        scope = bundle["feature_set"]
        variant = {"full": "Full model", "workplace": "Workplace and recovery inputs", "without_burnout": "Without burnout"}.get(scope)
        if record.get("sensitivity"):
            variant = "Tenure-clean sensitivity"
        if record.get("followup"):
            variant = f"Without {label(scope.removeprefix('without_')).lower()}"
        comparison = record.get("reference")
        if not comparison and (scope != "full" or record.get("sensitivity")):
            comparison = f"{task}_{family}_full"
        if not comparison and model_id != PRIMARY[task]:
            comparison = PRIMARY[task]
        models.append({"id": model_id, "task": task, "family": family_name, "variant": variant, "reference": comparison,
                       "preferred": PRIMARY[task] == model_id, "test_n": record["n"],
                       "features": len(bundle["features"]), "threshold": float(bundle["threshold"]) if task == "intention" else None,
                       "metrics": {key: record["metrics"][key] for key in METRICS[task]}})
        outputs[model_id] = sample_curves(bundle, selected, profiles, references)
        prediction_path = record["prediction_path"]
        saved = pd.read_csv(run / prediction_path).set_index("employee_id")
        column = "probability" if task == "intention" else "prediction"
        expected = saved.loc[profiles.employee_id.to_numpy(), column].to_numpy()
        np.testing.assert_allclose([result["value"] for result in outputs[model_id].values()], expected, atol=1e-8, rtol=0)
        if model_id in COHORT_REFERENCES or record.get("followup"):
            for key, _, group in cohort_frames:
                value, deltas = cohort_predictions(bundle, group, references, model_id == PRIMARY[task])
                cohorts[key]["predictions"][model_id] = round(value, 8)
                for signal in cohorts[key]["signals"]:
                    if signal["id"] in deltas:
                        signal[f"{task}_delta"] = deltas[signal["id"]]
        print(f"Exported demo scores for {model_id}", flush=True)

    analysis = run / "analysis"
    interaction = rows(analysis / "requested_pair_model_interactions.csv", [
        "model", "task", "first_factor", "second_factor", "fold", "interaction_contrast", "scale"])
    evidence = {"followup": rows(extension / "factor_comparisons.csv", [
        "factor", "task", "family", "primary_metric", "with_factor", "without_factor", "with_minus_without", "lower_95", "upper_95"]),
        "burnout": [row for row in rows(analysis / "burnout_information_ablation.csv", [
            "family", "metric", "estimate", "lower_95", "upper_95"]) if row["metric"] == "average_precision"],
        "protective": rows(analysis / "protective_factor_shortlist.csv", [
            "model", "task", "feature", "direction", "importance_mean", "protective_status"]),
        "interactions": [row for row in interaction if row["fold"] == "final"],
        "actions": rows(analysis / "preventive_recommendations.csv", ["condition", "proposed_action", "external_evidence"])}
    study = {"n": len(frame), "test_n": len(test), "model_n": len(models), "factor_labels": {key: label(key) for key in references},
             "data_sha256": index["dataset_sha256"], "preferred": PRIMARY}
    write_json(output, {"study": study, "models": models, "samples": selected,
                        "examples": outputs, "cohorts": cohorts, "evidence": evidence})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "data/demo/workplace_research.json")
    args = parser.parse_args()
    export_demo(args.data.resolve(), args.run.resolve(), args.output.resolve())
