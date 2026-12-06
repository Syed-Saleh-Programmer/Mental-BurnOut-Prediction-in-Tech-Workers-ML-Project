# Explaining Employee Burnout and Turnover Intention to Guide Workplace Support

**Research manuscript draft · December 2026**

## Abstract

We evaluated an explainable framework for studying employee burnout, intention to leave, and candidates for workplace support. The supplied benchmark contained 100,000 technology-worker records described as synthetic. Five model families were compared under shared partitions with separate classifier calibration and threshold selection. On 20,000 test records, the preferred CatBoost burnout model achieved a mean absolute error (MAE) of 0.6840, and the preferred logistic intention model achieved average precision (AP) of 0.4821. Including burnout increased logistic AP by 0.0082. In six exploratory refits, manager support reduced burnout MAE by 0.0032 in CatBoost and 0.0029 in Explainable Boosting Machines. Its intention AP differences were near zero. Job satisfaction increased AP by 0.0186 in logistic regression and 0.0194 in CatBoost with burnout retained in both comparisons. Interaction results were small or inconsistent, and all four preventive-action proposals had mixed evidence. The follow-up shows how predictive information differs by outcome and factor within the benchmark. Workplace intervention effectiveness requires independent evaluation.

**Keywords:** employee burnout; turnover intention; explainable machine learning; protective factors; preventive actions; workplace support

## 1 Introduction

Burnout and intention to leave are related workplace concerns with distinct meanings. The source burnout score describes a reported condition, while turnover intention describes a stated intention to change jobs. Neither is an observed departure. Studying both outcomes makes it possible to examine shared factors and ask whether burnout contributes predictive information beyond other measured indicators.

The source study compared tuned Random Forest and Histogram-based Gradient Boosting for turnover intention and discussed burnout, deadline pressure, and stress as influential features [1]. This extension examines the direction and shape of relationships, factor combinations, explanation consistency, and the organizational implications of those findings. An influential predictor may be non-actionable, reflect another measurement, or have a relationship that differs between outcomes. Support proposals therefore require separate consideration of organizational control, evidence, resources, and employee relevance.

The aim is to develop and evaluate a framework that explains burnout and turnover intention and helps prioritize workplace support. Its contribution connects five activities: identifying individual factors; examining their relationships; analyzing interactions; investigating potentially protective conditions; and recommending preventive actions grounded in findings and intervention evidence. The intended contribution is their integration and evaluation in this research setting.

The research questions concern consistent factors, relationship and interaction patterns, burnout's additional predictive information, potentially protective conditions, and the evidence needed to prioritize and evaluate preventive support. The follow-up asks whether manager support adds predictive information for either outcome and whether job satisfaction adds information about intention to leave when burnout is already measured.

## 2 Related work

Jeong et al. compared burnout classifiers using occupational-stress measures and interpreted model behavior with SHAP [2]. Park et al. compared logistic regression, nearest-neighbor, and boosted-tree methods for turnover intention [3]. These studies support separate outcome definitions and retaining simpler models as serious comparators. Anand J et al. used validated employee surveys to model burnout, work-life balance, and intention to leave and assessed the predictive contribution of wellbeing measures [4]. The present follow-up assesses manager support across the two outcomes and tests job satisfaction while retaining burnout in each intention model. Population, measurement, and data provenance differ between the studies.

CatBoost handles mixed numerical and categorical inputs through specialized boosting methods [5]. Explainable Boosting Machines expose additive feature functions and selected interactions [6]. SHAP attributes model outputs to feature contributions [7]. These explanations do not by themselves identify the effect of changing a workplace condition; correlated measurements and explanatory assumptions affect interpretation [8].

A potentially protective factor is a measured condition associated with a lower outcome. A preventive action is an organizational response intended to address a condition. Manager support, for example, is a measurement; manager training is a possible response. WHO guidance covers organizational interventions and manager training [9], but does not validate a particular action in this benchmark. The present framework joins model findings with such external evidence while recording unresolved feasibility and effectiveness.

## 3 Methods

### 3.1 Data and outcomes

The supplied CSV contains 100,000 records and 36 columns. Its methodological report describes it as synthetic [10]; the original generation process is unverified. The audit checks identifiers, missingness, duplicates, ranges, target labels, score/category consistency, and tenure exceeding experience. Inconsistent-tenure records remain in the primary analysis and are assessed separately.

