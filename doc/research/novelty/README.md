# Workplace support research workflow

This workflow implements the five parts of the approved novelty: **individual factors, relationships, interactions, potentially protective factors, and preventive recommendations**. It trains separate burnout and turnover-intention models and exports evidence for the manuscript. An exploratory follow-up trains six reduced models to test the additional information provided by manager support and job satisfaction. The supplied dataset is described as synthetic; results are specific to that benchmark until validated with real employee data.

## Files

- [Colab notebook](../../../data/notebooks/Workplace_Support_Novelty_Colab.ipynb): setup, training, analysis, and saved outputs.
- [Research code](../../../research): reproducible data preparation, models, explanations, and recommendation generation.
- [Manuscript draft](MANUSCRIPT_DRAFT.md): complete draft using the verified full-run results.
- [Validation record](VALIDATION.md): completed local experiment, saved-prediction checks, and tests.
- [Bibliography](REFERENCES.bib): reusable citation metadata.
- [Novelty proposal](../../../Research%20Novelty.md): the approved contribution and research questions.

## Run in Google Colab

1. Upload the notebook to Colab and select a Python CPU runtime.
2. Run the installation and embedded-source setup cells.
3. Mount Drive and set the CSV path to the supplied `mental_health_burnout_tech_2026.csv`. Set a separate output directory on Drive.
4. Run the smoke workflow first. It uses a smaller sample of the actual CSV and reduced model budgets to check the implementation. **Its outputs are validation-only and must not be reported as full research findings.**
5. Choose full mode and run the training cells. The notebook uses shared partitions and saves completed fits so the experiment can resume across sessions.
6. Run analysis with 1,000 bootstrap resamples and a fixed sample of 1,000 held-out records for expensive explanations.
7. Run the manager-support and job-satisfaction follow-up after full training and analysis. Review the comparisons, plots, and recommendation matrix before transferring results to the manuscript.
8. Download the completed experiment directory or retain it on Drive, together with its environment lock and data hash.

If the runtime disconnects, rerun setup, point to the same data and output directory, and resume the matching configuration. A changed dataset, mode, feature definition, or training configuration requires a different run directory. Colab resource availability varies; completion is not tied to one session.

If package versions have changed in a fresh session, install the run's `requirements-resolved.txt` before resuming and restart the runtime if requested. The experiment refuses to mix checkpoints from different code or library versions.

## Run locally

From the repository root, use an isolated Python environment and install the research dependencies. The completed local experiment used Python 3.12.14 in `.venv-research`; its exact package versions are in the run's `requirements-resolved.txt`:

```powershell
python -m pip install -r requirements-research.txt
```

Run a complete technical smoke check:

```powershell
python -m research.cli all --data data/datasets/mental_health_burnout_tech_2026.csv --output data/research-runs/novelty-smoke --mode smoke --bootstrap 100 --explanation-rows 100
```

Audit the source before full training:

```powershell
python -m research.cli audit --data data/datasets/mental_health_burnout_tech_2026.csv --output data/research-runs/source-audit
```

Train the full experiment, run or resume its sensitivity analysis, then analyze it:

```powershell
python -m research.cli train --data data/datasets/mental_health_burnout_tech_2026.csv --output data/research-runs/novelty-full --mode full
python -m research.cli sensitivity --data data/datasets/mental_health_burnout_tech_2026.csv --output data/research-runs/novelty-full --jobs 2
python -m research.cli analyze --data data/datasets/mental_health_burnout_tech_2026.csv --output data/research-runs/novelty-full --bootstrap 1000 --explanation-rows 1000
```

The training entry point includes tenure sensitivity by default; the standalone command safely resumes that stage. `all` runs training, sensitivity, and analysis together. Use `python -m research.cli --help` and subcommand help for available options, including `--seed`, `--jobs`, and `--families`. Omitting `--families` runs the full five-family comparison; a subset is labeled a partial suite. Research outputs belong in `data/research-runs/`, separate from the supplied model and application inference path.

Run the exploratory comparison after completing the five-family suite:

```powershell
python -m research.factor_extension --data data/datasets/mental_health_burnout_tech_2026.csv --run data/research-runs/novelty-full
```

The follow-up uses the same remaining features, partitions, and family settings as the reference run, omitting one factor per refit. It compares manager support for both outcomes and job satisfaction for intention to leave while retaining burnout. The six loadable `.joblib` files, held-out predictions, paired intervals, and a verification record are under `factor-extension/` in the full run. [Follow-up results](../../../data/research-runs/novelty-full/factor-extension/RESULTS.md)

Verify the saved bundles against their predictions and partition assignments, then create an archive containing the models, research code, notebook, manuscript, tables, and figures:

```powershell
python -m research.verify_run --data data/datasets/mental_health_burnout_tech_2026.csv --run data/research-runs/novelty-full
python -m research.package_run --run data/research-runs/novelty-full --output data/research-runs/workplace-support-research.zip --data data/datasets/mental_health_burnout_tech_2026.csv
```

