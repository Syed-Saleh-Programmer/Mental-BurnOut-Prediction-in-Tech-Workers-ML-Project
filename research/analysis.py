"""Held-out explanation and prevention analysis for the approved research study.

Every exported finding is a model association, never an intervention effect.
The module reads the immutable training manifest and fitted bundles; it does not
select models from final-test performance or manufacture recommendations.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import (
    average_precision_score, balanced_accuracy_score, brier_score_loss,
    confusion_matrix, f1_score, log_loss, mean_absolute_error,
    mean_squared_error, precision_recall_curve, precision_score, r2_score,
    recall_score, roc_auc_score,
)


SEED = 42
PROTECTIVE_CANDIDATES = (
    "manager_support_score", "autonomy_score", "social_support_score",
    "sleep_hours_per_night", "work_life_balance_score",
    "exercise_days_per_week", "job_satisfaction_score", "vacation_days_taken",
)
REQUESTED_INTERACTIONS = (
    ("work_hours_per_week", "sleep_hours_per_night"),
    ("deadline_pressure_score", "manager_support_score"),
    ("work_hours_per_week", "autonomy_score"),
)
WHO_URL = "https://www.who.int/publications-detail-redirect/9789240053052"
JEONG_URL = "https://doi.org/10.1016/j.shaw.2025.08.006"
NOVELTY_COMPONENTS = (
    "individual_factors", "relationships", "interactions",
    "potentially_protective_factors", "preventive_recommendations",
)
ANALYSIS_CODE_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _json_default(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (np.ndarray, pd.Index)):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(type(value).__name__)


def _write_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, default=_json_default,
                                    allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def model_key(record: dict[str, Any]) -> str:
    return "__".join(str(record[k]) for k in ("task", "feature_set", "family"))


def _threshold(bundle: dict[str, Any]) -> float:
    value = bundle.get("threshold")
    return .5 if value is None else float(value)


def metric_values(y: np.ndarray, prediction: np.ndarray, task: str,
                  threshold: float = .5) -> dict[str, float]:
    """Metrics use a frozen threshold; probabilities are clipped only for log loss."""
    y, prediction = np.asarray(y), np.asarray(prediction, dtype=float)
    if task == "burnout":
        return {"mae": float(mean_absolute_error(y, prediction)),
                "rmse": float(np.sqrt(mean_squared_error(y, prediction))),
                "r2": float(r2_score(y, prediction))}
    if (not np.isfinite(prediction).all() or np.any((prediction < 0) | (prediction > 1))
            or np.any((y != 0) & (y != 1))):
        raise ValueError("Classification requires binary targets and finite probabilities in [0, 1]")
    label = prediction >= threshold
    positive = y == 1
    negative = ~positive
    tp = int(np.count_nonzero(positive & label))
    fp = int(np.count_nonzero(negative & label))
    fn = int(np.count_nonzero(positive & ~label))
    tn = int(np.count_nonzero(negative & ~label))
    positive_n, negative_n = tp + fn, tn + fp
    recalls = ([tp / positive_n] if positive_n else []) + ([tn / negative_n] if negative_n else [])
    clipped = np.clip(prediction, 1e-12, 1 - 1e-12)
    # Confusion counts are shared rather than recomputed by four metric APIs in
    # every bootstrap draw. AP/ROC retain scikit-learn's exact tie conventions.
    result = {
        "average_precision": float(average_precision_score(y, prediction)),
        "brier": float(np.mean((prediction - y) ** 2)),
        "log_loss": float(-np.mean(np.where(positive, np.log(clipped), np.log(1 - clipped)))),
        "f1": float(2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) else 0.,
        "precision": float(tp / (tp + fp)) if (tp + fp) else 0.,
        "recall": float(tp / positive_n) if positive_n else 0.,
        "balanced_accuracy": float(np.mean(recalls)),
    }
    if len(np.unique(y)) == 2:
        result["roc_auc"] = float(roc_auc_score(y, prediction))
    return result


def _resample_indices(y: np.ndarray, task: str, rng: np.random.Generator) -> np.ndarray:
    if task == "intention":
        # Preserve both labels and the held-out prevalence in every resample.
        return np.concatenate([rng.choice(np.flatnonzero(y == label),
                                         size=int(np.sum(y == label)), replace=True)
                               for label in np.unique(y)])
    return rng.integers(0, len(y), size=len(y))


def paired_bootstrap(y: np.ndarray, prediction: np.ndarray, task: str,
                     threshold: float = .5, *, other: np.ndarray | None = None,
                     other_threshold: float | None = None, resamples: int = 1000,
                     seed: int = SEED) -> pd.DataFrame:
    """Percentile intervals; differences are prediction-minus-other on paired rows.

    These intervals describe held-out sampling uncertainty conditional on fitted
    models. They do not quantify intervention effects or training uncertainty.
    """
    y, prediction = np.asarray(y), np.asarray(prediction, dtype=float)
    if len(y) != len(prediction) or not len(y):
        raise ValueError("Nonempty target and prediction arrays must have equal length")
    if resamples < 1:
        raise ValueError("resamples must be positive")
    if other is not None:
        other = np.asarray(other, dtype=float)
        if len(other) != len(y):
            raise ValueError("Paired predictions must have equal length")
    point = metric_values(y, prediction, task, threshold)
    if other is not None:
        comparator = metric_values(y, other, task,
                                   threshold if other_threshold is None else other_threshold)
        point = {k: v - comparator[k] for k, v in point.items()}
    values = {key: [] for key in point}
    rng = np.random.default_rng(seed)
    for _ in range(resamples):
        idx = _resample_indices(y, task, rng)
        scores = metric_values(y[idx], prediction[idx], task, threshold)
        if other is not None:
            comparison = metric_values(y[idx], other[idx], task,
                                       threshold if other_threshold is None else other_threshold)
            scores = {k: v - comparison[k] for k, v in scores.items()}
        for key in values:
            values[key].append(scores[key])
    return pd.DataFrame([
        {"metric": key, "estimate": estimate,
         "lower_95": float(np.percentile(values[key], 2.5)),
         "upper_95": float(np.percentile(values[key], 97.5)),
         "resamples": resamples,
         "comparison": "model_minus_comparator" if other is not None else "model"}
        for key, estimate in point.items()
    ])


def fixed_sample(frame: pd.DataFrame, n: int, seed: int = SEED) -> pd.DataFrame:
    """A deterministic intention-stratified sample, without inventing observations."""
    if n < 2:
        raise ValueError("At least two explanation observations are required")
    if len(frame) <= n:
        return frame.sort_index().copy()
    from sklearn.model_selection import train_test_split
    picked, _ = train_test_split(np.arange(len(frame)), train_size=n,
                                 stratify=frame["job_change_intention"],
                                 random_state=seed)
    return frame.iloc[np.sort(picked)].copy()


def permutation_table(bundle: dict[str, Any], frame: pd.DataFrame,
                      repeats: int = 5, seed: int = SEED,
                      calibrated: bool = True) -> pd.DataFrame:
    from research.training import predict_bundle
    task = bundle["task"]
    target = "burnout_score" if task == "burnout" else "job_change_intention"
    y = frame[target].to_numpy()
    base = predict_bundle(bundle, frame, calibrated=calibrated)
    scoring = (lambda p: mean_absolute_error(y, p)) if task == "burnout" else (
        lambda p: average_precision_score(y, p))
    reference = float(scoring(base))
    rows = []
    rng = np.random.default_rng(seed)
    for feature in bundle["features"]:
        losses = []
        for _ in range(repeats):
            changed = frame[bundle["features"]].copy()
            changed[feature] = rng.permutation(changed[feature].to_numpy())
            value = float(scoring(predict_bundle(bundle, changed, calibrated=calibrated)))
            losses.append(value - reference if task == "burnout" else reference - value)
        rows.append({"feature": feature, "importance_mean": float(np.mean(losses)),
                     "importance_sd": float(np.std(losses)),
                     "positive_repeats": int(np.sum(np.asarray(losses) > 0)),
                     "repeats": repeats,
                     "metric": "mae_increase" if task == "burnout" else "ap_decrease"})
    return pd.DataFrame(rows).sort_values("importance_mean", ascending=False).reset_index(drop=True)


def relationship_profile(bundle: dict[str, Any], background: pd.DataFrame,
                         reference: pd.DataFrame, feature: str,
                         calibrated: bool = True) -> pd.DataFrame:
    """Marginal prediction profiles, restricted to training-derived value grids.

    These are descriptive model profiles. Correlated variables can make some
    replaced combinations unsupported; the output expressly is not causal.
    """
    from research.training import predict_bundle
    if feature not in bundle["features"]:
        return pd.DataFrame(columns=["feature", "value", "prediction", "n_background"])
    series = reference[feature].dropna()
    if series.empty:
        return pd.DataFrame(columns=["feature", "value", "prediction", "n_background"])
    if pd.api.types.is_numeric_dtype(series):
        grid = np.unique(np.quantile(series.astype(float), np.linspace(.05, .95, 9)))
    else:
        grid = series.value_counts().head(12).index.tolist()
    rows = []
    for value in grid:
        changed = background[bundle["features"]].copy()
        changed[feature] = value
        predicted = predict_bundle(bundle, changed, calibrated=calibrated)
        rows.append({"feature": feature, "value": value,
                     "prediction": float(np.mean(predicted)),
                     "n_background": len(background)})
    return pd.DataFrame(rows)


def profile_direction(profile: pd.DataFrame) -> dict[str, Any]:
    if len(profile) < 2:
        return {"direction": "insufficient", "high_minus_low": None, "spearman_rho": None}
    values = pd.to_numeric(profile["value"], errors="coerce")
    if values.isna().any() or values.nunique() < 2:
        return {"direction": "categorical", "high_minus_low": None, "spearman_rho": None}
    ordered = profile.assign(_value=values).sort_values("_value")
    effect = float(ordered["prediction"].iloc[-1] - ordered["prediction"].iloc[0])
    predictions = ordered["prediction"].to_numpy()
    rho = float(spearmanr(ordered["_value"], predictions).statistic) if np.ptp(predictions) > 1e-12 else 0.
    if not np.isfinite(rho):
        rho = 0.
    direction = "nonlinear_or_inconsistent"
    if np.ptp(predictions) <= 1e-8:
        direction = "approximately_flat"
    elif rho <= -.5 and effect < 0:
        direction = "lower_at_higher_values"
    elif rho >= .5 and effect > 0:
        direction = "higher_at_higher_values"
    return {"direction": direction, "high_minus_low": effect, "spearman_rho": rho}


def protective_status(direction: str, importance: float, fold_directions: list[str],
                      *, fold_importances: list[float] | None = None,
                      validation_only: bool = False) -> str:
    """A measured supportive condition is not automatically a protective finding."""
    if validation_only:
        return "validation_only_not_a_research_finding"
    if direction == "higher_at_higher_values":
        return "contrary_association"
    if direction != "lower_at_higher_values" or importance <= 0:
        return "insufficient_or_nonmonotonic_evidence"
    if len(fold_directions) < 3:
        return "insufficient_stability_evidence"
    if sum(v == "lower_at_higher_values" for v in fold_directions) < 2:
        return "inconsistent_across_folds"
    if fold_importances is not None and (len(fold_importances) < 3 or
                                        sum(v > 0 for v in fold_importances) < 2):
        return "inconsistent_importance_across_folds"
    if fold_importances is not None and sum(
            direction == "lower_at_higher_values" and importance > 0
            for direction, importance in zip(fold_directions, fold_importances)) < 2:
        return "inconsistent_joint_evidence_across_folds"
    return "potentially_protective_association"


def four_point_contrast(predictor: Any, background: pd.DataFrame, x: str, z: str,
                        x_low: float, x_high: float, z_low: float,
                        z_high: float) -> dict[str, float]:
    """Difference in the model's x effect at low versus high z, averaged over rows."""
    means = {}
    for x_label, x_value in (("low", x_low), ("high", x_high)):
        for z_label, z_value in (("low", z_low), ("high", z_high)):
            changed = background.copy()
            changed[x], changed[z] = x_value, z_value
            means[(x_label, z_label)] = float(np.mean(predictor(changed)))
    at_low = means[("high", "low")] - means[("low", "low")]
    at_high = means[("high", "high")] - means[("low", "high")]
    return {"x_effect_when_z_low": at_low, "x_effect_when_z_high": at_high,
            "interaction_contrast": at_high - at_low}