Burnout is continuous-score regression on the source 0–10 indicator, which is distinct from the application's Copenhagen Burnout Inventory score. Intention is binary classification, with 1 denoting self-reported job-change intention. Intention is never used to predict burnout; burnout and its derivatives are excluded from burnout predictors.

### 3.2 Predictors

Employee ID, age, gender, country, the three score-derived categories, and the intention target are removed from the common predictor pool. Demographics remain available for audits. This gives 28 intention predictors with burnout and 27 without it; burnout regression uses the 27 non-burnout predictors. The old `total_mental_load` is omitted because its implementation duplicates stress.

The supplementary workplace-and-recovery analysis removes burnout, stress, PHQ-9, GAD-7, therapy use, and support-seeking, leaving 22 predictors. It examines workplace relationships without overlapping symptom information. All predictor relationships are contemporaneous; their availability establishes no temporal order.

### 3.3 Partitions and preprocessing

One manifest serves both outcomes: 60% training, 10% calibration, 10% threshold selection, and 20% final test, stratified jointly by intention and burnout category with seed 42. Partition overlap is checked. Preprocessing is fitted within training folds. Linear models use numerical imputation/scaling and categorical imputation/one-hot encoding; RF and HistGradientBoosting use appropriate imputation and encoding; CatBoost and EBM retain native categorical handling. Primary analyses retain the source class distribution without oversampling.

### 3.4 Fitting and selection

Common three-fold training CV selects classification configurations by mean AP and regression configurations by mean MAE, favoring simpler configurations in ties. CatBoost uses fixed iterations; EBM and HistGradientBoosting use internal training-fold validation for stopping. The scoring fold is not used for stopping. Preferred models are chosen before final-test evaluation.

| Family | Configuration |
| --- | --- |
| Logistic/Ridge | Logistic C = 1, maximum 2,000 iterations; Ridge alpha = 1 |
| Random Forest | 200 trees, depth 16, minimum leaf size 10 |
| HistGradientBoosting | 300 iterations, learning rate 0.05, 31 leaves, minimum leaf size 30, L2 = 1 |
| CatBoost | Depth 4 or 6; 500 iterations, learning rate 0.05, L2 = 3, CPU |
| EBM | Additive or five interactions; 128 bins, four outer bags, maximum 2,000 rounds, learning rate 0.03 |

Paired intention fits retain the selected family configuration and differ only in burnout inclusion. CatBoost and EBM also receive the 22-feature analysis. Dummy comparators use class-prior probabilities and the training median.

### 3.5 Calibration and evaluation

Classifiers are refitted on training 60%. Probabilities on calibration 10% are clipped to [10⁻⁶, 1 − 10⁻⁶], converted to log-odds, and used to fit a one-variable logistic calibration mapping. F1 thresholds are chosen on threshold-selection 10%, with ties resolved by the higher threshold. Results at 0.5 are retained.

Classification metrics include AP, ROC-AUC, Brier score, log loss, calibration, F1, precision, recall, balanced accuracy, and confusion matrices. AP is not treated as interchangeable with trapezoidal PR area. Regression metrics include MAE, RMSE, R², residuals, and out-of-scale prediction frequency.

Intervals use 1,000 percentile bootstrap resamples of held-out predictions. Intention resampling preserves the observed class composition; burnout resampling is unstratified. Paired comparisons use identical sampled rows and each model's frozen threshold. Intervals condition on fitted models and do not capture all training or provenance uncertainty.

### 3.6 Explanations and interactions

Held-out permutation importance and suitable SHAP/native EBM explanations use a fixed sample of 1,000 test records. Final permutation importance uses five shuffles; fold checks use three. Contributions are labeled on their output scale; raw-model explanations do not automatically explain the calibration mapping.

Leading-five relationships use nine training-derived value quantiles from the 5th to 95th percentiles. A decreasing profile requires a lower upper-endpoint prediction and Spearman correlation ≤−0.5 between grid values and mean predictions; the increasing rule is symmetric. Flat, nonmonotonic, and categorical relationships retain separate labels. Top-five Jaccard and rank correlations compare final and saved fold importance estimates. Correlated predictors can produce unsupported combinations in marginal profiles.

Requested pairs are hours/sleep, deadline pressure/manager support, and hours/autonomy. At training 25th/75th percentiles, a four-point contrast compares the first factor's modeled change at high versus low values of its partner, averaging over held-out backgrounds. Intention contrasts use base-model log-odds and burnout contrasts use score units. Saved CV fits provide fold comparisons. These contrasts measure model non-additivity, not causal interaction. Observed joint-quantile means are reported separately, suppressing cells below 30; EBM terms and additive-versus-interaction CV scores provide additional evidence.

