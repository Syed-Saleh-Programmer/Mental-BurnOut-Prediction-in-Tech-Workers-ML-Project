"""Build read-only assets for PHP from the trusted project files. Run from the repo root."""

import json
from pathlib import Path
import sqlite3
import sys

from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import hr, main, self_assessment, workplace
from backend.service import ProjectService

BUILD = Path(__file__).parent / "build"


def write(name, data):
    (BUILD / name).write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8"
    )


def export_model(service):
    """Export exactly the supported binary one-hot + HistGB + isotonic pipeline."""
    (binary,) = service.pipeline.calibrated_classifiers_
    (calibration,) = binary.calibrators
    prep = binary.estimator["prep"]
    trees = binary.estimator["clf"]
    encoder = prep.named_transformers_["cat"]
    if (list(binary.classes) != [0, 1] or calibration.out_of_bounds != "clip"
            or encoder.drop is not None or encoder.handle_unknown != "ignore"
            or trees.n_trees_per_iteration_ != 1):
        raise ValueError("Unsupported pipeline. Review the PHP scorer before deploying this artifact.")
    categories = dict(zip(encoder.feature_names_in_, [c.tolist() for c in encoder.categories_], strict=True))
    numeric = list(service.artifact["num_cols"])
    expected = [f"cat__{key}_{value}" for key, values in categories.items() for value in values]
    expected.extend(f"num__{key}" for key in numeric)
    if list(prep.get_feature_names_out()) != expected:
        raise ValueError("The preprocessing feature order has changed.")

    forest = []
    for (predictor,) in trees._predictors:
        if predictor.nodes["is_categorical"].any():
            raise ValueError("Native categorical splits are unsupported.")
        forest.append([
            float(n["value"]) if n["is_leaf"] else
            [int(n["feature_idx"]), float(n["num_threshold"]), int(n["left"]), int(n["right"])]
            for n in predictor.nodes
        ])
    write("model.json", {
        "categories": categories, "numeric": numeric, "bias": float(trees._baseline_prediction.item()),
        "trees": forest, "x": calibration.X_thresholds_.tolist(), "y": calibration.y_thresholds_.tolist(),
    })
    # Exercise unseen combinations as well as real rows. Only the build stage needs these cases.
    sample = service.df[service.raw_columns].sample(512, random_state=42)
    mixed = [dict(service.defaults, **{f["name"]: v}) for f in service.fields
             for v in (f["options"] if f["kind"] == "category" else [f["min"], f["max"]])]
    cases = sample.to_dict(orient="records") + mixed + [service.defaults]
    write("parity.json", {"rows": cases, "expected": service.predict(cases)["predictions"]})


def export():
    BUILD.mkdir(exist_ok=True)
    service = ProjectService()
    main.app.state.service = service
    export_model(service)
    with sqlite3.connect(BUILD / "research.sqlite") as db:
        service.df.to_sql("profiles", db, index=False, if_exists="replace")
        db.execute("CREATE UNIQUE INDEX profiles_id ON profiles(employee_id)")
        db.execute("CREATE INDEX cohorts ON profiles(work_mode, country, job_role)")
    write("schema.json", main.schema())
    write("research.json", service.research())
    write("health.json", main.health())
    write("assessment.json", self_assessment.questionnaire())
    write("hr.json", {
        "fields": hr.destinations(service), "metrics": hr.METRICS, "groups": hr.GROUPS,
        "aliases": hr.ALIASES, "domain": hr.DOMAIN, "max_rows": hr.MAX_ROWS, "max_bytes": hr.MAX_BYTES,
    })
    demo = workplace.demo_data()
    write("guidance.json", {
        "models": workplace.PROVIDER_MODELS, "topics": workplace.TOPICS,
        "schema": workplace.ProviderPlan.model_json_schema(),
        "contexts": {key: workplace.study_context(cohort, demo) for key, cohort in demo["cohorts"].items()},
    })
    write("openapi.json", main.app.openapi())
    for name, render in [("docs", get_swagger_ui_html), ("redoc", get_redoc_html)]:
        page = render(openapi_url="/openapi.json", title=main.app.title)
        (BUILD / f"{name}.html").write_bytes(page.body)


if __name__ == "__main__":
    export()
