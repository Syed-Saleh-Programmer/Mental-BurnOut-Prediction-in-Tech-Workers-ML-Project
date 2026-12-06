"""CPU training with sealed test data, separate calibration and resumable fits.

The old application artifact is never loaded or overwritten. Smoke runs use
real source rows but reduced budgets and are explicitly validation-only.
"""
from __future__ import annotations

import importlib.util
import json
import os
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import (HistGradientBoostingClassifier, HistGradientBoostingRegressor,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (accuracy_score, average_precision_score, balanced_accuracy_score,
                             brier_score_loss, confusion_matrix, f1_score, log_loss,
                             mean_absolute_error, mean_squared_error, precision_recall_curve,
                             precision_score, r2_score, recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from threadpoolctl import threadpool_limits

from .data import (SOURCE_CATEGORICAL, audit_dataset, feature_sets, features_for,
                   joint_strata, load_data_and_manifest, make_manifest, sha256_file,
                   target_column, write_json)


FAMILIES = ("linear", "random_forest", "hist_gradient_boosting", "catboost", "ebm")
ALIASES = {"rf": "random_forest", "histgb": "hist_gradient_boosting", "lr": "linear",
           "ridge": "linear"}
PROTOCOL_VERSION = "1.0.0"


class NativeEstimator(BaseEstimator):
    """Keep native categorical semantics and reproducible missing-value handling."""

    def __init__(self, model, categorical):
        self.model = model
        self.categorical = categorical

    def _prepare(self, frame):
        result = frame.copy()
        for column in self.categorical:
            result[column] = result[column].astype(object).where(result[column].notna(), "__MISSING__").astype(str)
        return result

    def fit(self, X, y):
        self.model.fit(self._prepare(X), y)
        if hasattr(self.model, "classes_"):
            self.classes_ = self.model.classes_
        self.feature_names_in_ = np.asarray(X.columns, dtype=object)
        return self

    def predict(self, X):
        return self.model.predict(self._prepare(X))

    def predict_proba(self, X):
        return self.model.predict_proba(self._prepare(X))


def probability_logit(probability):
    probability = np.clip(np.asarray(probability, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(probability / (1 - probability)).reshape(-1, 1)


def predict_bundle(bundle: dict, X: pd.DataFrame, calibrated: bool = True) -> np.ndarray:
    """Return score predictions or positive-class probabilities in saved feature order."""
    missing = sorted(set(bundle["features"]) - set(X.columns))
    if missing:
        raise ValueError(f"Missing model inputs: {missing}")
    inputs = X.loc[:, bundle["features"]]
    estimator = bundle["estimator"]
    if bundle["task"] == "burnout":
        with threadpool_limits(limits=bundle.get("n_jobs", 2)):
            prediction = np.asarray(estimator.predict(inputs), dtype=float).reshape(-1)
        if not np.isfinite(prediction).all():
            raise ValueError("Nonfinite model predictions")
        return prediction
    classes = np.asarray(estimator.classes_)
    positive = np.flatnonzero(classes == 1)
    if len(positive) != 1:
        raise ValueError(f"Expected a positive class labeled 1, received {classes}")
    with threadpool_limits(limits=bundle.get("n_jobs", 2)):
        probability = np.asarray(estimator.predict_proba(inputs), dtype=float)[:, positive[0]]
    if calibrated and bundle.get("calibrator") is not None:
        calibrator = bundle["calibrator"]
        positive_cal = int(np.flatnonzero(np.asarray(calibrator.classes_) == 1)[0])
        probability = calibrator.predict_proba(probability_logit(probability))[:, positive_cal]
    if not np.isfinite(probability).all():
        raise ValueError("Nonfinite model predictions")
    return probability


def choose_f1_threshold(y_true, probabilities) -> float:
    """Use only the decision partition; choose the highest threshold in exact ties."""
    precision, recall, thresholds = precision_recall_curve(y_true, probabilities)
    numerator = 2 * precision[:-1] * recall[:-1]
    denominator = precision[:-1] + recall[:-1]
    scores = np.divide(numerator, denominator, out=np.zeros_like(numerator), where=denominator > 0)
    if not len(thresholds):
        return .5
    tied = np.isclose(scores, scores.max(), rtol=0, atol=1e-12)
    return float(thresholds[tied].max())


def classification_metrics(y_true, probabilities, threshold=.5) -> dict:
    probabilities = np.asarray(probabilities, dtype=float)
    predicted = probabilities >= threshold
    result = {
        "average_precision": float(average_precision_score(y_true, probabilities)),
        "roc_auc": float(roc_auc_score(y_true, probabilities)),
        "brier": float(brier_score_loss(y_true, probabilities)),
        "log_loss": float(log_loss(y_true, probabilities, labels=[0, 1])),
        "f1": float(f1_score(y_true, predicted, zero_division=0)),
        "precision": float(precision_score(y_true, predicted, zero_division=0)),
        "recall": float(recall_score(y_true, predicted, zero_division=0)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, predicted)),
        "accuracy": float(accuracy_score(y_true, predicted)),
        "flag_rate": float(predicted.mean()), "threshold": float(threshold),
        "confusion_matrix": confusion_matrix(y_true, predicted, labels=[0, 1]).tolist(),
    }
    return result


def regression_metrics(y_true, prediction) -> dict:
    prediction = np.asarray(prediction, dtype=float)
    return {"mae": float(mean_absolute_error(y_true, prediction)),
            "rmse": float(np.sqrt(mean_squared_error(y_true, prediction))),
            "r2": float(r2_score(y_true, prediction)),
            "outside_source_scale_fraction": float(((prediction < 0) | (prediction > 10)).mean())}


def configurations(family: str, mode: str = "full") -> list[dict]:
    smoke = mode == "smoke"
    if family == "linear":
        return [{"C": 1., "alpha": 1., "max_iter": 2000}]
    if family == "random_forest":
        return [{"n_estimators": 20 if smoke else 200, "max_depth": 6 if smoke else 16,
                 "min_samples_leaf": 10}]
    if family == "hist_gradient_boosting":
        return [{"max_iter": 30 if smoke else 300, "learning_rate": .05,
                 "max_leaf_nodes": 31, "min_samples_leaf": 30, "l2_regularization": 1.}]
    if family == "catboost":
        return [{"depth": depth, "iterations": 40 if smoke else 500,
                 "learning_rate": .05, "l2_leaf_reg": 3.} for depth in (4, 6)]
    if family == "ebm":
        return [{"interactions": interactions, "max_bins": 128,
                 "outer_bags": 2 if smoke else 4, "max_rounds": 60 if smoke else 2000,
                 "learning_rate": .03, "early_stopping_rounds": 10 if smoke else 50,
                 "validation_size": .15} for interactions in (0, 5)]
    if family == "dummy":
        return [{}]
    raise ValueError(f"Unknown model family: {family}")


def build_estimator(task: str, family: str, features: list[str], parameters: dict,
                    seed: int = 42, n_jobs: int = 2):
    categorical = [column for column in features if column in SOURCE_CATEGORICAL]
    numeric = [column for column in features if column not in categorical]
    classification = task == "intention"
    if family == "catboost":
        from catboost import CatBoostClassifier, CatBoostRegressor
        constructor = CatBoostClassifier if classification else CatBoostRegressor
        native = constructor(**parameters, random_seed=seed, thread_count=n_jobs,
                             task_type="CPU", verbose=False, allow_writing_files=False,
                             cat_features=categorical,
                             loss_function="Logloss" if classification else "RMSE")
        return NativeEstimator(native, categorical)
    if family == "ebm":
        from interpret.glassbox import ExplainableBoostingClassifier, ExplainableBoostingRegressor
        constructor = ExplainableBoostingClassifier if classification else ExplainableBoostingRegressor
        native = constructor(**parameters, random_state=seed, n_jobs=n_jobs,
                             feature_names=features,
                             feature_types=["nominal" if column in categorical else "continuous"
                                            for column in features])
        return NativeEstimator(native, categorical)
    numeric_steps = [("impute", SimpleImputer(strategy="median", keep_empty_features=True))]
    if family == "linear":
        numeric_steps.append(("scale", StandardScaler()))
    preprocessing = ColumnTransformer([
        ("numeric", Pipeline(numeric_steps), numeric),
        ("categorical", Pipeline([
            ("impute", SimpleImputer(strategy="most_frequent", keep_empty_features=True)),
            ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False, dtype=np.float32)),
        ]), categorical),
    ], remainder="drop", verbose_feature_names_out=False)
    if family == "linear":
        model = (LogisticRegression(C=parameters["C"], max_iter=parameters["max_iter"],
                                    random_state=seed) if classification else Ridge(alpha=parameters["alpha"]))
    elif family == "random_forest":
        constructor = RandomForestClassifier if classification else RandomForestRegressor
        model = constructor(**parameters, random_state=seed, n_jobs=n_jobs)
    elif family == "hist_gradient_boosting":
        constructor = HistGradientBoostingClassifier if classification else HistGradientBoostingRegressor
        model = constructor(**parameters, random_state=seed, early_stopping=True, validation_fraction=.1)
    elif family == "dummy":
        model = DummyClassifier(strategy="prior") if classification else DummyRegressor(strategy="median")
    else:
        raise ValueError(f"Unknown family {family}")
    return Pipeline([("preprocessing", preprocessing), ("model", model)])


def _bundle(task, family, feature_set, parameters, features, estimator):
    return {"task": task, "family": family, "feature_set": feature_set,
            "parameters": parameters, "features": features, "estimator": estimator,
            "calibrator": None, "threshold": .5, "protocol_version": PROTOCOL_VERSION,
            "probability_clip": [1e-6, 1 - 1e-6], "n_jobs": 2,
            "interpretation": "Cross-sectional source indicator prediction; not a causal or clinical model."}


def _save_bundle(path: Path, bundle: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    joblib.dump(bundle, temporary, compress=3)
    temporary.replace(path)


def _check_dependencies(families):
    needed = {"catboost": "catboost", "ebm": "interpret"}
    absent = [package for family, package in needed.items()
              if family in families and importlib.util.find_spec(package) is None]
    if absent:
        raise ImportError("Missing required research packages: " + ", ".join(absent) +
                          ". Install requirements-research.txt; families are never silently skipped.")


def _fit_cv(frame, training, task, family, mode, output, seed, n_jobs):
    features = features_for(task)
    strata = joint_strata(training)
    splitter = StratifiedKFold(n_splits=3, shuffle=True, random_state=seed)
    results, candidates = [], []
    for config_index, parameters in enumerate(configurations(family, mode)):
        scores, paths = [], []
        for fold, (train_position, validation_position) in enumerate(splitter.split(training, strata)):
            fit_frame = training.iloc[train_position]
            validation = training.iloc[validation_position]
            relative = f"cv/{task}_{family}_c{config_index}_fold{fold}.joblib"
            path = output / relative
            score_path = path.with_suffix(".json")
            if path.exists() and score_path.exists():
                checkpoint = json.loads(score_path.read_text(encoding="utf-8"))
                if checkpoint["bundle_sha256"] != sha256_file(path):
                    raise ValueError(f"Corrupted CV checkpoint: {path}")
                score = checkpoint["score"]
            else:
                estimator = build_estimator(task, family, features, parameters, seed, n_jobs)
                with threadpool_limits(limits=n_jobs):
                    estimator.fit(fit_frame[features], fit_frame[target_column(task)])
                    bundle = _bundle(task, family, "full", parameters, features, estimator)
                    bundle["n_jobs"] = n_jobs
                    prediction = predict_bundle(bundle, validation, calibrated=False)
                score = (float(average_precision_score(validation.job_change_intention, prediction))
                         if task == "intention" else
                         -float(mean_absolute_error(validation.burnout_score, prediction)))
                bundle.update({"fold": fold, "fold_train_ids": fit_frame.employee_id.tolist(),
                               "fold_validation_ids": validation.employee_id.tolist()})
                _save_bundle(path, bundle)
                write_json(score_path, {"score": score, "bundle_sha256": sha256_file(path)})
            scores.append(score)
            paths.append(relative)
            results.append({"task": task, "feature_set": "full", "family": family,
                            "config_index": config_index, "parameters_json": json.dumps(parameters, sort_keys=True),
                            "fold": fold, "score": score})
            print(f"CV {task}/{family}/config{config_index}/fold{fold}: {score:.5f}", flush=True)
        candidates.append({"parameters": parameters, "mean_score": float(np.mean(scores)),
                           "std_score": float(np.std(scores)), "cv_bundle_paths": paths,
                           "config_index": config_index})
    # Configurations are deliberately ordered from simpler to more complex.
    best = candidates[0]
    for candidate in candidates[1:]:
        if candidate["mean_score"] > best["mean_score"] + 1e-12:
            best = candidate
    return best, results, candidates


def _fit_final(partitions, task, family, feature_set, parameters, output, seed, n_jobs,
               *, relative=None, selected_cv=None, sensitivity=False):
    features = features_for(task, feature_set)
    name = relative or f"models/{task}_{family}_{feature_set}.joblib"
    path = output / name
    metric_path = path.with_suffix(".metrics.json")
    prediction_path = Path(name).with_suffix(".predictions.csv").as_posix()
    training = partitions["train"]
    if path.exists() and metric_path.exists() and (output / prediction_path).exists():
        checkpoint = json.loads(metric_path.read_text(encoding="utf-8"))
        if checkpoint["bundle_sha256"] != sha256_file(path):
            raise ValueError(f"Corrupted model checkpoint: {path}")
        metrics = checkpoint["metrics"]
    else:
        estimator = build_estimator(task, family, features, parameters, seed, n_jobs)
        with threadpool_limits(limits=n_jobs):
            estimator.fit(training[features], training[target_column(task)])
        bundle = _bundle(task, family, feature_set, parameters, features, estimator)
        bundle["n_jobs"] = n_jobs
        bundle["train_ids"] = training.employee_id.tolist()
        bundle["calibration_ids"] = []
        bundle["threshold_ids"] = []
        if task == "intention":
            calibration = partitions["calibration"]
            raw = predict_bundle(bundle, calibration, calibrated=False)
            calibrator = LogisticRegression(C=1e6, solver="lbfgs", max_iter=1000, random_state=seed)
            calibrator.fit(probability_logit(raw), calibration.job_change_intention)
            bundle["calibrator"] = calibrator
            bundle["calibration_ids"] = calibration.employee_id.tolist()
            decision = partitions["threshold"]
            probability = predict_bundle(bundle, decision)
            bundle["threshold"] = choose_f1_threshold(decision.job_change_intention, probability)
            bundle["threshold_ids"] = decision.employee_id.tolist()
        test = partitions["test"]
        with threadpool_limits(limits=n_jobs):
            prediction = predict_bundle(bundle, test)
        exported = pd.DataFrame({"employee_id": test.employee_id.to_numpy(),
                                 "y_true": test[target_column(task)].to_numpy()})
        if task == "intention":
            exported["probability_raw"] = predict_bundle(bundle, test, calibrated=False)
            exported["probability"] = prediction
            exported["prediction"] = (prediction >= bundle["threshold"]).astype(int)
            exported["prediction_at_0_5"] = (prediction >= .5).astype(int)
            metrics = classification_metrics(test.job_change_intention, prediction, bundle["threshold"])
            metrics["at_0_5"] = classification_metrics(test.job_change_intention, prediction, .5)
        else:
            exported["prediction"] = prediction
            metrics = regression_metrics(test.burnout_score, prediction)
        _save_bundle(path, bundle)
        exported.to_csv(output / prediction_path, index=False)
        write_json(metric_path, {"metrics": metrics, "bundle_sha256": sha256_file(path)})
    record = {"task": task, "family": family, "feature_set": feature_set,
              "bundle_path": name, "prediction_path": prediction_path,
              "metrics_path": metric_path.relative_to(output).as_posix(), "metrics": metrics,
              "parameters": parameters, "features": features, "preferred": False,
              "cv_bundle_paths": [], "cv_score": None,
              "cv_metric": "average_precision" if task == "intention" else "negative_mae",
              "sensitivity": "tenure_clean" if sensitivity else None}
    if selected_cv:
        record["cv_bundle_paths"] = selected_cv["cv_bundle_paths"]
        record["cv_score"] = selected_cv["mean_score"]
    print(f"Saved {task}/{family}/{feature_set}" + (" (tenure-clean sensitivity)" if sensitivity else ""), flush=True)
    return record


def _environment():
    from importlib.metadata import PackageNotFoundError, version
    packages = {}
    for package in ["numpy", "pandas", "scipy", "scikit-learn", "catboost", "interpret-core",
                    "shap", "matplotlib", "joblib", "threadpoolctl"]:
        try:
            packages[package] = version(package)
        except PackageNotFoundError:
            packages[package] = "not installed"
    return {"python": sys.version, "python_version": platform.python_version(),
            "platform": platform.platform(), "processor": platform.processor(),
            "logical_cpu_count": os.cpu_count(), "packages": packages}


def run_training(csv_path, output_dir, mode="full", families=None, seed=42, n_jobs=2,
                 smoke_rows=1200, include_sensitivity=True) -> dict:
    """Train the prespecified suite; choose models with CV, never final test scores.

    An explicit subset of families is supported for technical validation and is
    labeled partial. Full manuscript results require all five model families.
    """
    if mode not in {"full", "smoke"}:
        raise ValueError("mode must be 'full' or 'smoke'")
    if n_jobs < 1:
        raise ValueError("n_jobs must be positive")
    families = tuple(ALIASES.get(family, family) for family in (families or FAMILIES))
    if len(set(families)) != len(families) or any(family not in FAMILIES for family in families):
        raise ValueError(f"families must be a unique selection from {FAMILIES}")
    _check_dependencies(families)
    csv_path = Path(csv_path).resolve()
    if not csv_path.is_file():
        raise FileNotFoundError(f"Research CSV not found: {csv_path}; no fallback data are generated")
    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    dataset_hash = sha256_file(csv_path)
    source = pd.read_csv(csv_path)
    audit = audit_dataset(source, strict_source=(mode == "full"))
    environment = _environment()
    identity = {
        "protocol_version": PROTOCOL_VERSION, "dataset_sha256": dataset_hash,
        "mode": mode, "families": list(families), "seed": seed, "n_jobs": n_jobs,
        "smoke_rows": smoke_rows if mode == "smoke" else None,
        "include_sensitivity": include_sensitivity,
        "implementation_sha256": {"data": sha256_file(Path(__file__).with_name("data.py")),
                                  "training": sha256_file(__file__)},
        "feature_sets": feature_sets(),
        "environment": {"python_version": environment["python_version"],
                        "packages": environment["packages"]},
    }
    identity_path = output / "run_identity.json"
    if identity_path.exists():
        previous = json.loads(identity_path.read_text(encoding="utf-8"))
        if previous != identity:
            raise ValueError("Checkpoint identity differs from this data/configuration/code/environment. "
                             "Choose a new output directory instead of mixing experiments.")
    else:
        if any((output / folder).exists() for folder in ["models", "cv"]):
            raise ValueError("Refusing unverified preexisting model checkpoints without run identity")
        write_json(identity_path, identity)
    write_json(output / "audit.json", audit)
    environment_path = output / "environment.json"
    if environment_path.exists():
        initial_environment = json.loads(environment_path.read_text(encoding="utf-8"))
        if (initial_environment["python_version"] != environment["python_version"] or
                initial_environment["packages"] != environment["packages"]):
            raise ValueError("Saved environment record differs from the current interpreter/packages")
    else:
        write_json(environment_path, environment)
    lock_path = output / "requirements-resolved.txt"
    if not lock_path.exists():
        import subprocess
        freeze = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True)
        lock_path.write_text(freeze.stdout, encoding="utf-8")
        if freeze.returncode:
            (output / "pip-freeze-error.txt").write_text(freeze.stderr, encoding="utf-8")
    if mode == "smoke" and len(source) > smoke_rows:
        selected, _ = train_test_split(source.index.to_numpy(), train_size=smoke_rows,
                                      stratify=joint_strata(source), random_state=seed)
        data = source.loc[selected].sort_index()
    else:
        data = source
    manifest_path = output / "manifest.csv"
    expected_manifest = make_manifest(data, seed)
    if manifest_path.exists():
        actual_manifest = pd.read_csv(manifest_path)
        if not actual_manifest.equals(expected_manifest):
            raise ValueError("Existing partition manifest differs from the frozen shared split")
        manifest = actual_manifest
    else:
        expected_manifest.to_csv(manifest_path, index=False)
        manifest = expected_manifest
    partitions = {name: source.iloc[rows.row_index.to_numpy()].copy()
                  for name, rows in manifest.groupby("partition", sort=False)}
    index = {
        "protocol_version": PROTOCOL_VERSION, "mode": mode,
        "research_results": mode == "full" and set(families) == set(FAMILIES),
        "result_status": "validation-only" if mode == "smoke" else
                         ("full-prespecified-suite" if set(families) == set(FAMILIES) else "partial-suite"),
        "dataset_sha256": dataset_hash, "source_csv_name": csv_path.name,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed, "n_jobs": n_jobs, "families": list(families),
        "rows_used": len(data), "manifest_path": "manifest.csv", "audit_path": "audit.json",
        "partition_counts": {name: len(rows) for name, rows in partitions.items()},
        "cv_results_path": "cv_results.csv", "cv_summary_path": "cv_summary.csv",
        "models": [], "sensitivity_models": [], "training_complete": False,
        "interpretation": "Associations in the supplied cross-sectional dataset; no intervention effects established.",
    }
    write_json(output / "run_index.json", index)
    selected, cv_rows, cv_summaries = {}, [], []
    for task in ["burnout", "intention"]:
        for family in families:
            best, rows, candidate_results = _fit_cv(source, partitions["train"], task, family,
                                                    mode, output, seed, n_jobs)
            selected[(task, family)] = best
            cv_rows.extend(rows)
            for candidate in candidate_results:
                cv_summaries.append({"task": task, "feature_set": "full", "family": family,
                                     "config_index": candidate["config_index"],
                                     "parameters_json": json.dumps(candidate["parameters"], sort_keys=True),
                                     "mean_score": candidate["mean_score"], "std_score": candidate["std_score"],
                                     "selected": candidate["config_index"] == best["config_index"]})
            pd.DataFrame(cv_rows).to_csv(output / "cv_results.csv", index=False)
            pd.DataFrame(cv_summaries).to_csv(output / "cv_summary.csv", index=False)
    preferred = {}
    for task in ["burnout", "intention"]:
        best_family = families[0]
        for family in families[1:]:
            if selected[(task, family)]["mean_score"] > selected[(task, best_family)]["mean_score"] + 1e-12:
                best_family = family
        preferred[task] = best_family
    index["preferred_families"] = preferred
    for task in ["burnout", "intention"]:
        for family in [*families, "dummy"]:
            configuration = selected.get((task, family))
            parameters = configuration["parameters"] if configuration else {}
            record = _fit_final(partitions, task, family, "full", parameters, output,
                                seed, n_jobs, selected_cv=configuration)
            record["preferred"] = family == preferred[task]
            index["models"].append(record)
            write_json(output / "run_index.json", index)
    for family in families:
        best = selected[("intention", family)]
        record = _fit_final(partitions, "intention", family, "without_burnout",
                            best["parameters"], output, seed, n_jobs)
        record["paired_with"] = f"models/intention_{family}_full.joblib"
        index["models"].append(record)
        write_json(output / "run_index.json", index)
    for family in ("catboost", "ebm"):
        if family not in families:
            continue
        for task in ["burnout", "intention"]:
            record = _fit_final(partitions, task, family, "workplace",
                                selected[(task, family)]["parameters"], output, seed, n_jobs)
            index["models"].append(record)
            write_json(output / "run_index.json", index)
    if include_sensitivity:
        clean = {name: rows.loc[rows.years_at_company <= rows.years_experience].copy()
                 for name, rows in partitions.items()}
        index["tenure_clean_partition_counts"] = {name: len(rows) for name, rows in clean.items()}
        for task in ["burnout", "intention"]:
            family = preferred[task]
            if task == "intention" and any(rows.job_change_intention.nunique() != 2 for rows in clean.values()):
                raise ValueError("Tenure-clean sensitivity needs both intention classes in every partition")
            record = _fit_final(clean, task, family, "full", selected[(task, family)]["parameters"],
                                output, seed, n_jobs,
                                relative=f"sensitivity/{task}_{family}_tenure_clean.joblib", sensitivity=True)
            record["original_bundle_path"] = f"models/{task}_{family}_full.joblib"
            original = joblib.load(output / record["original_bundle_path"])
            prediction = predict_bundle(original, clean["test"])
            record["original_on_same_clean_test"] = (
                classification_metrics(clean["test"].job_change_intention, prediction, original["threshold"])
                if task == "intention" else regression_metrics(clean["test"].burnout_score, prediction))
            index["sensitivity_models"].append(record)
            write_json(output / "run_index.json", index)
    metric_rows = []
    for record in index["models"]:
        values = {key: value for key, value in record["metrics"].items()
                  if isinstance(value, (int, float))}
        metric_rows.append({"task": record["task"], "family": record["family"],
                            "feature_set": record["feature_set"], "preferred": record["preferred"], **values})
    pd.DataFrame(metric_rows).to_csv(output / "metrics.csv", index=False)
    index["metrics_path"] = "metrics.csv"
    index["training_complete"] = True
    write_json(output / "run_index.json", index)
    (output / "RUN_STATUS.txt").write_text(
        ("VALIDATION ONLY: reduced real-data smoke run; never report as manuscript results.\n" if mode == "smoke"
         else "FULL PRESPECIFIED SUITE\n" if index["research_results"] else "PARTIAL MODEL SUITE\n") +
        "Training complete. Complete research.analysis before interpreting factors or recommendations.\n",
        encoding="utf-8")
    return index


def run_sensitivity(csv_path, output_dir, n_jobs=2) -> list[dict]:
    """Run or verify tenure-clean refits without selecting new configurations.

    Both original and refitted estimators are evaluated on the identical clean
    subset of the original test partition. This does not create a new holdout.
    """
    output = Path(output_dir).resolve()
    index_path = output / "run_index.json"
    if not index_path.exists():
        raise FileNotFoundError("Run training before the sensitivity stage")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if not index.get("training_complete"):
        raise ValueError("Training must finish before the sensitivity stage")
    if sha256_file(csv_path) != index["dataset_sha256"]:
        raise ValueError("CSV hash differs from the training run")
    if index.get("sensitivity_models"):
        for record in index["sensitivity_models"]:
            path = output / record["bundle_path"]
            metadata = json.loads((output / record["metrics_path"]).read_text(encoding="utf-8"))
            if sha256_file(path) != metadata["bundle_sha256"]:
                raise ValueError(f"Corrupted sensitivity checkpoint: {path}")
        return index["sensitivity_models"]
    frame, manifest = load_data_and_manifest(csv_path, output)
    partitions = {name: frame.iloc[rows.row_index.to_numpy()].copy()
                  for name, rows in manifest.groupby("partition", sort=False)}
    clean = {name: rows.loc[rows.years_at_company <= rows.years_experience].copy()
             for name, rows in partitions.items()}
    if any(rows.empty for rows in clean.values()):
        raise ValueError("Tenure-clean filtering emptied an experimental partition")
    index["tenure_clean_partition_counts"] = {name: len(rows) for name, rows in clean.items()}
    for task in ["burnout", "intention"]:
        original_record = next(record for record in index["models"]
                               if record["task"] == task and record["preferred"])
        original = joblib.load(output / original_record["bundle_path"])
        if task == "intention" and any(rows.job_change_intention.nunique() != 2 for rows in clean.values()):
            raise ValueError("Tenure-clean sensitivity needs both intention classes in every partition")
        record = _fit_final(clean, task, original["family"], "full", original["parameters"],
                            output, index["seed"], n_jobs,
                            relative=f"sensitivity/{task}_{original['family']}_tenure_clean.joblib",
                            sensitivity=True)
        record["original_bundle_path"] = original_record["bundle_path"]
        prediction = predict_bundle(original, clean["test"])
        record["original_on_same_clean_test"] = (
            classification_metrics(clean["test"].job_change_intention, prediction, original["threshold"])
            if task == "intention" else regression_metrics(clean["test"].burnout_score, prediction))
        index["sensitivity_models"].append(record)
    write_json(index_path, index)
    return index["sensitivity_models"]