### 3.7 Protective conditions and recommendations

Candidates include support, autonomy, recovery, work-life balance, and satisfaction. A protective label requires positive final held-out importance, a decreasing profile, and at least two of three saved folds each showing both decreasing direction and positive importance. This is an exploratory screening rule. Contradictory and insufficient evidence remain visible. Workplace-only fits lack their own fold checks and cannot independently establish protection.

Recommendations cover workload/deadlines, recovery/work-life balance, manager support, and autonomy/satisfaction. Each records findings, organizational control, external evidence, resources, employee relevance, and validation status. Supporting and contradictory evidence yields mixed-evidence review status. No action-effectiveness model is trained because the CSV has no intervention-success labels. Feasibility and employee relevance remain unverified without setting-specific evidence or participant review.

### 3.8 Subgroups sensitivity and reproducibility

Group reporting requires ≥200 records and, for classification, ≥30 cases per class. Audits cover job role, work mode, and demographics. Preferred models are refitted after excluding tenure inconsistencies and compared on identical clean test observations. Data and code hashes, partitions, features, CV fits, calibration, thresholds, predictions, explanations, and environment versions are retained. Smoke runs are separate technical checks and supply no manuscript results.

### 3.9 Manager support and job satisfaction follow-up

The initial analysis motivated six exploratory refits. To assess manager support, we removed its score from the full CatBoost and EBM burnout models and from the full logistic regression and CatBoost intention models. To assess job satisfaction, we removed its score from the same two intention model families. Each refit omitted one score while retaining all other predictors and the selected model settings. Burnout remained in every intention model. The refits reused the original training, calibration, threshold-selection, and final test partitions. Where applicable, classifiers were recalibrated and thresholds were selected using their assigned partitions.

Paired comparisons used the same 20,000 test records. Differences are the metric with the factor minus the metric without it. Negative differences favor including a factor for burnout MAE, and positive differences favor including it for intention AP. Percentile intervals used 1,000 paired resamples with class stratification for intention. Because factor selection was informed by the initial results and the same test records were reused, these intervals are unadjusted and exploratory. Marginal profiles used training-derived values and a fixed sample of 1,000 test records to describe the shape and direction of fitted relationships.

## 4 Results

The completed full experiment used 100,000 source records, a 20,000-record final test, 1,000 explanation records, and 1,000 bootstrap resamples. It produced 21 primary/ablation/supplementary model bundles and two tenure-clean fits. Full tables and plots accompany the summary below.

### 4.1 Data audit

The audit confirmed 100,000 unique IDs, no missing cells or duplicated full rows, and zero burnout/PHQ-9/GAD-7 score-category mismatches. There were 18,101 tenure/experience inconsistencies (18.101%), retained in the primary analysis. The final test contained 6,400 positive intention labels (32.0%).

**Table 1. Verified partition composition.**

| Partition | Records | Stay intention | Job-change intention |
| --- | ---: | ---: | ---: |
| Training | 60,000 | 40,799 | 19,201 |
| Calibration | 10,000 | 6,799 | 3,201 |
| Threshold selection | 10,000 | 6,800 | 3,200 |
| Final test | 20,000 | 13,600 | 6,400 |

### 4.2 Predictive performance

**CatBoost was preferred for burnout by training CV** (MAE 0.6875), selecting depth 6. Test MAE was 0.6840 (95% CI 0.6762–0.6907), RMSE 0.8605 (0.8513–0.8682), and R² 0.896115 (0.893635–0.898774). EBM was close in point performance; no paired superiority claim is made.

**Table 2. Primary burnout regression.** All fits use 27 predictors and the same test records. Raw regression predictions were not clipped.

| Model | CV MAE | Test MAE | Test RMSE | Test R² | Outside 0–10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ridge | 0.7042 | 0.7044 | 0.8816 | 0.890958 | 2.875% |
| Random Forest | 0.7516 | 0.7391 | 0.9291 | 0.878897 | 0.000% |
| HistGradientBoosting | 0.6983 | 0.6924 | 0.8712 | 0.893519 | 1.425% |
| CatBoost | 0.6875 | 0.6840 | 0.8605 | 0.896115 | 1.850% |
| EBM | 0.6895 | 0.6868 | 0.8622 | 0.895715 | 2.405% |
| Median dummy | — | 2.2057 | 2.6699 | −0.000003 | 0.000% |