def _raw_model_output(bundle: dict[str, Any], frame: pd.DataFrame) -> np.ndarray:
    """Use the base-model scale so sigmoid calibration cannot induce interactions."""
    from research.training import predict_bundle
    if bundle["task"] == "burnout":
        return predict_bundle(bundle, frame, calibrated=False)
    estimator = bundle["estimator"]
    inputs = frame[bundle["features"]]
    if hasattr(estimator, "decision_function"):
        return np.asarray(estimator.decision_function(inputs)).reshape(-1)
    native, preprocessing = _native_estimator(bundle)
    native_inputs = _native_frame(bundle, frame, preprocessing)
    if hasattr(native, "decision_function"):
        return np.asarray(native.decision_function(native_inputs)).reshape(-1)
    if "cat" in str(bundle["family"]).lower():
        return np.asarray(native.predict(native_inputs, prediction_type="RawFormulaVal")).reshape(-1)
    p = np.clip(predict_bundle(bundle, frame, calibrated=False), 1e-12, 1 - 1e-12)
    return np.log(p / (1 - p))


def model_pair_contrast(bundle: dict[str, Any], background: pd.DataFrame,
                        reference: pd.DataFrame, x: str, z: str) -> dict[str, Any]:
    if x not in bundle["features"] or z not in bundle["features"]:
        return {"status": "predictor_not_available"}
    complete = reference[[x, z]].dropna()
    if len(complete) < 30:
        return {"status": "insufficient_training_support"}
    x_low, x_high = np.quantile(complete[x], [.25, .75])
    z_low, z_high = np.quantile(complete[z], [.25, .75])
    if x_low == x_high or z_low == z_high:
        return {"status": "insufficient_training_variation"}
    contrast = four_point_contrast(lambda rows: _raw_model_output(bundle, rows),
                                   background, x, z, x_low, x_high, z_low, z_high)
    return {"status": "reported", "x_low": float(x_low), "x_high": float(x_high),
            "z_low": float(z_low), "z_high": float(z_high), **contrast,
            "scale": "base-model log-odds" if bundle["task"] == "intention" else "burnout score",
            "n_background": len(background),
            "support_check": "Training interquartile grid; joint real-world feasibility unverified",
            "interpretation": "Model non-additivity association; no causal interaction established"}


