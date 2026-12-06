"""Verify experiment provenance and export loadable research model archives."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import posixpath
import re
from urllib.parse import quote, unquote
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
FULL_FAMILIES = {"linear", "random_forest", "hist_gradient_boosting", "catboost", "ebm"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _bounded_file(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError("Artifact paths must be nonempty relative paths")
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root.resolve()) or not candidate.is_file():
        raise ValueError(f"Missing artifact or path outside the experiment: {relative}")
    return candidate


def _read_json(root: Path, relative: str) -> dict:
    value = json.loads(_bounded_file(root, relative).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected an object in {relative}")
    return value


def verify_run(run_dir: Path, code_root: Path, *, require_full: bool = True,
               csv_path: Path | None = None) -> tuple[dict, dict]:
    """Bind completion, dataset, implementation, and model checkpoint records."""
    run_dir, code_root = Path(run_dir).resolve(), Path(code_root).resolve()
    index = _read_json(run_dir, "run_index.json")
    identity = _read_json(run_dir, "run_identity.json")
    report = _read_json(run_dir, "analysis/analysis_manifest.json")
    if index.get("training_complete") is not True or report.get("status") != "completed":
        raise ValueError("Complete training and analysis before exporting")
    mode = index.get("mode")
    if mode not in {"full", "smoke"} or identity.get("mode") != mode or report.get("mode") != mode:
        raise ValueError("Training, analysis, and identity modes differ")
    full = mode == "full" and index.get("research_results") is True
    if require_full and not full:
        raise ValueError("Only a completed full model suite can be packaged as research results")
    if full:
        if (report.get("research_results") is not True or report.get("validation_only") is not False
                or report.get("study_status") != "full_prespecified_suite_completed"
                or set(index.get("families", [])) != FULL_FAMILIES):
            raise ValueError("The analysis does not certify a completed full research suite")
    elif mode == "smoke":
        if (report.get("validation_only") is not True or report.get("research_results") is not False
                or report.get("study_status") != "validation_only"):
            raise ValueError("Smoke exports must remain validation-only")
    elif report.get("research_results") is not False or report.get("study_status") != "partial_suite_incomplete":
        raise ValueError("Partial model suites must retain their incomplete-study status")
    dataset_hash = identity.get("dataset_sha256")
    if (not isinstance(dataset_hash, str) or len(dataset_hash) != 64
            or index.get("dataset_sha256") != dataset_hash or report.get("dataset_sha256") != dataset_hash):
        raise ValueError("Dataset identity differs between training and analysis")
    if csv_path is not None and _sha256(Path(csv_path)) != dataset_hash:
        raise ValueError("Source CSV no longer matches the experiment")
    implementation = identity.get("implementation_sha256", {})
    for name in ("data", "training"):
        source = _bounded_file(code_root, f"research/{name}.py")
        if implementation.get(name) != _sha256(source):
            raise ValueError(f"Current {name} source differs from the fitted experiment")
    if report.get("analysis_code_sha256") != _sha256(_bounded_file(code_root, "research/analysis.py")):
        raise ValueError("Current analysis source differs from the completed report")
    _bounded_file(run_dir, index.get("manifest_path", "manifest.csv"))
    models = index.get("models", [])
    if not models or report.get("model_count") != len(models):
        raise ValueError("Training and analysis model inventories differ")
    for record in [*models, *index.get("sensitivity_models", [])]:
        bundle = _bounded_file(run_dir, record.get("bundle_path"))
        metadata = _read_json(run_dir, record.get("metrics_path"))
        if metadata.get("bundle_sha256") != _sha256(bundle):
            raise ValueError(f"Model checkpoint hash mismatch: {record.get('bundle_path')}")
        if metadata.get("metrics") != record.get("metrics"):
            raise ValueError(f"Metrics metadata differs from the model index: {record.get('metrics_path')}")
        _bounded_file(run_dir, record.get("prediction_path"))
        for relative in record.get("cv_bundle_paths", []):
            fold = _bounded_file(run_dir, relative)
            fold_metadata = _read_json(run_dir, Path(relative).with_suffix(".json").as_posix())
            if fold_metadata.get("bundle_sha256") != _sha256(fold):
                raise ValueError(f"CV checkpoint hash mismatch: {relative}")
    return index, report


def _loading_instructions(index: dict) -> str:
    kind = ("Full research experiment" if index.get("research_results") else
            "VALIDATION ONLY" if index.get("mode") == "smoke" else "PARTIAL MODEL SUITE")
    return f"""# Load the exported models

**Export status: {kind}.** Read experiment/analysis/RESULTS.md and its limitations.
Use the Python and package versions recorded in experiment/requirements-resolved.txt.
Extract this archive and run from its root so the included research package is importable.
Install requirements-research.txt in a separate environment, using the recorded versions
when reproducing the fitted models.

```python
import json
import joblib
import pandas as pd
from pathlib import Path
from research.training import predict_bundle

root = Path('.')
index = json.loads((root / 'experiment/run_index.json').read_text())
record = next(r for r in index['models'] if r['task'] == 'intention' and r['preferred'])
bundle = joblib.load(root / 'experiment' / record['bundle_path'])
profiles = pd.read_csv('your_compatible_profiles.csv')
probabilities = predict_bundle(bundle, profiles)
labels = probabilities >= bundle['threshold']
```