**Logistic regression was preferred for intention by training CV** (AP 0.4791). Test AP was 0.4821 (95% CI 0.4724–0.4922), ROC-AUC 0.6841 (0.6763–0.6915), and Brier score 0.19836 (0.19677–0.20008).

**Table 3. Primary intention probability performance with 28 predictors.** Lower Brier/log loss is preferable; higher AP/ROC-AUC is preferable.

| Model | CV AP | Test AP | ROC-AUC | Brier | Log loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| Logistic | 0.4791 | 0.4821 | 0.6841 | 0.19836 | 0.57992 |
| Random Forest | 0.4723 | 0.4759 | 0.6801 | 0.19897 | 0.58142 |
| HistGradientBoosting | 0.4741 | 0.4759 | 0.6821 | 0.19856 | 0.58010 |
| CatBoost | 0.4746 | 0.4806 | 0.6834 | 0.19821 | 0.57930 |
| EBM | 0.4768 | 0.4791 | 0.6828 | 0.19849 | 0.58015 |
| Class-prior dummy | — | 0.3200 | 0.5000 | 0.21760 | 0.62687 |

At its independently selected threshold 0.2602, logistic F1 was 0.5402 (95% CI 0.5343–0.5461), precision 0.4114, and recall 0.7861. At 0.5, F1 was 0.3063 and recall 0.2150. The selected threshold classified 61.14% positive despite 32.0% observed intention prevalence. Classification shares are model decisions, not departure rates. Figure 1 shows the closely grouped PR curves and calibrated probability ranges.

![Held-out precision recall and calibration curves](figures/classification_curves.png)

**Figure 1.** Final-test precision–recall curves and calibration diagrams after separate probability calibration. The dashed PR reference is observed intention prevalence; the calibration diagonal denotes equality of predicted and observed proportions. Curves do not establish real-world calibration.

### 4.3 Additional burnout information

Including burnout improved AP point estimates in all five paired families. Logistic AP rose from 0.4739 to 0.4821: difference 0.008223 (95% CI 0.004496–0.012105). Its ROC-AUC difference was 0.004971 (0.002542–0.007175), Brier difference −0.001166 (−0.001668 to −0.000630), and F1 difference 0.002799 (−0.000858 to 0.006641). Thus the ranking/probability improvements did not imply a clearly resolved F1 improvement at the separately selected thresholds.

**Table 4. Burnout inclusion and paired AP uncertainty.** All differences are with burnout minus without burnout on identical test records.

| Family | Δ AP | 95% CI for Δ AP | Δ Brier | Δ F1 |
| --- | ---: | --- | ---: | ---: |
| Logistic | +0.008223 | 0.004496–0.012105 | −0.001166 | +0.002799 |
| Random Forest | +0.006127 | 0.001930–0.009841 | −0.001036 | +0.002308 |
| HistGradientBoosting | +0.005205 | 0.000587–0.010567 | −0.001357 | +0.001480 |
| CatBoost | +0.010024 | 0.006531–0.013708 | −0.001396 | +0.001058 |
| EBM | +0.006683 | 0.004428–0.008997 | −0.001063 | +0.000723 |

Without the six symptom/help-seeking indicators, supplementary CatBoost burnout MAE was 1.1392 and R² 0.7153; its intention AP was 0.4522. Corresponding EBM values were 1.1472, 0.7123, and 0.4535. The primary models' stronger performance therefore depended partly on information unavailable in the 22-feature analysis.

### 4.4 Individual factors relationships and stability

The preferred burnout model's leading permutation factors were stress, PHQ-9, GAD-7, hours, and sleep; EBM had the same top five. The preferred intention model was dominated by burnout and job satisfaction. Its smaller work-mode/company-size contributions were positive in only three of five shuffles, whereas the leading three were positive in all five.

**Table 5. Leading held-out permutation factors.** Values are mean error increases for burnout and AP decreases for intention over five shuffles of the 1,000-record sample. The two scales are not comparable.

| Rank | Burnout CatBoost factor | MAE increase | Intention logistic factor | AP decrease |
| --- | --- | ---: | --- | ---: |
| 1 | Stress | 1.1633 | Burnout | 0.1619 |
| 2 | PHQ-9 | 0.2102 | Job satisfaction | 0.0423 |
| 3 | GAD-7 | 0.1953 | GAD-7 | 0.0107 |
| 4 | Weekly work hours | 0.1263 | Work mode | 0.0034 |
| 5 | Nightly sleep | 0.0907 | Company size | 0.0004 |