def subgroup_table(frame: pd.DataFrame, predictions: np.ndarray, task: str,
                   threshold: float = .5, minimum_n: int = 200,
                   minimum_class_n: int = 30) -> pd.DataFrame:
    target = "burnout_score" if task == "burnout" else "job_change_intention"
    rows = []
    for attribute in ("job_role", "work_mode", "gender", "country", "age"):
        if attribute not in frame:
            continue
        values = (pd.cut(frame[attribute], [21, 29, 39, 55], labels=["22-29", "30-39", "40-55"])
                  if attribute == "age" else frame[attribute].fillna("Missing"))
        for group in values.dropna().unique():
            mask = np.asarray(values == group)
            y, p = frame.loc[mask, target].to_numpy(), np.asarray(predictions)[mask]
            positive, negative = int(np.sum(y == 1)), int(np.sum(y == 0))
            enough = len(y) >= minimum_n and (task != "intention" or (
                positive >= minimum_class_n and negative >= minimum_class_n))
            row = {"attribute": attribute, "group": str(group), "n": len(y),
                   "status": "reported" if enough else "suppressed_small_group"}
            if task == "intention":
                row.update(positive_n=positive, negative_n=negative)
            if enough:
                row.update(metric_values(y, p, task, threshold))
            rows.append(row)
    return pd.DataFrame(rows)


def interaction_bins(frame: pd.DataFrame, x: str, z: str, target: str,
                     bins: int = 5, minimum_cell_n: int = 30) -> pd.DataFrame:
    """Observed outcome means per joint quantile cell; not causal interaction tests."""
    needed = frame[[x, z, target]].dropna().copy()
    columns = ["x_bin", "z_bin", "n", "mean_outcome", "reported_mean", "status"]
    if needed.empty or needed[x].nunique() < 2 or needed[z].nunique() < 2:
        return pd.DataFrame(columns=columns)
    needed["x_bin"] = pd.qcut(needed[x], bins, duplicates="drop")
    needed["z_bin"] = pd.qcut(needed[z], bins, duplicates="drop")
    result = needed.groupby(["x_bin", "z_bin"], observed=True)[target].agg(
        n="size", mean_outcome="mean").reset_index()
    result["reported_mean"] = result["mean_outcome"].where(result["n"] >= minimum_cell_n)
    result["status"] = np.where(result["n"] >= minimum_cell_n, "reported", "suppressed_small_cell")
    # Small-cell averages must not leak into the published table.
    result.loc[result["n"] < minimum_cell_n, "mean_outcome"] = np.nan
    result["x_bin"] = result["x_bin"].astype(str)
    result["z_bin"] = result["z_bin"].astype(str)
    return result[columns]


def recommendation_matrix(evidence: pd.DataFrame, *, validation_only: bool = False) -> pd.DataFrame:
    """Trace findings to organizational proposals without invented effect labels."""
    groups = [
        ("Workload and deadlines", {"work_hours_per_week": "higher_at_higher_values",
                                    "deadline_pressure_score": "higher_at_higher_values"},
         "Manageable demands", "Review staffing, task allocation, priorities, and deadlines",
         "Scheduling and staffing review; organization-specific cost unverified"),
        ("Recovery and work-life balance", {"sleep_hours_per_night": "lower_at_higher_values",
                                           "work_life_balance_score": "lower_at_higher_values",
                                           "vacation_days_taken": "lower_at_higher_values"},
         "Recovery opportunities", "Review schedules, breaks, leave access, and after-hours expectations",
         "Scheduling, leave-policy and workload coordination; cost unverified"),
        ("Manager support", {"manager_support_score": "lower_at_higher_values"},
         "Supportive management", "Review manager training, communication, role clarity, and regular support",
         "Manager training and meeting time; local feasibility unverified"),
        ("Autonomy and job satisfaction", {"autonomy_score": "lower_at_higher_values",
                                          "job_satisfaction_score": "lower_at_higher_values"},
         "Participation and appropriate control", "Review role design, employee participation, and development opportunities",
         "Role-design and development time; local feasibility unverified"),
    ]
    rows = []
    for condition, expected, protective, action, resources in groups:
        matches, conflicting = [], []
        for feature, direction in expected.items():
            feature_rows = evidence[evidence["feature"] == feature] if not evidence.empty else evidence
            for item in feature_rows.to_dict("records"):
                folds = item.get("fold_directions", [])
                if isinstance(folds, str):
                    folds = json.loads(folds)
                stable = len(folds) >= 3 and sum(v == direction for v in folds) >= 2
                importance_folds = item.get("fold_importances")
                if isinstance(importance_folds, str):
                    importance_folds = json.loads(importance_folds)
                if importance_folds is not None:
                    stable = stable and len(importance_folds) >= 3 and sum(
                        fold_direction == direction and fold_importance > 0
                        for fold_direction, fold_importance in zip(folds, importance_folds)) >= 2
                supported = item.get("direction") == direction and float(item.get("importance_mean", 0)) > 0 and stable
                label = f"{item.get('model', 'model')}:{feature}"
                if supported:
                    matches.append(label)
                elif item.get("direction") not in (direction, "insufficient", "approximately_flat", "categorical"):
                    conflicting.append(label)
        status = ("validation_only_not_a_research_recommendation" if validation_only else
                  "mixed_model_evidence_requires_review" if matches and conflicting else
                  "provisional_model_supported_review_candidate" if matches else
                  "insufficient_model_evidence_not_prioritized")
        rows.append({
            "condition": condition, "potentially_protective_condition": protective,
            "proposed_action": action, "supporting_findings": "; ".join(sorted(matches)),
            "conflicting_findings": "; ".join(sorted(conflicting)),
            "supporting_finding_count": len(matches), "priority_status": status,
            "organizational_control": "Potentially modifiable; setting-specific authority unverified",
            "external_evidence": WHO_URL, "measurement_background": JEONG_URL,
            "resource_requirements": resources,
            "employee_relevance": "Unverified: no stakeholder review or employee preference data",
            "feasibility": "Unverified for a specific organization",
            "effectiveness": "Not evaluated: no intervention or follow-up outcome labels",
            "interpretation": "Model associations plus external guidance; no causal effect estimate",
        })
    return pd.DataFrame(rows).sort_values(
        ["supporting_finding_count", "condition"], ascending=[False, True]).reset_index(drop=True)


