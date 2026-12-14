"""Build the standalone Colab notebook from the reviewed research source files."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "data/notebooks/Workplace_Support_Novelty_Colab.ipynb"


def cell(kind: str, source: str) -> dict:
    value = {"cell_type": kind, "metadata": {}, "source": source.strip() + "\n"}
    if kind == "code":
        value.update(execution_count=None, outputs=[])
    value["id"] = hashlib.sha256((kind + source).encode()).hexdigest()[:12]
    return value


def notebook(source_root: Path | None = None) -> dict:
    project_root = Path(source_root).resolve() if source_root is not None else ROOT
    files = {str(path.relative_to(project_root)).replace("\\", "/"): path.read_text(encoding="utf-8")
             for path in sorted((project_root / "research").glob("*.py"))
             if path.name != "build_notebook.py"}
    files["requirements-research.txt"] = (project_root / "requirements-research.txt").read_text(encoding="utf-8")
    install_requirements = [line.strip() for line in files["requirements-research.txt"].splitlines()
                            if line.strip() and not line.startswith("#")
                            and not line.startswith(("pytest", "nbformat"))]
    install_command = "%pip install -q " + " ".join(json.dumps(line) for line in install_requirements)
    payload = json.dumps(files, sort_keys=True).encode()
    digest = hashlib.sha256(payload).hexdigest()
    # Plain base64 is byte-for-byte stable across Python/zlib versions.
    encoded = base64.b64encode(payload).decode()
    cells = [
        cell("markdown", """
# Explaining Employee Burnout and Turnover Intention to Guide Workplace Support

This notebook implements five connected analyses: individual factors, their relationships,
interactions, potentially protective conditions, and evidence-linked preventive recommendations.

Use **Runtime → Change runtime type → CPU**. Upload the supplied CSV to Google Drive first.
The reviewed Python modules are embedded below; a GitHub clone is not needed.

`full` runs the approved protocol. `smoke` is a reduced real-data software check and does not
produce publication results. Models are checkpointed after each fit. Keep the same source CSV,
configuration, and output folder when resuming; use a new folder when changing the experiment.
"""),
        cell("markdown", "## 1 Install the research environment\nRun this in a fresh CPU runtime. If Colab requests a session restart, restart and resume from this cell."),
        cell("code", install_command),
        cell("markdown", "## 2 Mount Drive and choose paths\nEdit `CSV_PATH` to the actual source CSV. Leave `MODE = \"full\"` for the paper experiment."),
        cell("code", """
from google.colab import drive
drive.mount('/content/drive')
from pathlib import Path
import os
os.environ.setdefault('MPLCONFIGDIR', '/content/workwell_matplotlib')
CSV_PATH = Path('/content/drive/MyDrive/Workwell Research/mental_health_burnout_tech_2026.csv')
MODE = 'full'  # 'smoke' checks software only
RUN_DIR = Path('/content/drive/MyDrive/Workwell Research/runs') / f'novelty-{MODE}-v1'
SEED, JOBS = 42, 2
assert CSV_PATH.is_file(), f'Upload the supplied CSV and correct CSV_PATH: {CSV_PATH}'
RUN_DIR.mkdir(parents=True, exist_ok=True)
print('Source:', CSV_PATH, '\\nOutputs:', RUN_DIR)
"""),
        cell("markdown", "## 3 Load the embedded research code\nThe source hash makes the notebook implementation identifiable. This cell writes only the research modules into Colab's temporary workspace."),
        cell("code", f"""
import base64, hashlib, json, sys
SOURCE_SHA256 = '{digest}'
_payload = base64.b64decode('{encoded}')
assert hashlib.sha256(_payload).hexdigest() == SOURCE_SHA256
CODE_ROOT = Path('/content/workwell_research')
for _name, _source in json.loads(_payload).items():
    _path = CODE_ROOT / _name
    _path.parent.mkdir(parents=True, exist_ok=True)
    _path.write_text(_source, encoding='utf-8')
sys.path.insert(0, str(CODE_ROOT))
print('Embedded research source:', SOURCE_SHA256)
"""),
        cell("markdown", "## 4 Audit the source data\nThe full source must have the documented schema and class counts. Category mismatches and tenure inconsistencies are reported rather than repaired silently."),
        cell("code", """
import pandas as pd
from research.data import audit_dataset, sha256_file, write_json
source = pd.read_csv(CSV_PATH)
audit = audit_dataset(source, strict_source=True)
audit['dataset_sha256'] = sha256_file(CSV_PATH)
write_json(RUN_DIR / 'source_audit.json', audit)
display(pd.Series({k: v for k, v in audit.items() if not isinstance(v, dict)}))
display(pd.Series(audit['score_category_mismatches'], name='Category mismatches'))
del source
"""),
        cell("markdown", """
## 5 Train and checkpoint the models

The same 60/10/10/20 partitions serve both outcomes. Three-fold training CV selects
configurations using AP or MAE. Calibration and decision thresholds have separate partitions.
RF/HistGB, linear models, CatBoost, and EBM are compared; the burnout-information ablation
uses the same family configuration. Workplace-and-recovery models support the explanatory analysis.
This cell may span multiple sessions: rerun it to resume completed fits.
"""),
        cell("code", """