Burnout profiles increased with stress, PHQ-9, GAD-7, and working hours and decreased with sleep. Intention profiles increased with burnout and GAD-7 and decreased with job satisfaction. Across training 5th-to-95th-percentile profiles, logistic mean probability changed by +0.3873 for burnout and −0.1912 for satisfaction. These are marginal model comparisons, not action effects. Contrary patterns included lower predicted burnout at higher deadline-pressure scores and higher predicted burnout at higher work-life-balance scores.

Burnout top-five Jaccard agreement was 1.0 across all three folds for CatBoost and EBM. CatBoost full-rank correlations were 0.804–0.887. Logistic intention rankings were less stable: Jaccard 0.250–0.667 and rank correlation −0.051 to 0.336. Lower-ranked intention findings therefore warrant particular caution. Native CatBoost SHAP reconstructed burnout predictions with maximum error 1.42 × 10⁻¹⁴ and showed similar dominant measurement groups (Figure 2).

![Native CatBoost burnout feature contributions](figures/burnout__full__catboost__shap.png)

**Figure 2.** Mean absolute native SHAP contributions on the source burnout-score scale for 1,000 held-out records. Magnitude is not direction or causation. SHAP attribution and permutation loss measure different quantities, so their ordering need not coincide.

### 4.5 Factor interactions

For burnout, CatBoost's requested contrasts were +0.001921 for hours/sleep, −0.001613 for deadline pressure/support, and −0.001270 for hours/autonomy, in burnout-score units. EBM's contrasts for these specific pairs were effectively zero despite five other learned interaction terms. Its learned pairs involved stress with deadlines, work-life balance, and meetings, plus hours/PHQ-9 and meetings/deadlines. EBM five-interaction CV MAE was 0.689482 versus 0.693821 for its additive configuration, a small predictive difference.

The intention EBM selected its additive configuration: CV AP 0.476847 versus 0.476729 with five interactions. Preferred logistic contrasts were zero to floating-point precision, consistent with its additive log-odds form. CatBoost intention contrasts were approximately zero, −0.003056, and +0.008132 for the three pairs; nonzero findings were not consistently reproduced across folds. These results provide little basis for a strong buffering claim. Observed joint-bin means remain descriptive, separately exported associations.

![Requested factor interaction contrasts](figures/requested_pair_model_interactions.png)

**Figure 3.** Four-point contrasts at training lower/upper quartiles for full and supplementary models. Burnout panels use score units; intention panels use base-model log-odds. Small or zero contrasts are reported rather than replaced with presumed protective interactions. They do not establish causal moderation.

### 4.6 Potentially protective conditions

Seven of eight predeclared candidates passed the exploratory rule in burnout CatBoost. Six passed in burnout EBM; satisfaction failed its joint-fold check there. In preferred logistic intention, only satisfaction passed. Sleep passed intention CatBoost/EBM but had negative permutation importance in logistic; social support passed only EBM with a very small AP contribution (0.000011). Evidence therefore differed by both outcome and model.

**Table 6. Protective screening in the training-CV-preferred models.** Passing means an exploratory model association, not demonstrated protection.

| Condition | Burnout CatBoost | Intention logistic |
| --- | --- | --- |
| Manager support | Pass | Contrary direction; negligible contribution |
| Autonomy | Pass | Contrary direction; negative importance |
| Social support | Pass | Contrary direction; negative importance |
| Sleep | Pass | Negative importance |
| Vacation days | Pass | Contrary direction; negative importance |
| Exercise | Pass | Contrary direction; negative importance |
| Job satisfaction | Pass, very weak importance | Pass |
| Work-life balance | Contrary direction | Joint-fold inconsistency |

Burnout satisfaction importance was only 0.000083 MAE and its profile difference −0.0164 score points. Its passing label should not be interpreted as practically large. Work-life balance was not confirmed as protective under the prespecified direction hypothesis. The full candidate table retains contrary, unstable, and insufficient findings, including all workplace-only fits without their own fold evidence.

### 4.7 Preventive recommendations

All four action categories received **mixed_model_evidence_requires_review**. None qualified as universally supported or a validated intervention. The matrix links supportive observations to contradictory findings and external guidance [9]; it proposes a human review agenda rather than an effectiveness ranking.

**Table 7. Preventive proposals requiring review.** Every category contains both supportive and conflicting model findings.