def _load_bundle(run_root: Path, relative: str) -> dict[str, Any]:
    import joblib
    candidate = (run_root / relative).resolve()
    if not candidate.is_relative_to(run_root.resolve()):
        raise ValueError("Bundle paths must remain within the experiment folder")
    return joblib.load(candidate)


def _plot_finish(fig: Any, path: Path, validation_only: bool) -> None:
    if validation_only:
        fig.suptitle("VALIDATION ONLY - smoke subset", color="darkred", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=180, bbox_inches="tight")
    import matplotlib.pyplot as plt
    plt.close(fig)


def _native_estimator(bundle: dict[str, Any]) -> tuple[Any, Any]:
    """Return native estimator and its optional preprocessing object."""
    estimator = bundle["estimator"]
    if hasattr(estimator, "model") and hasattr(estimator, "_prepare"):
        return estimator.model, estimator
    if hasattr(estimator, "steps"):
        preprocessing = estimator[:-1]
        return estimator.steps[-1][1], preprocessing
    if hasattr(estimator, "model_"):
        return estimator.model_, estimator
    return estimator, None


def _native_frame(bundle: dict[str, Any], frame: pd.DataFrame,
                  preprocessing: Any) -> Any:
    features = frame[bundle["features"]].copy()
    if preprocessing is not None:
        if hasattr(preprocessing, "_prepare"):
            return preprocessing._prepare(features)
        if hasattr(preprocessing, "transform"):
            return preprocessing.transform(features)
    # Native CatBoost categoricals must use the same fixed missing token as fit.
    for column in features.select_dtypes(include=["object", "category", "string"]).columns:
        features[column] = features[column].astype(object).fillna("__MISSING__").astype(str)
    return features


def _explain_native(bundle: dict[str, Any], sample: pd.DataFrame, folder: Path,
                    key: str, validation_only: bool) -> dict[str, Any]:
    import matplotlib.pyplot as plt
    estimator, preprocessing = _native_estimator(bundle)
    features = _native_frame(bundle, sample, preprocessing)
    family = str(bundle["family"]).lower()
    if "cat" in family:
        from catboost import Pool
        cat_indices = estimator.get_cat_feature_indices()
        pool = Pool(features, cat_features=cat_indices)
        values = np.asarray(estimator.get_feature_importance(pool, type="ShapValues"))
        raw = np.asarray(estimator.predict(pool, prediction_type="RawFormulaVal")).reshape(-1)
        error = float(np.max(np.abs(values.sum(axis=1) - raw)))
        if error > 1e-5:
            raise AssertionError(f"SHAP values do not reconstruct native predictions: {error}")
        summary = pd.DataFrame({"feature": bundle["features"],
                                "mean_absolute_shap": np.mean(np.abs(values[:, :-1]), axis=0)})
        summary = summary.sort_values("mean_absolute_shap", ascending=False)
        summary.to_csv(folder / f"{key}__shap_summary.csv", index=False)
        np.savez_compressed(folder / f"{key}__shap_values.npz", values=values,
                            employee_ids=sample.index.to_numpy(), features=bundle["features"])
        fig, ax = plt.subplots(figsize=(8, 5))
        top = summary.head(15).iloc[::-1]
        ax.barh(top["feature"], top["mean_absolute_shap"], color="#326c83")
        scale = "raw log-odds" if bundle["task"] == "intention" else "burnout score"
        ax.set(xlabel=f"Mean absolute SHAP ({scale})", title="Native CatBoost contributions")
        _plot_finish(fig, folder / f"{key}__shap.png", validation_only)
        for feature in summary.head(5)["feature"]:
            column = bundle["features"].index(feature)
            if not pd.api.types.is_numeric_dtype(sample[feature]):
                continue
            fig, ax = plt.subplots(figsize=(6, 4))
            ax.scatter(sample[feature], values[:, column], s=10, alpha=.35)
            ax.set(xlabel=feature, ylabel=f"SHAP contribution ({scale})",
                   title="Held-out feature contribution")
            _plot_finish(fig, folder / f"{key}__shap_dependence__{feature}.png", validation_only)
        return {"status": "completed", "method": "CatBoost native SHAP",
                "scale": scale, "maximum_additivity_error": error}
    if "ebm" in family or "explainable" in family:
        terms = []
        explanation = estimator.explain_global()
        main_terms = [i for i, group in enumerate(estimator.term_features_) if len(group) == 1]
        leading_main = set(sorted(main_terms, key=lambda i: estimator.term_importances()[i], reverse=True)[:5])
        for number, names in enumerate(estimator.term_features_):
            score = np.asarray(estimator.term_scores_[number])
            # Native term grids include missing and unseen bins; preserve all raw
            # values in CSV and label them as model bins rather than measurement units.
            label = " x ".join(bundle["features"][i] for i in names)
            terms.append({"term": label, "order": len(names),
                          "importance": float(estimator.term_importances()[number])})
            if len(names) == 1:
                native = explanation.data(number)
                native_scores = np.asarray(native["scores"], dtype=float)
                native_names = list(native["names"])
                if len(native_names) == len(native_scores) + 1:
                    numeric_edges = np.asarray(native_names, dtype=float)
                    coordinates = (numeric_edges[:-1] + numeric_edges[1:]) / 2
                elif len(native_names) == len(native_scores):
                    coordinates = native_names
                else:
                    raise ValueError(f"Unexpected EBM main-effect grid for {label}")
                pd.DataFrame({"value_or_bin_center": coordinates,
                              "raw_term_contribution": native_scores}).to_csv(
                                  folder / f"{key}__ebm_main__{label}.csv", index=False)
                if number in leading_main:
                    fig, ax = plt.subplots(figsize=(7, 4))
                    if all(isinstance(v, (int, float, np.number)) for v in coordinates):
                        ax.plot(coordinates, native_scores)
                    else:
                        ax.bar([str(v) for v in coordinates], native_scores)
                        ax.tick_params(axis="x", labelrotation=35)
                    ax.axhline(0, color="gray", lw=.7)
                    ax.set(xlabel=label, ylabel="Raw native EBM contribution",
                           title="Native EBM main effect")
                    _plot_finish(fig, folder / f"{key}__ebm_main__{label}.png", validation_only)
            if len(names) == 2:
                pd.DataFrame(score).to_csv(folder / f"{key}__ebm_interaction_{number}.csv", index=False)
                fig, ax = plt.subplots(figsize=(6, 5))
                im = ax.imshow(score, aspect="auto", cmap="coolwarm")
                ax.set(title=label, xlabel="Second feature model bin", ylabel="First feature model bin")
                fig.colorbar(im, ax=ax, label="Raw native term contribution")
                _plot_finish(fig, folder / f"{key}__ebm_interaction_{number}.png", validation_only)
        pd.DataFrame(terms).to_csv(folder / f"{key}__ebm_terms.csv", index=False)
        return {"status": "completed", "method": "Native EBM terms and marginal profiles",
                "learned_interaction_terms": sum(item["order"] == 2 for item in terms),
                "scale": "raw log-odds" if bundle["task"] == "intention" else "burnout score"}
    return {"status": "not_applicable", "method": "Held-out permutation importance and prediction profiles"}


