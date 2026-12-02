"""Reading of the report-only extra-seed check (ms/py/extra_seed_summary.py, LOG L23)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import extra_seed_summary as ess  # noqa: E402

DF1, DFA = 0.0092, 0.206


def row(seed, d_f1, d_fp):
    return {"seed": seed, "d_f1": d_f1, "d_fp24": d_fp, "wilcoxon_p": 0.3, "tolerated": -d_f1 <= DF1 and d_fp <= DFA,
            "marginal": False, "f1": 0.2, "fp_per_24h": 0.9}


def test_reading_thresholds():
    assert ess.reading(-0.0092, 0.206, DF1, DFA) == "not robust to the impairment seed"   # on the line counts as within
    assert ess.reading(-0.0093, 0.0, DF1, DFA) == "robust to the impairment seed"
    assert ess.reading(0.0, 0.207, DF1, DFA) == "robust to the impairment seed"
    assert ess.reading(0.01, -0.5, DF1, DFA) == "not robust to the impairment seed"       # improvements are within


def test_summary_mean_sd_and_count():
    s = ess.summarise_level([row(0, -0.0106, -0.05), row(1, -0.002, 0.01), row(2, -0.004, 0.03)], DF1, DFA)
    assert s["seeds"] == [0, 1, 2]
    assert s["mean_d_f1"] == pytest.approx(-0.0055333, abs=1e-6)
    assert s["sd_d_f1"] == pytest.approx(0.0045004, abs=1e-6)            # sample sd (n - 1)
    assert s["n_tolerated"] == 2
    assert s["reading"] == "not robust to the impairment seed"