The archive includes `LOAD_MODELS.md`. Full packaging checks dataset and source identity, checkpoint hashes, analysis completion, and notebook freshness. Colab's final cell also includes the embedded source when exporting a validation-only smoke run.

## Experimental contract

| Component | Fixed procedure |
| --- | --- |
| Outcomes | Continuous source burnout score and binary self-reported job-change intention |
| Predictors | 27 for burnout; 27 for intention without burnout; 28 with burnout; demographics reserved for audits |
| Partitions | 60% training, 10% calibration, 10% threshold selection, 20% final test; seed 42; joint intention/burnout-category stratification |
| Selection | Common three-fold training CV; classification average precision; regression MAE; simpler configurations resolve ties |
| Comparison models | Logistic/Ridge, Random Forest, HistGradientBoosting, CatBoost, EBM, and dummy baselines |
| Probability handling | Separate sigmoid calibration, then F1 threshold selection; also report a 0.5 threshold |
| Ablation | Paired intention models differing only by burnout inclusion under the same selected configuration |
| Explanations | Held-out permutation importance, suitable SHAP, EBM effects, relationship profiles, and fold stability |
| Interactions | Four-point contrasts for the requested pairs on the base-model scale, plus separately labeled observed joint means and learned EBM terms |
| Uncertainty | 1,000 paired bootstrap resamples; intention resampling preserves the observed test prevalence |
| Subgroups | At least 200 records; classification also requires at least 30 positive and 30 negative cases |
| Data sensitivity | Remove tenure/experience inconsistencies and compare fits on the same clean held-out subset |

Preprocessing, model selection, calibration, threshold selection, and final evaluation use their assigned observations. Explanations describe the fitted model and their stated output scale. A change in predicted probability is not evidence of an intervention effect.

## Read the outputs

The run root contains `run_index.json`, `manifest.csv`, data audit and environment files, cross-validation results, fitted bundles, and held-out predictions. Check completion status, mode, and whether the prespecified model suite is complete before using a number.

Analysis artifacts are saved under `<run>/analysis/`:

| Artifact | Content |
| --- | --- |
| `model_metrics.csv`, `metric_intervals.csv` | Held-out estimates and bootstrap intervals |
| `burnout_information_ablation.csv` | Paired with-burnout minus without-burnout comparisons |
| `subgroup_audits.csv`, `explanation_sample_ids.csv` | Group reporting eligibility and the fixed explanation sample |
| `factor_evidence.csv`, `factor_evidence.json` | Factor direction, importance, fold evidence, and protective status |
| `relationship_directions.csv`, `explanation_stability.csv` | Marginal profile directions and rank consistency |
| `requested_pair_model_interactions.csv` | Base-model four-point contrasts for final fits and available held-out CV folds |
| `interaction_analysis.csv` | Descriptive joint-bin outcome means, kept separate from model non-additivity |
| `ebm_additive_interaction_cv_comparison.csv` | Training-CV comparison of additive and interaction configurations |
| `protective_factor_shortlist.csv` | All predeclared supportive candidates, including unsupported and conflicting cases |
| `preventive_recommendations.csv` | Finding-to-action mapping and validation status |
| `tenure_sensitivity.csv` | Paired cleaned-versus-original fits on identical clean test observations |
| `analysis_manifest.json`, `RESULTS.md` | Analysis completion metadata, interpretation limits, and readable results |

PNG figures, per-model explanation CSVs, and CatBoost SHAP arrays accompany these tables. Four-point interaction contrasts use the training lower and upper quartiles. Intention contrasts use the base-model log-odds scale so probability calibration cannot create an apparent interaction. The contrast measures model non-additivity, not a causal interaction or a verified action effect.

Potentially protective labels require positive final held-out permutation importance and a decreasing profile. At least two of the three cross-validation folds must each show both a decreasing profile and positive importance. This is an exploratory agreement check. Supplementary workplace fits lack their own fold-stability evidence and cannot independently establish a protective label. Candidate factors with conflicting or insufficient evidence remain visible with that status. Recommendations with both supporting and contradictory findings are labeled `mixed_model_evidence_requires_review`. Feasibility, employee relevance, and intervention effectiveness remain unverified where the study provides no corresponding evidence.

## Completed experiment and further use

The full local run is saved in `data/research-runs/novelty-full/`. Its [results](../../../data/research-runs/novelty-full/analysis/RESULTS.md) and the manuscript use the full 100,000-record source, 20,000-record final test set, 1,000 bootstrap resamples, and 1,000-record explanation sample. The preferred models were selected using training cross-validation. The Colab notebook has been validated locally; execution in a remote Colab account has not been performed.

For a new run, retain the same selection rule and replace reported values only after its analysis completes. Report weak results, contradictory relationships, and recommendations lacking support. Do not convert smoke-check outputs into research claims or describe self-reported intention as observed departure.
