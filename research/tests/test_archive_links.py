"""Included manuscript figures remain usable in the standalone model archive."""
from research.package_run import _rebase_result_links


def test_manuscript_result_links_move_to_archived_experiment(tmp_path):
    run = tmp_path / "data/research-runs/novelty-full"
    manuscript = tmp_path / "doc/research/novelty/MANUSCRIPT_DRAFT.md"
    text = '![Figure](../../../data/research-runs/novelty-full/analysis/chart.png)\n[Source](https://example.org/paper)'
    result = _rebase_result_links(text, manuscript,
                                  "doc/research/novelty/MANUSCRIPT_DRAFT.md", run)
    assert "![Figure](../../../experiment/analysis/chart.png)" in result
    assert "[Source](https://example.org/paper)" in result


def test_root_links_keep_fragments_and_unrelated_sources(tmp_path):
    run = tmp_path / "data/research-runs/novelty-full"
    source = tmp_path / "Research Novelty.md"
    text = '[Results](data/research-runs/novelty-full/analysis/RESULTS.md#individual-factors)\n[Data](data/datasets/source.csv)'
    result = _rebase_result_links(text, source, "Research Novelty.md", run)
    assert "[Results](experiment/analysis/RESULTS.md#individual-factors)" in result
    assert "[Data](data/datasets/source.csv)" in result