def _prediction_plots(records: list[dict[str, Any]], predictions: dict[str, np.ndarray],
                      test: pd.DataFrame, folder: Path, validation_only: bool) -> None:
    import matplotlib.pyplot as plt
    from sklearn.calibration import calibration_curve
    classifiers = [r for r in records if r["task"] == "intention" and r["feature_set"] == "full"]
    if classifiers:
        fig, axes = plt.subplots(1, 2, figsize=(12, 5))
        for record in classifiers:
            p = predictions[model_key(record)]
            precision, recall, _ = precision_recall_curve(test["job_change_intention"], p)
            # A straight segment falsely makes a constant-score dummy look useful.
            axes[0].step(recall, precision, where="post", label=record["family"])
            actual, predicted = calibration_curve(test["job_change_intention"], p,
                                                   n_bins=10, strategy="quantile")
            axes[1].plot(predicted, actual, marker="o", label=record["family"])
        axes[0].axhline(test["job_change_intention"].mean(), color="gray", ls="--", label="Class prior")
        axes[0].set(xlabel="Recall", ylabel="Precision", title="Held-out precision-recall")
        axes[1].plot([0, 1], [0, 1], "k--", alpha=.4)
        axes[1].set(xlabel="Mean predicted probability", ylabel="Observed intention fraction",
                    title="Held-out calibration")
        for ax in axes:
            ax.legend(fontsize=8)
        _plot_finish(fig, folder / "classification_curves.png", validation_only)
    for record in records:
        if record["task"] != "burnout" or record["feature_set"] != "full":
            continue
        p, y = predictions[model_key(record)], test["burnout_score"].to_numpy()
        fig, axes = plt.subplots(1, 2, figsize=(11, 4))
        axes[0].hexbin(y, p, gridsize=35, mincnt=1, cmap="Blues")
        axes[0].plot([0, 10], [0, 10], "k--")
        axes[0].set(xlabel="Reported burnout", ylabel="Predicted burnout", title=record["family"])
        axes[1].scatter(p, y - p, s=4, alpha=.15)
        axes[1].axhline(0, color="black", ls="--")
        axes[1].set(xlabel="Predicted burnout", ylabel="Observed minus predicted", title="Held-out residuals")
        _plot_finish(fig, folder / f"{model_key(record)}__residuals.png", validation_only)


def _to_markdown(frame: pd.DataFrame) -> str:
    """No optional tabulate dependency is required in Colab."""
    def cell(value: Any) -> str:
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            return ""
        if isinstance(value, (float, np.floating)):
            return f"{value:.4f}"
        return str(value).replace("|", "/").replace("\n", " ")
    lines = ["| " + " | ".join(map(str, frame.columns)) + " |",
             "| " + " | ".join("---" for _ in frame.columns) + " |"]
    lines.extend("| " + " | ".join(cell(v) for v in row) + " |"
                 for row in frame.itertuples(index=False, name=None))
    return "\n".join(lines)


