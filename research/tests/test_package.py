"""Small provenance fixtures test export guards, never empirical research results."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from research.package_run import package_colab_run, package_run, verify_run


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


@pytest.fixture
def export_fixture(tmp_path):
    """Metadata-only negative-test fixture; its bytes are deliberately not a model."""
    root, run = tmp_path / "source", tmp_path / "run"
    (root / "research").mkdir(parents=True)
    for name in ("__init__", "data", "training", "analysis"):
        (root / f"research/{name}.py").write_text('"""Export unit-test fixture only."""\n')
    (root / "requirements-research.txt").write_text("# Export fixture only\n")
    csv = tmp_path / "source.csv"
    csv.write_text("fixture_id\n1\n")
    (run / "models").mkdir(parents=True)
    bundle = run / "models/unit-test-fixture.joblib"
    bundle.write_bytes(b"unit-test integrity bytes, not a fitted model")
    metadata = {"bundle_sha256": digest(bundle), "metrics": {"fixture_metric": 1}}
    save(run / "models/fixture.metrics.json", metadata)
    (run / "models/fixture.predictions.csv").write_text("fixture_prediction\n0\n")
    (run / "manifest.csv").write_text("fixture_partition\ntest\n")
    model = {"task": "intention", "family": "linear", "feature_set": "full",
             "bundle_path": "models/unit-test-fixture.joblib", "preferred": True,
             "metrics_path": "models/fixture.metrics.json", "metrics": metadata["metrics"],
             "prediction_path": "models/fixture.predictions.csv", "cv_bundle_paths": []}
    identity = {"mode": "full", "dataset_sha256": digest(csv),
                "implementation_sha256": {name: digest(root / f"research/{name}.py")
                                          for name in ("data", "training")}}
    index = {"mode": "full", "training_complete": True, "research_results": True,
             "dataset_sha256": digest(csv), "manifest_path": "manifest.csv",
             "families": ["linear", "random_forest", "hist_gradient_boosting", "catboost", "ebm"],
             "models": [model], "sensitivity_models": []}
    report = {"mode": "full", "status": "completed", "research_results": True,
              "validation_only": False, "study_status": "full_prespecified_suite_completed",
              "dataset_sha256": digest(csv), "model_count": 1,
              "analysis_code_sha256": digest(root / "research/analysis.py")}
    save(run / "run_identity.json", identity)
    save(run / "run_index.json", index)
    save(run / "analysis/analysis_manifest.json", report)
    return root, run, csv, identity, index, report


def test_export_rejects_mismatched_dataset_identity(export_fixture):
    root, run, _, _, _, report = export_fixture
    report["dataset_sha256"] = "0" * 64
    save(run / "analysis/analysis_manifest.json", report)
    with pytest.raises(ValueError, match="Dataset identity"):
        verify_run(run, root)


@pytest.mark.parametrize("module", ["data", "training", "analysis"])
def test_export_rejects_current_code_not_used_by_run(export_fixture, module):
    root, run, *_ = export_fixture
    path = root / f"research/{module}.py"
    path.write_text(path.read_text() + "# changed after the fixture run\n")
    with pytest.raises(ValueError, match=f"Current {module} source differs"):
        verify_run(run, root)


def test_export_rejects_a_partial_analysis_even_with_full_training_flag(export_fixture):
    root, run, _, _, _, report = export_fixture
    report["research_results"] = False
    report["study_status"] = "partial_suite_incomplete"
    save(run / "analysis/analysis_manifest.json", report)
    with pytest.raises(ValueError, match="completed full research suite"):
        verify_run(run, root)


def test_export_rejects_corrupted_model_and_metrics_metadata(export_fixture):
    root, run, _, _, index, _ = export_fixture
    model = index["models"][0]
    metadata_path = run / model["metrics_path"]
    metadata = json.loads(metadata_path.read_text())
    metadata["metrics"] = {"fixture_metric": 2}
    save(metadata_path, metadata)
    with pytest.raises(ValueError, match="Metrics metadata differs"):
        verify_run(run, root)
    metadata["metrics"] = model["metrics"]
    save(metadata_path, metadata)
    (run / model["bundle_path"]).write_bytes(b"corrupted fixture")
    with pytest.raises(ValueError, match="checkpoint hash mismatch"):
        verify_run(run, root)


def test_export_rejects_paths_outside_the_experiment(export_fixture):
    root, run, _, _, index, _ = export_fixture
    index["models"][0]["metrics_path"] = "../outside.json"
    save(run / "run_index.json", index)
    with pytest.raises(ValueError, match="outside the experiment"):
        verify_run(run, root)


def test_export_verifies_sensitivity_and_cv_checkpoint_hashes(export_fixture):
    root, run, _, _, index, _ = export_fixture
    record = dict(index["models"][0])
    record["bundle_path"] = "models/corrupted-sensitivity-fixture.joblib"
    (run / record["bundle_path"]).write_bytes(b"different sensitivity fixture bytes")
    index["sensitivity_models"] = [record]
    save(run / "run_index.json", index)
    with pytest.raises(ValueError, match="checkpoint hash mismatch"):
        verify_run(run, root)
    index["sensitivity_models"] = []
    fold = run / "cv/fixture.joblib"
    fold.parent.mkdir()
    fold.write_bytes(b"CV integrity fixture")
    save(fold.with_suffix(".json"), {"bundle_sha256": "0" * 64})
    index["models"][0]["cv_bundle_paths"] = ["cv/fixture.joblib"]
    save(run / "run_index.json", index)
    with pytest.raises(ValueError, match="CV checkpoint hash mismatch"):
        verify_run(run, root)


def test_full_packaging_refuses_stale_notebook(export_fixture, tmp_path):
    root, run, *_ = export_fixture
    save(root / "data/notebooks/Workplace_Support_Novelty_Colab.ipynb", {"cells": []})
    with pytest.raises(ValueError, match="notebook is stale"):
        package_run(run, tmp_path / "not-written.zip", source_root=root)
    assert not (tmp_path / "not-written.zip").exists()


def test_colab_validation_archive_includes_code_and_excludes_source_and_cache(export_fixture, tmp_path):
    root, run, csv, identity, index, report = export_fixture
    for document in (identity, index, report):
        document["mode"] = "smoke"
    index["research_results"] = report["research_results"] = False
    report.update(validation_only=True, study_status="validation_only")
    save(run / "run_identity.json", identity)
    save(run / "run_index.json", index)
    save(run / "analysis/analysis_manifest.json", report)
    cache = run / ".cache/fixture.txt"
    cache.parent.mkdir()
    cache.write_text("not an experiment artifact")
    sources = {path.relative_to(root).as_posix(): path.read_text()
               for path in (root / "research").glob("*.py")}
    sources["requirements-research.txt"] = (root / "requirements-research.txt").read_text()
    source_hash = hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()
    archive = package_colab_run(run, tmp_path / "validation.zip", root, sources, source_hash, csv)
    with ZipFile(archive) as zipped:
        assert "research/training.py" in zipped.namelist()
        assert "research/data.py" in zipped.namelist()
        assert "requirements-research.txt" in zipped.namelist()
        assert "experiment/run_index.json" in zipped.namelist()
        assert "LOAD_MODELS.md" in zipped.namelist()
        assert "VALIDATION ONLY" in zipped.read("LOAD_MODELS.md").decode()
        assert not any(".cache" in name for name in zipped.namelist())
        assert "source.csv" not in zipped.namelist()


def test_colab_export_rejects_source_that_changed_after_extraction(export_fixture, tmp_path):
    root, run, csv, *_ = export_fixture
    sources = {"research/training.py": "# not the source extracted by the notebook\n"}
    source_hash = hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()
    with pytest.raises(ValueError, match="source changed after notebook extraction"):
        package_colab_run(run, tmp_path / "not-written.zip", root, sources, source_hash, csv)
