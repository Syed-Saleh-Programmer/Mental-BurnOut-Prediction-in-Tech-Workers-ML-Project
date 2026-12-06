# Research Novelty Proposal

**Proposed title:** Explaining Employee Burnout and Turnover Intention to Guide Workplace Support

> **Status:** The original computational study and the six-model factor follow-up are complete. See the [original results](data/research-runs/novelty-full/analysis/RESULTS.md), [follow-up results](data/research-runs/novelty-full/factor-extension/RESULTS.md), and [manuscript draft](doc/research/novelty/MANUSCRIPT_DRAFT.md). Preventive actions still require stakeholder review and follow-up evaluation.

## Research gap and proposed novelty

The existing RF/HistGradientBoosting study predicts **self-reported job-change intention** and already discusses influential features. The extension develops explanation and preventive support beyond feature rankings. [1, 2]

The approved novelty is:

> This research extends turnover-intention prediction by identifying individual workplace and wellbeing factors associated with employee burnout and intention to leave, explaining their relationships, and examining how they interact. It will also investigate potentially protective conditions associated with lower burnout or turnover intention and use these findings, together with relevant intervention evidence, to recommend and prioritize preventive organizational actions. Recommendations will consider evidence strength, modifiability, feasibility, and employee relevance, with their effectiveness requiring appropriate follow-up evaluation.

The framework connects three tasks:

- **Explain:** Identify individual factors, their relationships, interactions, and potentially protective conditions.
- **Prioritize:** Distinguish modifiable workplace conditions from descriptive attributes and develop evidence-linked preventive recommendations.
- **Evaluate:** Check predictive reliability, explanation stability, and recommendation traceability; assess intervention outcomes when follow-up data become available.

The intended contribution is their integration and evaluation in this research setting; originality remains subject to literature review.

## Aim and research questions

**Aim:** Develop and evaluate a framework that explains burnout and turnover intention and helps prioritize workplace support.

- Which factors are consistently associated with each outcome?
- How do relationships vary across factor levels, combinations, and sufficiently represented employee groups?
- Does burnout add predictive information beyond other workplace factors?
- Does manager support add predictive information for burnout and intention to leave? Does job satisfaction add information about intention to leave when burnout is already measured?
- Which conditions are associated with lower burnout or turnover intention, and are these patterns consistent?
- Which conditions can organizations change, what preventive actions could address them, and how should those actions be evaluated?

## Completed factor follow-up

The follow-up extends the original factor rankings by retraining six models that each omit one factor. It uses the same 20,000 test records for every comparison and keeps burnout in all intention-to-leave models.

- **Manager support** added a small amount of predictive information for burnout. It reduced mean absolute error by about 0.003 burnout-score points in both CatBoost and Explainable Boosting Machines. Its gains for intention to leave were near zero, and both paired intervals included zero.
- **Job satisfaction** added predictive information for intention to leave after accounting for burnout and the other recorded inputs. Average precision increased by 0.0186 in logistic regression and 0.0194 in CatBoost. Both exploratory paired intervals were above zero.

The follow-up reused the synthetic benchmark and was selected after the original analysis. Independent employee data are needed to confirm these patterns, and workplace interventions require their own evaluation. [Full comparisons and model files](data/research-runs/novelty-full/factor-extension/RESULTS.md)

## Application extension