The source CSV is not duplicated. Its SHA-256 and frozen employee partitions are
recorded in experiment/. A smoke or partial export is not a completed paper result.
The preventive recommendations have not established intervention effectiveness.
"""


def _rebase_result_links(text: str, source: Path, archive_name: str, run_dir: Path) -> str:
    """Keep included result figures/tables linked when the run moves to experiment/."""
    def replace(match):
        raw = match.group(2)
        target = raw[1:-1] if raw.startswith("<") and raw.endswith(">") else raw
        if target.startswith(("http:", "https:", "mailto:", "#")):
            return match.group(0)
        filename, separator, fragment = target.partition("#")
        resolved = (source.parent / unquote(filename)).resolve()
        if not resolved.is_relative_to(run_dir.resolve()):
            return match.group(0)
        included = "experiment/" + resolved.relative_to(run_dir.resolve()).as_posix()
        start = posixpath.dirname(archive_name) or "."
        relative = quote(posixpath.relpath(included, start), safe="/")
        if separator:
            relative += "#" + fragment
        return match.group(1) + relative + match.group(3)
    return re.sub(r"(!?\[[^\]\n]*\]\()([^\)\n]+)(\))", replace, text)


def _write_archive(run_dir: Path, destination: Path, code_root: Path, index: dict,
                   extra_files: list[tuple[Path, str]], csv_path: Path | None = None) -> Path:
    run_dir, destination = run_dir.resolve(), destination.resolve()
    if destination.is_relative_to(run_dir):
        raise ValueError("Save the archive outside the experiment directory")
    csv_path = csv_path.resolve() if csv_path is not None else None
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".zip.tmp")
    with ZipFile(temporary, "w", compression=ZIP_DEFLATED, compresslevel=3) as archive:
        for path in sorted(run_dir.rglob("*")):
            relative = path.relative_to(run_dir)
            if not path.is_file() or any(part in {".cache", "__pycache__"} for part in relative.parts):
                continue
            if not path.resolve().is_relative_to(run_dir):
                raise ValueError(f"Exported file escapes the experiment directory: {relative}")
            if path.resolve() == csv_path:
                continue
            archive.write(path, "experiment/" + relative.as_posix())
        for path in sorted((code_root / "research").glob("*.py")):
            archive.write(path, "research/" + path.name)
        archive.write(_bounded_file(code_root, "requirements-research.txt"), "requirements-research.txt")
        for path, relative in extra_files:
            if path.suffix.lower() == ".md":
                archive.writestr(relative, _rebase_result_links(
                    path.read_text(encoding="utf-8"), path, relative, run_dir))
            else:
                archive.write(path, relative)
        archive.writestr("LOAD_MODELS.md", _loading_instructions(index))
    temporary.replace(destination)
    return destination


def package_colab_run(run_dir: Path, destination: Path, code_root: Path,
                      embedded_sources: dict[str, str], source_sha256: str,
                      csv_path: Path) -> Path:
    """Export Colab outputs with the exact embedded source, including smoke status."""
    code_root = Path(code_root).resolve()
    payload = json.dumps(embedded_sources, sort_keys=True).encode()
    if hashlib.sha256(payload).hexdigest() != source_sha256:
        raise ValueError("Embedded source digest does not match the notebook")
    for relative, expected in embedded_sources.items():
        if _bounded_file(code_root, relative).read_text(encoding="utf-8") != expected:
            raise ValueError(f"Colab source changed after notebook extraction: {relative}")
    index, _ = verify_run(run_dir, code_root, require_full=False, csv_path=csv_path)
    return _write_archive(Path(run_dir), Path(destination), code_root, index, [], Path(csv_path))


def package_run(run_dir: Path, destination: Path, *, source_root: Path | None = None,
                csv_path: Path | None = None) -> Path:
    """Package only full results produced by the current, verified source/notebook."""
    code_root = Path(source_root).resolve() if source_root is not None else ROOT
    index, _ = verify_run(run_dir, code_root, require_full=True, csv_path=csv_path)
    from research.build_notebook import notebook
    notebook_path = _bounded_file(code_root, "data/notebooks/Workplace_Support_Novelty_Colab.ipynb")
    if json.loads(notebook_path.read_text(encoding="utf-8")) != notebook(code_root):
        raise ValueError("The Colab notebook is stale; regenerate it before packaging")
    extras = [(_bounded_file(code_root, "Research Novelty.md"), "Research Novelty.md"),
              (notebook_path, "data/notebooks/Workplace_Support_Novelty_Colab.ipynb")]
    for path in sorted((code_root / "doc/research/novelty").glob("*")):
        if path.is_file():
            extras.append((path, path.relative_to(code_root).as_posix()))
    return _write_archive(Path(run_dir), Path(destination), code_root, index, extras, csv_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--data", type=Path, help="Optionally verify the original CSV too")
    args = parser.parse_args()
    print(package_run(args.run, args.output, csv_path=args.data))
