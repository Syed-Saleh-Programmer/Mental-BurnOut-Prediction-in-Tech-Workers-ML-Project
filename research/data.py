"""Dataset contracts and deterministic, shared experimental partitions."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split


SOURCE_COLUMNS = [
    "employee_id", "age", "gender", "country", "job_role", "seniority_level",
    "years_experience", "years_at_company", "company_size", "industry", "work_mode",
    "salary_usd", "work_hours_per_week", "meetings_per_day", "team_size",
    "sleep_hours_per_night", "exercise_days_per_week", "vacation_days_taken",
    "therapy_access", "uses_therapy", "ai_tools_daily", "manager_support_score",
    "work_life_balance_score", "job_satisfaction_score", "social_support_score",
    "deadline_pressure_score", "autonomy_score", "stress_score", "burnout_score",
    "phq9_score", "phq9_category", "gad7_score", "gad7_category", "burnout_level",
    "seeks_mental_health_support", "job_change_intention",
]
SOURCE_CATEGORICAL = [
    "gender", "country", "job_role", "seniority_level", "company_size", "industry",
    "work_mode", "phq9_category", "gad7_category", "burnout_level",
]
EXCLUDED = {
    "employee_id", "age", "gender", "country", "phq9_category", "gad7_category",
    "burnout_level", "job_change_intention",
}
WORKPLACE_EXCLUDED = {
    "burnout_score", "stress_score", "phq9_score", "gad7_score", "uses_therapy",
    "seeks_mental_health_support",
}
RANGES = {
    "age": (22, 55), "years_experience": (0, 25), "years_at_company": (.1, 15),
    "salary_usd": (40000, 267961), "work_hours_per_week": (35, 72),
    "meetings_per_day": (0, 12), "team_size": (2, 59),
    "sleep_hours_per_night": (3, 10), "exercise_days_per_week": (0, 7),
    "vacation_days_taken": (0, 30), "therapy_access": (0, 1), "uses_therapy": (0, 1),
    "ai_tools_daily": (0, 1), "manager_support_score": (1, 10),
    "work_life_balance_score": (1, 10), "job_satisfaction_score": (1, 10),
    "social_support_score": (1, 10), "deadline_pressure_score": (1, 10),
    "autonomy_score": (1, 10), "stress_score": (1, 10), "burnout_score": (0, 10),
    "phq9_score": (0, 27), "gad7_score": (0, 21),
    "seeks_mental_health_support": (0, 1), "job_change_intention": (0, 1),
}


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: str | Path, value: object) -> None:
    """Replace a JSON checkpoint atomically without leaving partial saves."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def feature_sets() -> dict[str, list[str]]:
    full = [column for column in SOURCE_COLUMNS if column not in EXCLUDED]
    without_burnout = [column for column in full if column != "burnout_score"]
    workplace = [column for column in full if column not in WORKPLACE_EXCLUDED]
    assert (len(full), len(without_burnout), len(workplace)) == (28, 27, 22)
    return {"full": full, "without_burnout": without_burnout, "workplace": workplace}


def target_column(task: str) -> str:
    if task == "intention":
        return "job_change_intention"
    if task == "burnout":
        return "burnout_score"
    raise ValueError(f"Unknown task: {task}")


def features_for(task: str, feature_set: str = "full") -> list[str]:
    sets = feature_sets()
    if feature_set not in sets:
        raise ValueError(f"Unknown feature set: {feature_set}")
    if task == "burnout" and feature_set == "full":
        return sets["without_burnout"]
    features = sets[feature_set]
    if target_column(task) in features:
        raise ValueError("The target cannot be a predictor")
    return features