from research.training import run_training
run = run_training(CSV_PATH, RUN_DIR, mode=MODE, seed=SEED, n_jobs=JOBS)
print('Training checkpoints:', RUN_DIR)
"""),
        cell("markdown", "## 6 Check sensitivity to inconsistent tenure records\nRefit the selected models without inconsistent records and compare on the identical clean test subset."),
        cell("code", """
from research.training import run_sensitivity
sensitivity = run_sensitivity(CSV_PATH, RUN_DIR, n_jobs=JOBS)
print('Verified tenure-clean model refits:', len(sensitivity))
"""),
        cell("markdown", """
## 7 Evaluate and explain the findings

Generate held-out metrics and paired bootstrap intervals, calibration/PR and regression figures,
permutation rankings, SHAP/native EBM explanations, relationship and interaction plots, subgroup
audits, explanation stability, and evidence-linked protective/action tables.
"""),
        cell("code", """
from research.analysis import run_analysis
analysis = run_analysis(CSV_PATH, RUN_DIR, bootstrap=1000,
                        explanation_rows=1000, n_jobs=JOBS)
summary_keys = ['mode', 'study_status', 'test_rows', 'explanation_rows',
                'bootstrap_resamples', 'model_count', 'sensitivity_status']
display(pd.Series({key: analysis[key] for key in summary_keys}, name='Analysis summary'))
"""),
        cell("markdown", "## 8 Compare manager support and job satisfaction\nThe exploratory follow-up trains six models that each omit one factor. It pairs them with the full-run models on the original test records. The intention models keep burnout in every comparison."),
        cell("code", """
from research.factor_extension import run_extension
if MODE == 'full':
    follow_up = run_extension(CSV_PATH, RUN_DIR)
    print('Verified follow-up models:', follow_up['models_verified'])
    display(pd.read_csv(RUN_DIR / 'factor-extension' / 'factor_comparisons.csv'))
else:
    print('The follow-up requires a completed full run.')
"""),
        cell("markdown", "## 9 Inspect exported tables and figures\nEvery table includes results from the actual run. Smoke outputs remain software-validation evidence only."),
        cell("code", """
from IPython.display import display, Image, Markdown
ANALYSIS_DIR = RUN_DIR / 'analysis'
for name in ['model_metrics.csv', 'burnout_information_ablation.csv',
             'protective_factor_shortlist.csv', 'preventive_recommendations.csv',
             'requested_pair_model_interactions.csv', 'explanation_stability.csv',
             'tenure_sensitivity.csv']:
    path = ANALYSIS_DIR / name
    if path.is_file():
        print('\\n', name)
        display(pd.read_csv(path).head(20))
figures = [ANALYSIS_DIR / 'classification_curves.png',
           ANALYSIS_DIR / 'requested_pair_model_interactions.png']
figures += sorted(ANALYSIS_DIR.glob('*__residuals.png'))
figures += sorted(ANALYSIS_DIR.glob('*__shap.png'))
for path in figures:
    if not path.is_file():
        continue
    print(path.relative_to(RUN_DIR))
    display(Image(filename=str(path), width=900))
print('All other factor curves, EBM effects, and tables:', ANALYSIS_DIR)
"""),
        cell("markdown", """
## 10 Interpret protective conditions and preventive proposals

A potentially protective factor is a measured condition associated with lower predicted outcomes.
A preventive action is an organizational proposal linked to that condition and intervention evidence.
Read the direction, fold stability, contradictory results, and validation status before shortlisting an action.
The CSV does not establish intervention effectiveness, organizational cost, or employee acceptability.

The synthetic-data description and unknown generation process limit generalization. Intention is
distinct from actual departure; the source burnout measure is distinct from the application's CBI.
Use the manuscript draft and references supplied with the project, and populate findings only from a full run.
"""),
        cell("markdown", "## 11 Download the research outputs\nThe verified archive includes experiment outputs, the exact embedded research package, requirements, and model-loading instructions. The source CSV and caches are excluded. Smoke exports retain their validation-only status."),
        cell("code", """
from research.package_run import package_colab_run
archive = package_colab_run(
    RUN_DIR, Path('/content/workplace_support_research.zip'), CODE_ROOT,
    embedded_sources=json.loads(_payload), source_sha256=SOURCE_SHA256,
    csv_path=CSV_PATH,
)
from google.colab import files
files.download(str(archive))
"""),
    ]
    return {"nbformat": 4, "nbformat_minor": 5, "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"},
        "colab": {"name": TARGET.name}, "research_source_sha256": digest,
    }, "cells": cells}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if the notebook differs from its source")
    args = parser.parse_args()
    expected = json.dumps(notebook(), indent=1, ensure_ascii=False) + "\n"
    if args.check:
        if not TARGET.is_file() or TARGET.read_text(encoding="utf-8") != expected:
            raise SystemExit("Colab notebook is stale; run python -m research.build_notebook")
        print("Colab notebook matches the research source.")
    else:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        TARGET.write_text(expected, encoding="utf-8")
        print(TARGET)


if __name__ == "__main__":
    main()
