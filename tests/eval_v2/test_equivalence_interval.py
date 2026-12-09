"""Gap 7: Tango's score interval beside Newcombe's (``eval_v2.stats.tango``, unused until the operator decides), its
cross-check against published values and an independent implementation (``scripts/tango_crosscheck.py``), and the
study's anchor numbers (``scripts/equivalence_interval_study.py``)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

from scenelab.eval_v2.stats import Z95, Paired, newcombe, tango

Z90 = 1.6448536269514722
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "equivalence_interval_study.py"
CROSSCHECK = SCRIPT.with_name("tango_crosscheck.py")

# Published 95% intervals, printed to 4 dp.  AHR: Fagerland, Lydersen and Laake's (2014) airway hyper-responsiveness
# table, as the ratesci vignette "4: Paired contrasts" prints it.  CAVO: the Cavo et al. (2012) table of the same
# authors' book, with two edge tables, as the contingencytables package's tests/testthat/test-ch8.R expects them (the
# test names the data, not its counts: these give its estimate, -0.0621, and four methods' printed intervals).
AHR, CAVO = Paired(1, 1, 7, 12), Paired(59, 6, 16, 80)
PRINTED = 5e-5


def _script(path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return module


def test_tango_is_symmetric_contains_the_estimate_and_never_collapses() -> None:
    lo, hi = tango(Paired(20, 6, 2, 20))
    assert lo < (6 - 2) / 48 < hi
    assert tango(Paired(20, 2, 6, 20)) == pytest.approx((-hi, -lo))
    # every block concordant: theta = z^2 / (n + z^2) on each side, never zero width (Newcombe's is [0, 0])
    edge = Z90**2 / (48 + Z90**2)
    assert tango(Paired(24, 0, 0, 24), Z90) == pytest.approx((-edge, edge), abs=1e-9)
    assert newcombe(Paired(24, 0, 0, 24), Z90) == (0.0, 0.0)
    # it reads the discordant counts and n only, not how the concordant blocks split
    assert tango(Paired(40, 5, 1, 2)) == tango(Paired(2, 5, 1, 40))
    assert tango(Paired(0, 0, 0, 0)) == (-1.0, 1.0) and tango(Paired(0, 10, 0, 0), Z95)[1] == 1.0


def test_tango_reproduces_the_published_intervals() -> None:
    assert tango(AHR, Z95) == pytest.approx(
        (-0.5172, -0.0260), abs=PRINTED
    )  # ratesci's "AS(Tango)"
    assert tango(CAVO, Z95) == pytest.approx((-0.1240, -0.0054), abs=PRINTED)
    assert tango(Paired(0, 3, 0, 0), Z95) == pytest.approx((-0.1230, 1.0), abs=PRINTED)
    assert tango(Paired(0, 0, 3, 0), Z95) == pytest.approx((-1.0, 0.1230), abs=PRINTED)


def test_an_independent_implementation_agrees_with_tango_on_every_small_table() -> None:
    # the full check, every table of n <= 56 at 90% and 95%, is the script's own run, recorded in the proposal
    check = _script(CROSSCHECK)
    assert check.main(["--max-n", "6"]) == 0
    assert check.main(["--max-n", "6", "--z", str(Z95)]) == 0


def test_the_other_intervals_against_published_values_stats_newcombe_omits_newcombes_phi_correction() -> (
    None
):
    study = _script(SCRIPT)
    assert study.agresti_min(1, 7, 21, Z95) == pytest.approx((-0.4932, -0.0285), abs=PRINTED)
    assert study.agresti_min(6, 16, 161, Z95) == pytest.approx((-0.1182, -0.0045), abs=PRINTED)
    # Newcombe's method 10 as published (ratesci's "MOVER-NW", contingencytables' square-and-add)
    assert study.newcombe_published(AHR, Z95) == pytest.approx((-0.5069, -0.0256), abs=PRINTED)
    assert study.newcombe_published(CAVO, Z95) == pytest.approx((-0.1186, -0.0046), abs=PRINTED)
    assert study.newcombe_published(Paired(1, 0, 0, 1), Z95) == pytest.approx(
        (-0.5734, 0.5734), abs=PRINTED
    )
    # stats.newcombe, the plan's arithmetic, uses phi uncorrected: ratesci's "MOVER-W" row, not the published values
    assert newcombe(AHR, Z95) == pytest.approx((-0.5017, -0.0361), abs=PRINTED)
    assert newcombe(CAVO, Z95) == pytest.approx((-0.1174, -0.0059), abs=PRINTED)
    assert newcombe(Paired(1, 0, 0, 1), Z95) == pytest.approx((0.0, 0.0), abs=1e-6)


def test_the_study_reproduces_06s_table_and_the_reviews_finding() -> None:
    study = _script(SCRIPT)
    # 06 §6.2: Newcombe's chance of equivalence at Delta = 0, n = 24 and 10/20/30% discordance: 0.48 / 0.15 / 0.03
    assert [
        round(study.scenario(24, d / 2, d / 2, 0.5, ())["equivalence"]["newcombe10"], 2)
        for d in (0.1, 0.2, 0.3)
    ] == [0.48, 0.15, 0.03]
    # the pre-merge review: about 13% false equivalence at a true 15-point difference, no reverse discordance, n = 48
    one_way = study.scenario(48, 0.15, 0.0, 0.5, ())["equivalence"]
    assert one_way["newcombe10"] == pytest.approx(0.134, abs=0.001)
    assert one_way["tango"] == pytest.approx(0.057, abs=0.001)
