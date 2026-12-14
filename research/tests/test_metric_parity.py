"""The CPU bootstrap optimization must preserve reference metric definitions."""
import warnings

import numpy as np
import pytest
from sklearn.metrics import (average_precision_score, balanced_accuracy_score,
                             brier_score_loss, f1_score, log_loss,
                             precision_score, recall_score, roc_auc_score)

from research.analysis import metric_values


@pytest.mark.parametrize("threshold", [.1, .5, .9])
@pytest.mark.parametrize("case", ["random", "ties", "zero_probabilities", "one_class", "all_negative"])
def test_fast_classification_metrics_match_sklearn(threshold, case):
    rng = np.random.default_rng(42)
    y = rng.integers(0, 2, 600)
    probability = rng.uniform(0, 1, 600)
    if case == "ties":
        probability = np.round(probability, 1)
    elif case == "zero_probabilities":
        probability[:300], probability[300:] = 0., 1.
    elif case == "one_class":
        y[:] = 1
    elif case == "all_negative":
        y[:], probability[:] = 0, 0
    label = probability >= threshold
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        actual = metric_values(y, probability, "intention", threshold)
        reference = {
            "average_precision": average_precision_score(y, probability),
            "brier": brier_score_loss(y, probability),
            "log_loss": log_loss(y, np.clip(probability, 1e-12, 1 - 1e-12), labels=[0, 1]),
            "f1": f1_score(y, label, zero_division=0),
            "precision": precision_score(y, label, zero_division=0),
            "recall": recall_score(y, label, zero_division=0),
            "balanced_accuracy": balanced_accuracy_score(y, label),
        }
        if len(np.unique(y)) == 2:
            reference["roc_auc"] = roc_auc_score(y, probability)
    assert actual.keys() == reference.keys()
    for metric in reference:
        assert actual[metric] == pytest.approx(reference[metric], abs=1e-12, rel=1e-12), metric


@pytest.mark.parametrize("probability", [[.2, 1.1], [.2, np.nan]])
def test_invalid_probability_inputs_are_not_silently_clipped(probability):
    with pytest.raises(ValueError, match="finite probabilities"):
        metric_values(np.array([0, 1]), np.asarray(probability), "intention")