The research lab presents the saved model results for preloaded test examples. The application combines team-level predictions, modeled factor comparisons, and the study findings to prepare possible workplace actions and ways to check progress. When configured, GPT-OSS on Groq adapts the guidance to the selected synthetic team sample. The workflow tests how the findings can be communicated and applied in a demo. Its usefulness and the effects of suggested actions require separate evaluation. [Application setup](README.md#connect-groq-for-the-support-plan)

## Proposed methodology

1. **Review data and reproduce the baseline.** Audit provenance, missingness, inconsistencies, and overlapping indicators. Train revised models separately. The supplied report describes the data as synthetic, requiring real-world validation. [2, 3]

2. **Analyze outcomes separately.** Exclude burnout and its derivatives when predicting burnout. Compare intention models with and without burnout, using common partitions.

3. **Explain factors and interactions.** Use descriptive analysis, permutation importance, suitable SHAP explanations, and EBM curves. Examine nonlinear patterns, hours with sleep, and deadline pressure with support. Check fold consistency and correlated predictors. [4, 5]

4. **Identify potentially protective conditions.** Examine support, autonomy, recovery, and work-life balance. Require clear outcome-specific relationships, fold consistency, and supporting plots. Report contradictory or insufficient evidence.

5. **Prioritize preventive actions.** Link supported conditions to intervention literature. Record organizational control, resources, employee relevance, and validation status. Seek stakeholder review where available; feasibility and relevance remain unverified without appropriate input. [6]

6. **Evaluate performance and outcomes.** Separate model fitting, calibration, threshold selection, and final testing. Report predictive metrics, explanation stability, and uncertainty. Follow-up evaluation requires organizational access, longitudinal outcomes, and preferably a comparison group.

## Protective factors and preventive recommendations

A **potentially protective factor** is a measured condition associated with a lower outcome, such as manager support. A **preventive action** is a proposed organizational response, such as manager training. The following directions require support from the completed analysis and relevant intervention evidence.

| Condition to investigate | Potentially protective condition | Possible preventive action |
| --- | --- | --- |
| Workload or deadline pressure | Manageable demands | Review staffing, task allocation, priorities, and deadlines |
| Poor recovery or work-life balance | Recovery opportunities | Review schedules, breaks, leave access, and after-hours expectations |
| Low manager support | Supportive management | Review manager training, communication, role clarity, and support opportunities |
| Low autonomy or job satisfaction | Participation and appropriate control | Review role design, employee participation, and development |

## Expected contribution

- Separate accounts of individual factors, relationships, and interactions for both outcomes.
- An evidence-supported shortlist of potentially protective conditions.
- A transparent method for translating modifiable conditions into prioritized preventive recommendations and evaluating them.
- Paired comparisons that distinguish the predictive information in manager support and job satisfaction from the direction of their model associations.

## Scope and limitations

- **Population:** Supplied technology-worker data; generalization requires validation.
- **Measurement:** Source burnout and the application's Copenhagen Burnout Inventory score are distinct. New measurements require consistent instruments and consent.
- **Interpretation:** Prediction, association, and SHAP do not establish causation or intervention benefits.
- **Outcomes:** Burnout, intention, and actual departure remain distinct. The current study can provide associations and proposals, not proven prevention.
- **Use:** Demographics support audits, not intervention targets. Practical studies require privacy, voluntary participation, and employee support.

## References and project sources

1. **Yelmi, Kusrini, and Gunawan (2026).** Comparative study of tuned Random Forest and Hist Gradient Boosting for job-change intention. [Supplied article](doc/research/725-Article%20Text-3840-2-10-20260625.pdf) · [English rendering](doc/research/Comparative%20Analysis%20of%20Tuned%20Random%20Forest%20and%20Hist%20Gradient%20Boosting.pdf) · [DOI](https://doi.org/10.51901/jiifkom.v5i02.725).
2. **Project artifacts:** [Notebook](data/notebooks/Mental_burnut_and_turn_over_latest.ipynb) · [Dataset](data/datasets/mental_health_burnout_tech_2026.csv) · [Saved model](data/models/turnover_pipeline.pkl) · [Analysis and known limitations](doc/PROJECT_ANALYSIS.md).
3. **Supplied methodological report:** [Broad Research for Improving Turnover Prediction Models](doc/research/Broad%20Research%20for%20Improving%20Turnover%20Prediction%20Models.pdf). Background material; publication metadata is unverified.
4. **Lundberg and Lee (2017).** [A Unified Approach to Interpreting Model Predictions](https://arxiv.org/abs/1705.07874).
5. **Janzing, Minorics, and Bloebaum (2020).** [Feature relevance quantification in explainable AI: A causal problem](https://proceedings.mlr.press/v108/janzing20a.html).
6. **World Health Organization (2022).** [WHO guidelines on mental health at work](https://www.who.int/publications-detail-redirect/9789240053052).

Implementation: [Colab and local run guide](doc/research/novelty/README.md) · [Manuscript draft](doc/research/novelty/MANUSCRIPT_DRAFT.md) · [Bibliography](doc/research/novelty/REFERENCES.bib).
