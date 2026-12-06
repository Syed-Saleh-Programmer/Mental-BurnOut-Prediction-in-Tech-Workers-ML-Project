# Research validation record

The approved five-part research workflow was implemented and the full experiment completed locally on the supplied CSV. The [manuscript](MANUSCRIPT_DRAFT.md) reports these full-run results. The [Colab notebook](../../../data/notebooks/Workplace_Support_Novelty_Colab.ipynb) contains the same research source and a CPU workflow; remote execution in a Colab account has not been performed.

## Completed experiment

| Check | Verified result |
| --- | --- |
| Source | 100,000 records, 36 columns |
| CSV SHA-256 | `c5902fc3d9e2379d67aee8aa816b53ef94e96e7614a5e73bf476f10bc83399c3` |
| Shared partitions | 60,000 training; 10,000 calibration; 10,000 threshold selection; 20,000 final test |
| Seed and CV | Seed 42; three common training folds |
| Training inventory | Five model families, dummy comparators, burnout-exclusion comparisons, and supplementary workplace fits |
| Final bundles | 21 main/comparison bundles and two tenure-clean preferred fits |
| Explanation sample | 1,000 fixed held-out records |
| Uncertainty | 1,000 bootstrap resamples, paired for model comparisons |
| CatBoost SHAP | Four native-explanation reconstructions passed the additivity check |
| Runtime | Python 3.12.14; exact packages saved in `requirements-resolved.txt` |

The run's [analysis manifest](../../../data/research-runs/novelty-full/analysis/analysis_manifest.json) certifies `full_prespecified_suite_completed`. Dataset and producer-source hashes bind the trained checkpoints to the analysis. Smoke outputs are stored separately and do not supply manuscript findings.

## Saved-artifact verification

The [verification report](../../../data/research-runs/novelty-full/verification.json) confirms:

- All employee IDs are assigned once to disjoint partitions.
- All 23 final bundles use their assigned training observations; classifiers use the assigned calibration and threshold observations.
- Predictors exclude identifiers, audit demographics, target-derived categories, and the broken mental-load feature. Burnout predictors exclude burnout itself.
- Reloaded bundles reproduce saved predictions on 64 held-out records per bundle, including raw probabilities, calibrated probabilities, and thresholded labels where applicable.
- Thirty selected CV checkpoints share the same three folds and keep each validation fold separate from its fit observations.
- Main intervals, burnout ablations, and tenure comparisons retain 1,000 resamples.
- All five novelty components and four finding-to-action rows are present. Feasibility and employee relevance retain their unverified status.

From the repository root, repeat this verification in the research environment:

```powershell
.\.venv-research\Scripts\python.exe -m research.verify_run --data data/datasets/mental_health_burnout_tech_2026.csv --run data/research-runs/novelty-full
```

## Software and presentation checks

The research test suite passed **52 tests**. Coverage includes feature exclusions, partition and calibration boundaries, threshold tie handling, checkpoint provenance, incomplete-run rejection, explanation/action status, metric parity, notebook cell compilation and embedded source, and portable archive links.

```powershell
.\.venv-research\Scripts\python.exe -m pytest research/tests -q
.\.venv-research\Scripts\python.exe -m research.build_notebook --check
```

The three manuscript figures were visually checked for readable labels, scales, and layout. Local manuscript result links resolve to saved artifacts. The export rebases these links to the archive's `experiment/` directory and includes model-loading instructions, code, the notebook, tables, figures, and the manuscript. The source CSV and the local Python environment are excluded.

## Manager support and job satisfaction follow-up

Six reduced model bundles were trained and reloaded successfully. Each reproduced its saved predictions on all 20,000 original test records. The intention comparisons verified raw and calibrated probabilities, decision labels, and the separate calibration and threshold partitions. Each reduced model removed the intended factor and retained all other reference features. The follow-up used 1,000 paired bootstrap resamples per comparison. [Follow-up results](../../../data/research-runs/novelty-full/factor-extension/RESULTS.md) · [Verification record](../../../data/research-runs/novelty-full/factor-extension/verification.json)

The factors were chosen after reviewing the initial findings. The comparisons are exploratory and reuse the original holdout. A different employee sample is needed for confirmation.

## Interpretation limits

The supplied report describes the data as synthetic, and its generator is unverified. Completion establishes reproducible computation on this benchmark. It does not establish population validity, future departure prediction, causal protective effects, stakeholder acceptability, or successful preventive interventions. All four action categories contain mixed model evidence and require review; organizational feasibility and employee relevance require setting-specific information.