| Review category | Action proposal | Principal evidence limitation |
| --- | --- | --- |
| Workload/deadlines | Review staffing, tasks, priorities, and deadlines | Hours supported burnout patterns, but deadline direction and intention findings conflicted |
| Recovery/work-life balance | Review schedules, breaks, leave, and after-hours expectations | Sleep/leave supported burnout; balance and intention patterns conflicted |
| Manager support | Review training, communication, role clarity, and support opportunities | Burnout associations supported review; intention evidence conflicted |
| Autonomy/satisfaction | Review participation, role design, and development | Satisfaction supported intention; autonomy differed between outcomes |

Feasibility, cost, employee relevance, and action effectiveness remain unverified. No training label permits an estimate of how much any proposed action would improve an employee outcome.

### 4.8 Subgroups and tenure sensitivity

All three work-mode groups met reporting criteria: Hybrid n = 7,981, On-site n = 5,111, and Remote n = 6,908. CatBoost burnout MAE ranged from 0.6782 (Remote) to 0.6899 (Hybrid). Logistic intention AP ranged from 0.4550 (Remote) to 0.4983 (On-site). AP depends on group prevalence, so these descriptive differences are not causal effects of work mode or a complete fairness assessment.

Tenure sensitivity used the same 16,451 clean test records for each original/cleaned pair. Cleaning changed CatBoost MAE by +0.000643 (95% CI −0.000557 to +0.001840) and logistic AP by −0.000172 (−0.001047 to +0.000697). These intervals include zero; the main predictive conclusions were similar under this particular exclusion.

Full [model metrics](../../../data/research-runs/novelty-full/analysis/model_metrics.csv), [bootstrap intervals](../../../data/research-runs/novelty-full/analysis/metric_intervals.csv), [paired ablations](../../../data/research-runs/novelty-full/analysis/burnout_information_ablation.csv), [factor evidence](../../../data/research-runs/novelty-full/analysis/factor_evidence.csv), [fold stability](../../../data/research-runs/novelty-full/analysis/explanation_stability.csv), [interaction contrasts](../../../data/research-runs/novelty-full/analysis/requested_pair_model_interactions.csv), [protective candidates](../../../data/research-runs/novelty-full/analysis/protective_factor_shortlist.csv), [recommendation matrix](../../../data/research-runs/novelty-full/analysis/preventive_recommendations.csv), [subgroup audits](../../../data/research-runs/novelty-full/analysis/subgroup_audits.csv), and [tenure sensitivity](../../../data/research-runs/novelty-full/analysis/tenure_sensitivity.csv) are available as supplements.

### 4.9 Manager support and job satisfaction follow-up

Including manager support reduced mean absolute error for burnout by about 0.003 points in both model families. Higher manager-support scores also corresponded to lower modeled burnout across the profile grid. For intention to leave, AP gains were near zero and both intervals included zero. The linear profile for intention was nearly flat, and the CatBoost profile was nonlinear.

Including job satisfaction improved intention AP in both families with burnout retained. AP increased from 0.4635 to 0.4821 in logistic regression and from 0.4612 to 0.4806 in CatBoost. Higher job satisfaction corresponded to lower modeled intention in both families.

**Table 8. Exploratory comparisons on the same 20,000 test records.** A negative MAE difference denotes lower error. A positive AP difference denotes better ranking of intention to leave.

| Factor | Outcome | Model | Metric | With factor | Without factor | Difference | Paired 95% interval |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| Manager support | Burnout | CatBoost | MAE | 0.683976 | 0.687151 | −0.003176 | −0.004651 to −0.001776 |
| Manager support | Burnout | EBM | MAE | 0.686825 | 0.689737 | −0.002912 | −0.004248 to −0.001569 |
| Manager support | Intention | Logistic regression | AP | 0.482112 | 0.482110 | +0.000003 | −0.000039 to +0.000051 |
| Manager support | Intention | CatBoost | AP | 0.480564 | 0.479427 | +0.001138 | −0.000697 to +0.002862 |
| Job satisfaction | Intention | Logistic regression | AP | 0.482112 | 0.463539 | +0.018573 | +0.012895 to +0.023480 |
| Job satisfaction | Intention | CatBoost | AP | 0.480564 | 0.461155 | +0.019409 | +0.013369 to +0.024805 |

![Paired estimates and uncertainty for the manager support and job satisfaction comparisons](figures/factor_followup.png)

**Figure 4.** Changes from adding each factor to an otherwise comparable model. Points represent paired test-set differences. Horizontal lines show 95% bootstrap intervals and the vertical reference marks zero. For burnout, lower mean absolute error (MAE) is better. For intention to leave, higher average precision (AP) is better. Panels B and C share an AP axis. Panel A uses burnout-score units.