def audit_dataset(frame: pd.DataFrame, *, strict_source: bool = True) -> dict:
    missing = sorted(set(SOURCE_COLUMNS) - set(frame.columns))
    extra = sorted(set(frame.columns) - set(SOURCE_COLUMNS))
    if missing or extra:
        raise ValueError(f"Source schema mismatch; missing={missing}, unexpected={extra}")
    if frame.employee_id.isna().any() or frame.employee_id.duplicated().any():
        raise ValueError("Employee reference IDs must be present and unique")
    if frame[["job_change_intention", "burnout_score", "burnout_level"]].isna().any().any():
        raise ValueError("Targets and the stratification category must not be missing")
    if not set(frame.job_change_intention.unique()).issubset({0, 1}):
        raise ValueError("job_change_intention must contain only 0 and 1")
    if frame.job_change_intention.nunique() != 2:
        raise ValueError("Both intention classes are required")
    outside = {}
    for column, (lower, upper) in RANGES.items():
        numeric = pd.to_numeric(frame[column], errors="raise")
        present = numeric.dropna().to_numpy(dtype=float)
        if not np.isfinite(present).all():
            raise ValueError(f"Nonfinite values in {column}")
        count = int(((numeric < lower) | (numeric > upper)).sum())
        if count:
            outside[column] = count
    if outside:
        raise ValueError(f"Values outside the documented source ranges: {outside}")
    binary = ["therapy_access", "uses_therapy", "ai_tools_daily", "seeks_mental_health_support"]
    for column in binary:
        if not set(frame[column].dropna().unique()).issubset({0, 1}):
            raise ValueError(f"{column} must be binary")
    expected_categories = {
        "burnout_level": pd.cut(frame.burnout_score, [-np.inf, 3.5, 5.5, 7, np.inf],
                                labels=["Low", "Moderate", "High", "Severe"]),
        "phq9_category": pd.cut(frame.phq9_score, [-np.inf, 4, 9, 14, 19, np.inf],
                                 labels=["None (0-4)", "Mild (5-9)", "Moderate (10-14)",
                                         "Moderately Severe (15-19)", "Severe (20-27)"]),
        "gad7_category": pd.cut(frame.gad7_score, [-np.inf, 4, 9, 14, np.inf],
                                 labels=["Minimal (0-4)", "Mild (5-9)", "Moderate (10-14)",
                                         "Severe (15-21)"]),
    }
    category_mismatches = {}
    for column, expected in expected_categories.items():
        present = expected.notna() & frame[column].notna()
        category_mismatches[column] = int((expected[present].astype(str) !=
                                           frame.loc[present, column].astype(str)).sum())
    counts = {str(int(key)): int(value) for key, value in
              frame.job_change_intention.value_counts().sort_index().items()}
    if strict_source and (len(frame) != 100000 or counts != {"0": 67998, "1": 32002}):
        raise ValueError("The full protocol expects the supplied 100000-row source dataset "
                         "with 67998/32002 intention labels; inspect changed input first")
    return {
        "rows": len(frame), "columns": len(frame.columns), "intention_counts": counts,
        "missing_by_column": {key: int(value) for key, value in frame.isna().sum().items()},
        "duplicate_full_rows": int(frame.duplicated().sum()),
        "unique_employee_ids": int(frame.employee_id.nunique()),
        "score_category_mismatches": category_mismatches,
        "tenure_exceeds_experience": int((frame.years_at_company > frame.years_experience).sum()),
        "numeric_ranges": {column: {"min": float(frame[column].min()),
                                    "max": float(frame[column].max())} for column in RANGES},
        "provenance": "The supplied methodological report describes the data as synthetic; "
                      "its generation process has not been independently established.",
    }


def joint_strata(frame: pd.DataFrame) -> pd.Series:
    return frame.job_change_intention.astype(str) + "|" + frame.burnout_level.astype(str)


def make_manifest(frame: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """Split before preprocessing; the same employee partition serves both targets."""
    indices = frame.index.to_numpy()
    development, test = train_test_split(indices, test_size=.2, random_state=seed,
                                          stratify=joint_strata(frame))
    training, calibration_threshold = train_test_split(
        development, test_size=.25, random_state=seed,
        stratify=joint_strata(frame.loc[development]))
    calibration, threshold = train_test_split(
        calibration_threshold, test_size=.5, random_state=seed,
        stratify=joint_strata(frame.loc[calibration_threshold]))
    pieces = []
    for name, selected in [("train", training), ("calibration", calibration),
                           ("threshold", threshold), ("test", test)]:
        pieces.append(pd.DataFrame({"row_index": selected,
                                    "employee_id": frame.loc[selected, "employee_id"].to_numpy(),
                                    "partition": name}))
    manifest = pd.concat(pieces, ignore_index=True).sort_values("row_index").reset_index(drop=True)
    if len(manifest) != len(frame) or manifest.employee_id.duplicated().any():
        raise AssertionError("Partition overlap or incomplete partition coverage")
    return manifest


def load_data_and_manifest(csv_path: str | Path, output_dir: str | Path):
    frame = pd.read_csv(csv_path)
    manifest = pd.read_csv(Path(output_dir) / "manifest.csv")
    expected = frame.iloc[manifest.row_index.to_numpy()].employee_id.to_numpy()
    if not np.array_equal(expected, manifest.employee_id.to_numpy()):
        raise ValueError("Partition manifest does not match the supplied CSV")
    return frame, manifest