def run_analysis(csv_path: str | Path, output_dir: str | Path,
                 bootstrap: int = 1000, explanation_rows: int = 1000,
                 n_jobs: int = 2) -> dict[str, Any]:
    """Analyze fitted training bundles without changing model-selection decisions."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from research.training import predict_bundle

    run_root = Path(output_dir).resolve()
    index = json.loads((run_root / "run_index.json").read_text(encoding="utf-8"))
    if not index.get("training_complete", False):
        raise ValueError("Complete or resume training before running final-test analysis")
    expected_hash = index.get("dataset_sha256", index.get("data_sha256"))
    actual_hash = hashlib.sha256(Path(csv_path).read_bytes()).hexdigest()
    if expected_hash and expected_hash != actual_hash:
        raise ValueError("Analysis CSV hash differs from the fitted experiment")
    validation_only = index.get("mode", index.get("config", {}).get("mode", "full")) != "full"
    complete_suite = not validation_only and bool(index.get("research_results", False))
    study_status = ("validation_only" if validation_only else
                    "full_prespecified_suite_completed" if complete_suite else "partial_suite_incomplete")
    folder = run_root / "analysis"
    folder.mkdir(parents=True, exist_ok=True)
    # A failed rerun must never leave an older completion certificate in place.
    _write_json(folder / "analysis_manifest.json", {
        "status": "in_progress", "mode": index.get("mode", "full"),
        "dataset_sha256": actual_hash, "analysis_code_sha256": ANALYSIS_CODE_SHA256,
        "bootstrap_resamples": bootstrap, "requested_explanation_rows": explanation_rows,
    })
    df = pd.read_csv(csv_path).set_index("employee_id", drop=False)
    manifest = pd.read_csv(run_root / "manifest.csv")
    if manifest["employee_id"].duplicated().any():
        raise ValueError("The partition manifest contains duplicate employees")
    test = df.loc[manifest.loc[manifest["partition"] == "test", "employee_id"]].copy()
    train = df.loc[manifest.loc[manifest["partition"] == "train", "employee_id"]].copy()
    if test.empty or train.empty:
        raise ValueError("Training and final-test partitions are required")
    sample = fixed_sample(test, min(explanation_rows, len(test)))
    sample[["employee_id"]].to_csv(folder / "explanation_sample_ids.csv", index=False)
    records = index["models"]
    if not records:
        raise ValueError("No fitted model bundles were found")
    predictions, bundles, metric_rows, interval_tables = {}, {}, [], []
    subgroups = []
    for record in records:
        key = model_key(record)
        print(f"Analyzing held-out predictions: {key}", flush=True)
        bundle = _load_bundle(run_root, record["bundle_path"])
        bundles[key] = bundle
        p = predict_bundle(bundle, test)
        predictions[key] = p
        target = "burnout_score" if record["task"] == "burnout" else "job_change_intention"
        threshold = _threshold(bundle)
        values = metric_values(test[target].to_numpy(), p, record["task"], threshold)
        row = {"model": key, "task": record["task"], "family": record["family"],
               "feature_set": record["feature_set"], "preferred_by_training_cv": record.get("preferred", False),
               "threshold": threshold if record["task"] == "intention" else None,
               "test_n": len(test), "validation_only": validation_only,
               "study_status": study_status, **values}
        if record["task"] == "intention":
            default = metric_values(test[target].to_numpy(), p, "intention", .5)
            row.update({f"{k}_at_0_5": default[k] for k in ("f1", "precision", "recall")})
            matrix = confusion_matrix(test[target], p >= threshold, labels=[0, 1])
            _write_json(folder / f"{key}__confusion_matrix.json", matrix)
        else:
            row["out_of_range_fraction"] = float(np.mean((p < 0) | (p > 10)))
        metric_rows.append(row)
        intervals = paired_bootstrap(test[target].to_numpy(), p, record["task"], threshold,
                                     resamples=bootstrap)
        intervals.insert(0, "model", key)
        interval_tables.append(intervals)
        groups = subgroup_table(test, p, record["task"], threshold)
        groups.insert(0, "model", key)
        subgroups.append(groups)
    metrics = pd.DataFrame(metric_rows)
    metrics.to_csv(folder / "model_metrics.csv", index=False)
    pd.concat(interval_tables, ignore_index=True).to_csv(folder / "metric_intervals.csv", index=False)
    pd.concat(subgroups, ignore_index=True).to_csv(folder / "subgroup_audits.csv", index=False)
    _prediction_plots(records, predictions, test, folder, validation_only)

    comparisons = []
    for record in records:
        if record["task"] != "intention" or record["feature_set"] != "full":
            continue
        without = next((r for r in records if r["task"] == "intention" and
                        r["feature_set"] == "without_burnout" and r["family"] == record["family"]), None)
        if without:
            key, comparator = model_key(record), model_key(without)
            result = paired_bootstrap(test["job_change_intention"].to_numpy(), predictions[key], "intention",
                                      float(bundles[key]["threshold"]), other=predictions[comparator],
                                      other_threshold=float(bundles[comparator]["threshold"]), resamples=bootstrap)
            result.insert(0, "family", record["family"])
            result["contrast"] = "with_burnout_minus_without_burnout"
            comparisons.append(result)
    pd.concat(comparisons, ignore_index=True).to_csv(folder / "burnout_information_ablation.csv", index=False) if comparisons else pd.DataFrame().to_csv(folder / "burnout_information_ablation.csv", index=False)

    evidence_rows, stability_rows, explanation_status, relationship_rows = [], [], {}, []
    model_interactions = []
    # Full CatBoost/EBM plus the CV-preferred family, and their workplace-only
    # counterparts, retain explicit model disagreements rather than selecting on test.
    explain_records = [r for r in records if r["feature_set"] in ("full", "workplace") and
                       (r.get("preferred") or any(v in r["family"].lower() for v in ("cat", "ebm", "explainable")))]
    if not explain_records:
        explain_records = [r for r in records if r["feature_set"] == "full"]
    for record in explain_records:
        key, bundle = model_key(record), bundles[model_key(record)]
        print(f"Explaining model relationships: {key}", flush=True)
        importance = permutation_table(bundle, sample, repeats=5)
        importance.to_csv(folder / f"{key}__permutation_importance.csv", index=False)
        fig, ax = plt.subplots(figsize=(8, 5))
        top = importance.head(15).iloc[::-1]
        ax.barh(top["feature"], top["importance_mean"], xerr=top["importance_sd"], color="#326c83")
        ax.axvline(0, color="black", lw=.8)
        ax.set(xlabel=importance["metric"].iloc[0], title="Held-out permutation importance")
        _plot_finish(fig, folder / f"{key}__permutation.png", validation_only)
        explanation_status[key] = _explain_native(bundle, sample, folder, key, validation_only)
        relevant = set(importance.head(5)["feature"]) | set(PROTECTIVE_CANDIDATES) | {
            "work_hours_per_week", "deadline_pressure_score"}
        relevant &= set(bundle["features"])
        profiles, folds, fold_importance_values = {}, {}, {}
        background = sample.head(min(200, len(sample)))
        for x, z in REQUESTED_INTERACTIONS:
            model_interactions.append({"model": key, "task": record["task"],
                                       "first_factor": x, "second_factor": z, "fold": "final",
                                       **model_pair_contrast(bundle, background, train, x, z)})
        for feature in sorted(relevant):
            profile = relationship_profile(bundle, background, train, feature)
            profiles[feature] = profile
            direction = profile_direction(profile)
            relationship_rows.append({"model": key, "task": record["task"], "feature": feature,
                                      **direction, "interpretation": "Marginal model profile, not causal"})
            profile.to_csv(folder / f"{key}__profile__{feature}.csv", index=False)
            fig, ax = plt.subplots(figsize=(6, 4))
            if not profile.empty:
                ax.plot(profile["value"].astype(str), profile["prediction"], marker="o")
                ax.tick_params(axis="x", labelrotation=30)
            ax.set(xlabel=feature, ylabel="Mean calibrated intention probability" if record["task"] == "intention" else "Mean predicted burnout score",
                   title="Marginal prediction profile (association)")
            _plot_finish(fig, folder / f"{key}__profile__{feature}.png", validation_only)
        for fold_number, path in enumerate(record.get("cv_bundle_paths", [])):
            cv = _load_bundle(run_root, path)
            validation_ids = cv.get("fold_validation_ids", [])
            fitting_ids = cv.get("fold_train_ids", [])
            if not len(validation_ids) or not len(fitting_ids):
                raise ValueError(f"Missing held-out fold IDs for stability: {path}")
            fold_frame = fixed_sample(df.loc[validation_ids], min(400, len(validation_ids)), seed=SEED + fold_number)
            fold_reference = df.loc[fitting_ids]
            fold_importance = permutation_table(cv, fold_frame, repeats=3,
                                                seed=SEED + fold_number, calibrated=False)
            top5 = set(fold_importance.head(5)["feature"])
            overall_top5 = set(importance.head(5)["feature"])
            joined = importance[["feature", "importance_mean"]].merge(
                fold_importance[["feature", "importance_mean"]], on="feature", suffixes=("_final", "_fold"))
            rho = float(spearmanr(joined["importance_mean_final"], joined["importance_mean_fold"]).statistic)
            stability_rows.append({"model": key, "fold": fold_number + 1,
                                   "top5_jaccard": len(top5 & overall_top5) / len(top5 | overall_top5),
                                   "rank_spearman": rho if np.isfinite(rho) else None,
                                   "n_validation": len(fold_frame), "importance_calibrated": False})
            for x, z in REQUESTED_INTERACTIONS:
                model_interactions.append({"model": key, "task": record["task"],
                                           "first_factor": x, "second_factor": z, "fold": str(fold_number + 1),
                                           **model_pair_contrast(cv, fold_frame.head(100), fold_reference, x, z)})
            for feature in sorted(relevant):
                profile = relationship_profile(cv, fold_frame.head(100), fold_reference,
                                               feature, calibrated=False)
                folds.setdefault(feature, []).append(profile_direction(profile)["direction"])
                fold_importance_values.setdefault(feature, []).append(float(
                    fold_importance.loc[fold_importance["feature"] == feature, "importance_mean"].iloc[0]))
        for feature in sorted(relevant):
            direction = profile_direction(profiles[feature])
            row = {"model": key, "task": record["task"], "feature_set": record["feature_set"],
                   "feature": feature, **direction,
                   "importance_mean": float(importance.loc[importance["feature"] == feature, "importance_mean"].iloc[0]),
                   "fold_directions": folds.get(feature, []),
                   "fold_importances": fold_importance_values.get(feature, []),
                   "supportive_candidate": feature in PROTECTIVE_CANDIDATES}
            row["protective_status"] = protective_status(row["direction"], row["importance_mean"],
                                                        row["fold_directions"],
                                                        fold_importances=row["fold_importances"],
                                                        validation_only=validation_only)
            evidence_rows.append(row)
    evidence = pd.DataFrame(evidence_rows)
    evidence.to_json(folder / "factor_evidence.json", orient="records", indent=2)
    csv_evidence = evidence.copy()
    csv_evidence["fold_directions"] = csv_evidence["fold_directions"].map(json.dumps)
    csv_evidence["fold_importances"] = csv_evidence["fold_importances"].map(json.dumps)
    csv_evidence.to_csv(folder / "factor_evidence.csv", index=False)
    csv_evidence[csv_evidence["supportive_candidate"]].to_csv(folder / "protective_factor_shortlist.csv", index=False)
    pd.DataFrame(relationship_rows).to_csv(folder / "relationship_directions.csv", index=False)
    pd.DataFrame(stability_rows).to_csv(folder / "explanation_stability.csv", index=False)
    recommendations = recommendation_matrix(evidence, validation_only=validation_only)
    recommendations.to_csv(folder / "preventive_recommendations.csv", index=False)
    model_interaction_table = pd.DataFrame(model_interactions)
    model_interaction_table.to_csv(folder / "requested_pair_model_interactions.csv", index=False)
    fig, axes = plt.subplots(2, 3, figsize=(15, 9))
    for row_number, task in enumerate(("burnout", "intention")):
        for column, (x, z) in enumerate(REQUESTED_INTERACTIONS):
            panel = model_interaction_table[
                (model_interaction_table["task"] == task) &
                (model_interaction_table["first_factor"] == x) &
                (model_interaction_table["second_factor"] == z) &
                (model_interaction_table["fold"] == "final") &
                (model_interaction_table["status"] == "reported")]
            ax = axes[row_number, column]
            if not panel.empty:
                labels = panel["model"].str.replace(f"{task}__", "", regex=False)
                ax.bar(labels, panel["interaction_contrast"], color="#326c83")
                ax.tick_params(axis="x", labelrotation=45)
            ax.axhline(0, color="gray", lw=.8)
            ax.set(title=f"{x}\nx {z}", ylabel="Interaction contrast (base log-odds)" if task == "intention" else "Interaction contrast (burnout score)")
    _plot_finish(fig, folder / "requested_pair_model_interactions.png", validation_only)

    interactions = []
    for x, z in REQUESTED_INTERACTIONS:
        for target in ("burnout_score", "job_change_intention"):
            table = interaction_bins(test, x, z, target)
            stem = f"interaction__{x}__{z}__{target}"
            table.to_csv(folder / f"{stem}.csv", index=False)
            interactions.append({"first_factor": x, "second_factor": z, "outcome": target,
                                 "method": "Observed joint-quantile outcome means",
                                 "interpretation": "Descriptive joint association; not an interaction significance or causal test",
                                 "reported_cells": int((table["status"] == "reported").sum())})
            fig, ax = plt.subplots(figsize=(8, 6))
            if not table.empty:
                grid = table.pivot(index="x_bin", columns="z_bin", values="reported_mean")
                im = ax.imshow(grid.to_numpy(), aspect="auto", cmap="viridis")
                ax.set_xticks(range(len(grid.columns)), grid.columns, rotation=45, ha="right")
                ax.set_yticks(range(len(grid.index)), grid.index)
                fig.colorbar(im, ax=ax, label=f"Observed mean {target}")
            ax.set(xlabel=z, ylabel=x, title="Observed joint association (small cells suppressed)")
            _plot_finish(fig, folder / f"{stem}.png", validation_only)
    pd.DataFrame(interactions).to_csv(folder / "interaction_analysis.csv", index=False)
    # Preserve the entire training comparison, including EBM additive/interaction
    # candidates, so extra predictive information is checked without test selection.
    cv_path = run_root / "cv_results.csv"
    if cv_path.exists():
        cv = pd.read_csv(cv_path)
        family_column = next((c for c in ("family", "model_family") if c in cv), None)
        if family_column:
            cv[cv[family_column].astype(str).str.contains("ebm|explainable", case=False)].to_csv(
                folder / "ebm_additive_interaction_cv_comparison.csv", index=False)

    sensitivity = []
    for record in index.get("sensitivity_models", []):
        clean_bundle = _load_bundle(run_root, record["bundle_path"])
        primary_path = record.get("original_bundle_path")
        if not primary_path:
            raise ValueError("Clean sensitivity bundle lacks original_bundle_path")
        primary = _load_bundle(run_root, primary_path)
        clean_test = test[test["years_at_company"] <= test["years_experience"]]
        target = "burnout_score" if record["task"] == "burnout" else "job_change_intention"
        clean_prediction = predict_bundle(clean_bundle, clean_test)
        original_prediction = predict_bundle(primary, clean_test)
        result = paired_bootstrap(clean_test[target].to_numpy(), clean_prediction, record["task"],
                                  _threshold(clean_bundle), other=original_prediction,
                                  other_threshold=_threshold(primary), resamples=bootstrap)
        result["model"] = model_key(record)
        result["contrast"] = "clean_training_minus_original_training_on_same_clean_test"
        result["clean_test_n"] = len(clean_test)
        sensitivity.append(result)
    if sensitivity:
        pd.concat(sensitivity, ignore_index=True).to_csv(folder / "tenure_sensitivity.csv", index=False)

    limitations = [
        "Synthetic provenance is described by the supplied report; the data-generation process is not independently verified.",
        "Cross-sectional intention is not actual departure or future burnout incidence.",
        "Permutation importance, SHAP, marginal profiles and binned interactions do not establish causation.",
        "Marginal profiles can create unsupported combinations of correlated predictors.",
        "Protective associations require positive final held-out importance and, within the same at least two of three held-out folds, both positive importance and negative profile direction; this is an exploratory rule, not a causal validation.",
        "Resource feasibility and employee relevance are unverified without organizational access or stakeholder review.",
        "No intervention-effectiveness model can be trained because no action-success or follow-up labels are supplied.",
        "Bootstrap intervals condition on fitted models and do not capture all training or provenance uncertainty.",
    ]
    if validation_only:
        limitations.insert(0, "SMOKE RUN: all outputs validate the implementation only and must not be used as paper results.")
    elif not index.get("research_results", True):
        limitations.insert(0, "PARTIAL MODEL SUITE: the prespecified comparison is incomplete; these outputs do not constitute the full study.")
    report = {"status": "completed", "mode": index.get("mode", "full"),
              "result_status": index.get("result_status", "unknown"),
              "study_status": study_status, "research_results": complete_suite,
              "validation_only": validation_only, "dataset_sha256": actual_hash,
              "analysis_code_sha256": ANALYSIS_CODE_SHA256,
              "test_rows": len(test), "explanation_rows": len(sample),
              "bootstrap_resamples": bootstrap, "model_count": len(records),
              "novelty_components": list(NOVELTY_COMPONENTS),
              "native_explanations": explanation_status,
              "sensitivity_status": "completed" if sensitivity else "not_available_in_training_index",
              "limitations": limitations,
              "component_outputs": {
                  "individual_factors": "*__permutation_importance.csv and native explanation files",
                  "relationships": "relationship_directions.csv and *__profile__*.csv",
                  "interactions": "requested_pair_model_interactions.csv and interaction_analysis.csv",
                  "potentially_protective_factors": "protective_factor_shortlist.csv",
                  "preventive_recommendations": "preventive_recommendations.csv"},
              "outputs": sorted(set(p.name for p in folder.iterdir() if p.is_file()) |
                                {"analysis_manifest.json", "RESULTS.md"})}
    heading = ("Validation-only implementation report" if validation_only else
               "Research analysis results" if complete_suite else "Partial model suite results")
    columns = ["model", "preferred_by_training_cv", "test_n", "average_precision", "roc_auc", "mae", "rmse", "r2"]
    columns = [c for c in columns if c in metrics]
    summary = f"# {heading}\n\n"
    if not validation_only and not complete_suite:
        summary += "**Partial suite:** these outputs preserve completed model analyses, but the prespecified study is incomplete and is not a completed research result.\n\n"
    summary += "These outputs describe held-out model associations. Preventive proposals require practical and outcome evaluation.\n\n"
    summary += _to_markdown(metrics[columns]) + "\n\n## Individual factors and relationships\n\n"
    summary += "Per-model importance tables and plots report held-out permutation loss, native contributions, and marginal prediction profiles.\n\n"
    summary += _to_markdown(pd.DataFrame(relationship_rows)[["model", "feature", "direction", "high_minus_low"]])
    summary += "\n\n## Requested factor interactions\n\n"
    summary += "The contrast is the change in a factor's base-model effect when its paired factor moves from its training lower to upper quartile. It is model non-additivity, not an intervention effect.\n\n"
    main_interactions = model_interaction_table[model_interaction_table["fold"] == "final"]
    interaction_columns = [c for c in ["model", "first_factor", "second_factor", "interaction_contrast", "scale", "status"]
                           if c in main_interactions]
    summary += _to_markdown(main_interactions[interaction_columns])
    summary += "\n\n## Potentially protective factors\n\n"
    supported = evidence[evidence["supportive_candidate"] &
                         evidence["protective_status"].eq("potentially_protective_association")]
    if supported.empty:
        summary += "No candidate met all prespecified protection checks in this run. All candidates and their evidence status remain in protective_factor_shortlist.csv.\n"
    else:
        summary += _to_markdown(supported[["model", "feature", "direction", "importance_mean", "high_minus_low", "protective_status"]])
    summary += "\n\n## Preventive action review\n\n"
    summary += _to_markdown(recommendations[["condition", "priority_status", "supporting_finding_count", "proposed_action"]])
    summary += "\n\n## Interpretation limits\n\n" + "\n".join(f"- {s}" for s in limitations) + "\n"
    (folder / "RESULTS.md").write_text(summary, encoding="utf-8")
    _write_json(folder / "analysis_manifest.json", report)
    print(f"Analysis completed: {folder}", flush=True)
    return report