Values are rounded independently. The [follow-up report](../../../data/research-runs/novelty-full/factor-extension/RESULTS.md), [metric intervals](../../../data/research-runs/novelty-full/factor-extension/factor_intervals.csv), and [factor profiles](../../../data/research-runs/novelty-full/factor-extension/factor_profiles.csv) give the full results.

## 5 Discussion

The framework connected all five research components, but their findings differed in strength. Burnout was highly predictable within the benchmark, while intention discrimination was moderate and the linear baseline remained competitive. Strong symptom contributions and the weaker 22-feature results suggest that overlapping measured distress accounts for part of the burnout performance. This does not establish future burnout prediction or independent workplace causes.

Burnout supplied additional intention information, yet a large permutation contribution coexisted with a modest paired AP gain. Correlated predictors and the different questions asked by attribution and ablation help explain why importance is not the benefit of collecting or changing a factor. The unresolved F1 difference also shows why predictive gains should be assessed across probability and decision metrics.

Protective evidence was outcome-specific. Support, autonomy, recovery, and social conditions supported several burnout associations, while satisfaction was the only candidate passing the preferred intention model's rule. Contrary balance/deadline patterns warrant checking score orientation, construct overlap, and the unknown generator before substantive interpretation. Small requested interactions and unstable lower intention ranks further limit strong managerial conclusions.

The follow-up sharpened the distinction between the two outcomes. The small error reduction from manager support suggests limited additional burnout information given the other recorded inputs. The intention comparisons provide little evidence of additional value for manager support. Job satisfaction contributed information about intention even when burnout was already available. These patterns identify questions for validation in independent employee samples and provide no estimate of the effect of changing support or satisfaction.

The resulting preventive proposals follow the source study's extension toward support, while preserving uncertainty. WHO guidance provides a rationale for reviewing organizational demands and manager support [9]; the benchmark cannot select an effective local intervention. A practical next stage requires employee and HR review of relevance, acceptability, resources, and unintended effects, followed by appropriately measured longitudinal or comparison-based evaluation. No stakeholder usability or intervention benefit was measured here.

## 6 Limitations and conclusion

Synthetic provenance and the unverified generator limit real-world inference. Cross-sectional data lack temporal order and action outcomes. Symptom overlap and help-seeking responses may shape prediction without representing independent mechanisms. Marginal profiles can create unsupported combinations, and quartile contrasts summarize selected model behavior rather than all interactions. The exploratory protective rule has no validated practical-effect threshold; small positive importance can pass it. Fold checks use subsamples, and bootstrap intervals condition on fitted models. The manager-support and satisfaction follow-up reused the test partition after the initial findings informed factor selection. It therefore requires independent confirmation. The source burnout scale is not independently established here as a validated instrument, intention is not departure, and demographic exclusion does not guarantee fairness.

This study implemented an explainable framework connecting individual factors, relationships, interactions, potentially protective conditions, and preventive recommendations. Job satisfaction improved prediction of intention to leave beyond burnout in two model families, while manager support contributed a small improvement for burnout. The resulting workplace proposals carry mixed evidence. Validating prevention requires real-world measurement, employee participation, and observed outcomes after an appropriate evaluation design.

## 7 Reproducibility and deployment

The research source includes the training and analysis code, a Colab notebook, pinned research dependencies, and dataset and partition checks. The saved benchmark verification checked 23 main and supplementary model bundles, 30 selected cross-validation bundles, and four SHAP additivity checks. The follow-up results use the same 20,000 held-out records. Research models were fitted offline. The demonstration delivers their saved estimates and factor profiles for preloaded samples. A separate saved HistGradientBoosting pipeline supports the existing individual prediction and data analysis features.

Workwell uses a React interface built by Vite and served by Nginx, with a separate FastAPI service. Docker Compose builds both images and connects them on an internal network. The browser connects to the frontend, and Nginx forwards API and resource requests to FastAPI. The research workspace compares model estimates and evidence. The application workspace uses aggregate sample-group results to present study-based support ideas. An optional server-side Groq integration drafts suggestions from an allowlisted summary of those results. Suggestions remain proposals for review, and the application checks establish software behavior only.

The native run on Windows loaded all 100,000 synthetic records, surfaced 29 research model variants, and returned a CatBoost intention estimate and a group of 240 preloaded records through the frontend proxy. The built-in recommendation path returned three study-based suggestions without a provider credential. The verification comprised 16 browser tests, 77 backend tests, and 52 research tests. Docker Compose configuration validation also passed locally using the standalone CLI. The workstation ran Windows 11 build 22000, which is below Docker Desktop’s supported Windows build.

