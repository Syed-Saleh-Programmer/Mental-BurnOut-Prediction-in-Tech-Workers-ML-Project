"""Command-line entry point for the separate, reproducible research experiment."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def _summary(stage: str, result: dict | list, output: Path) -> None:
    if isinstance(result, list):
        summary = {"stage": stage, "models": len(result), "output": str(output)}
    else:
        fields = ("mode", "result_status", "study_status", "training_complete", "rows_used",
                  "partition_counts", "preferred_families", "status", "test_rows",
                  "explanation_rows", "bootstrap_resamples", "model_count")
        summary = {"stage": stage, "output": str(output),
                   **{key: result[key] for key in fields if key in result}}
    print(json.dumps(summary, indent=2, default=str))


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(dest="command", required=True)
    for name in ("audit", "train", "analyze", "sensitivity", "all"):
        command = commands.add_parser(name)
        command.add_argument("--data", type=Path, required=True, help="Supplied source CSV")
        command.add_argument("--output", type=Path, required=True, help="Separate experiment directory")
        command.add_argument("--mode", choices=("full", "smoke"), default="full")
        command.add_argument("--seed", type=int, default=42)
        command.add_argument("--jobs", type=int, default=2)
        command.add_argument("--families", nargs="+", help="Model-family subset; omitted means all five")
        command.add_argument("--bootstrap", type=int, default=1000)
        command.add_argument("--explanation-rows", type=int, default=1000)
    return result


def main(argv: list[str] | None = None) -> None:
    args = parser().parse_args(argv)
    if not args.data.is_file():
        raise SystemExit(f"Source CSV not found: {args.data}. No fallback data are generated.")
    if args.jobs < 1 or args.bootstrap < 1 or args.explanation_rows < 2:
        raise SystemExit("Jobs and bootstrap resamples must be positive; explanation rows must be at least two.")
    args.output.mkdir(parents=True, exist_ok=True)
    cache = args.output.resolve() / ".cache" / "matplotlib"
    cache.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(cache))
    if args.command == "audit":
        import pandas as pd
        from research.data import audit_dataset, sha256_file, write_json
        audit = audit_dataset(pd.read_csv(args.data), strict_source=True)
        audit["dataset_sha256"] = sha256_file(args.data)
        write_json(args.output / "source_audit.json", audit)
        print(json.dumps(audit, indent=2))
        return
    if args.command in ("train", "all"):
        from research.training import run_training
        result = run_training(args.data, args.output, mode=args.mode,
                              families=args.families, seed=args.seed, n_jobs=args.jobs)
        _summary("training", result, args.output)
    if args.command in ("sensitivity", "all"):
        from research.training import run_sensitivity
        result = run_sensitivity(args.data, args.output, n_jobs=args.jobs)
        _summary("sensitivity", result, args.output)
    if args.command in ("analyze", "all"):
        from research.analysis import run_analysis
        result = run_analysis(args.data, args.output, bootstrap=args.bootstrap,
                              explanation_rows=args.explanation_rows, n_jobs=args.jobs)
        _summary("analysis", result, args.output / "analysis")


if __name__ == "__main__":
    main()