The [Lab 13 branch](https://github.com/Syed-Saleh-Programmer/Mental-BurnOut-Prediction-in-Tech-Workers-ML-Project/tree/codex/lab-13) contains the deployment files and source. On the [verified GitHub Actions run](https://github.com/Syed-Saleh-Programmer/Mental-BurnOut-Prediction-in-Tech-Workers-ML-Project/actions/runs/47696852105), the Linux runner built both images, started both containers under Compose, and checked the frontend routes and requests through the Nginx proxy. The containers reported healthy and the sample API response matched the native run, including the 0.4098 CatBoost estimate. The [Lab 13 runbook](https://github.com/Syed-Saleh-Programmer/Mental-BurnOut-Prediction-in-Tech-Workers-ML-Project/blob/codex/lab-13/doc/LAB13.md) records the commands, dependencies, and verification evidence.

## References

1. Yelmi, Kusrini, & Gunawan, I. (2026). Analisis Komparatif Algoritma Tuned Random Forest dan Hist Gradient Boosting untuk Prediksi Niat Pindah Kerja Berdasarkan Indikator Beban Mental Karyawan. *JIIFKOM, 5*(2), 7–16. [https://doi.org/10.51901/jiifkom.v5i02.725](https://doi.org/10.51901/jiifkom.v5i02.725).
2. Jeong, H., Yang, S.-C., Park, S.-G., Hong, I., & Kim, H. D. (2025). Predicting the Risk of Burnout Syndrome Using Korean Occupational Stress Scale (KOSS): A Machine Learning Approach. *Safety and Health at Work, 16*(4), 462–469. [https://doi.org/10.1016/j.shaw.2025.08.006](https://doi.org/10.1016/j.shaw.2025.08.006).
3. Park, J., Feng, Y., & Jeong, S.-P. (2024). Developing an advanced prediction model for new employee turnover intention utilizing machine learning techniques. *Scientific Reports, 14*, 1221. [https://doi.org/10.1038/s41598-023-50593-4](https://doi.org/10.1038/s41598-023-50593-4).
4. Anand J, Kalai Lakshmi TR, R Bharathi, Sheshadri, P., Paulin, M. S., & Kumar, B. S. (2026). Assessing Employee Wellbeing and Retention Risk: An Integrated and Explainable Machine-Learning Decision-Support Framework Using Validated Psychometric Measures. *Journal of Computers, Mechanical and Management, 5*(5), 85–108. [https://doi.org/10.57159/jcmm.5.5.261321](https://doi.org/10.57159/jcmm.5.5.261321).
5. Prokhorenkova, L., Gusev, G., Vorobev, A., Dorogush, A. V., & Gulin, A. (2018). CatBoost: unbiased boosting with categorical features. *Advances in Neural Information Processing Systems, 31*. [Official paper](https://proceedings.neurips.cc/paper_files/paper/2018/hash/14491b756b3a51daac41c24863285549-Abstract.html).
6. Nori, H., Jenkins, S., Koch, P., & Caruana, R. (2019). InterpretML: A Unified Framework for Machine Learning Interpretability. *arXiv:1909.09223*. [https://doi.org/10.48550/arXiv.1909.09223](https://doi.org/10.48550/arXiv.1909.09223).
7. Lundberg, S. M., & Lee, S.-I. (2017). A Unified Approach to Interpreting Model Predictions. *Advances in Neural Information Processing Systems, 30*. [Official paper](https://proceedings.neurips.cc/paper_files/paper/2017/hash/8a20a8621978632d76c43dfd28b67767-Abstract.html).
8. Janzing, D., Minorics, L., & Bloebaum, P. (2020). Feature relevance quantification in explainable AI: A causal problem. *Proceedings of Machine Learning Research, 108*, 2907–2916. [Original paper](https://proceedings.mlr.press/v108/janzing20a.html).
9. World Health Organization. (2022). *WHO guidelines on mental health at work*. Geneva: WHO. ISBN 9789240053052. [Official guideline](https://www.who.int/publications-detail-redirect/9789240053052).
10. *Advanced Machine Learning Architectures for Cost-Sensitive Employee Turnover Prediction: A Comprehensive Analysis and Methodological Blueprint*. Supplied project report; publication metadata unverified. [Local report](../Broad%20Research%20for%20Improving%20Turnover%20Prediction%20Models.pdf).
