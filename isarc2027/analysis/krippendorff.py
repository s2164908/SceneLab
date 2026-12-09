"""Krippendorff's alpha for nominal data, computed exactly (fractions) from the coincidence matrix.

Written for WP10-expert-v1 §7.1 (nominal alpha on Yes / No with Can't tell as missing), but the
function takes any hashable category values.  Kept separate from `analysis.stats.krippendorff_alpha`
(Lane D's general-purpose float version) so that the WP10 numbers have their own, exactly tested
implementation and an explicit reason whenever alpha is undefined.

Method (Krippendorff, "Computing Krippendorff's Alpha-Reliability", 2011): for a raters x units
matrix with missing values, keep the units with at least two values (pairable units); unit u with
m_u values adds 1 / (m_u - 1) to the coincidence o_ck for every ordered pair of its values (c, k)
taken from two different raters.  With n_c = sum_k o_ck and n = sum_c n_c, nominal

    alpha = 1 - D_o / D_e,  D_o = sum_{c != k} o_ck / n,  D_e = sum_{c != k} n_c n_k / (n (n - 1)).

alpha is undefined (never reported as 0 or 1) when:
- there are no pairable values (n == 0): NOTE_NO_PAIRABLE;
- every definite value in the matrix is the same category: NOTE_NO_VARIANCE (the wording of
  WP10-expert-v1 §7.1, "undefined (no variance)");
- the definite values vary, but only across non-pairable units, so the pairable values are all one
  category and D_e == 0: NOTE_NO_EXPECTED_DISAGREEMENT.
"""

from collections import Counter
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from fractions import Fraction

NOTE_NO_VARIANCE = "undefined (no variance)"
NOTE_NO_EXPECTED_DISAGREEMENT = "undefined (expected disagreement 0)"
NOTE_NO_PAIRABLE = "undefined (no pairable values)"


@dataclass(frozen=True)
class Alpha:
    """`value` is None exactly when `note` says why alpha is undefined."""

    value: float | None
    note: str | None
    exact: Fraction | None
    n_pairable_values: int
    n_pairable_units: int

    def as_json(self) -> dict:
        return {
            "alpha": self.value,
            "note": self.note,
            "n_pairable_values": self.n_pairable_values,
            "n_pairable_units": self.n_pairable_units,
        }


def coincidences(data: Sequence[Sequence[Hashable | None]]) -> dict[tuple[Hashable, Hashable], Fraction]:
    """The coincidence matrix o_ck (ordered pairs) of a raters x units matrix; None is missing."""
    if not data:
        raise ValueError("no raters")
    units = len(data[0])
    if any(len(row) != units for row in data):
        raise ValueError("every rater row must cover the same units")
    out: dict[tuple[Hashable, Hashable], Fraction] = {}
    for u in range(units):
        values = [row[u] for row in data if row[u] is not None]
        m = len(values)
        if m < 2:
            continue
        weight = Fraction(1, m - 1)
        for i, a in enumerate(values):
            for j, b in enumerate(values):
                if i != j:
                    out[(a, b)] = out.get((a, b), Fraction(0)) + weight
    return out


def nominal_alpha(data: Sequence[Sequence[Hashable | None]]) -> Alpha:
    """Nominal Krippendorff's alpha of a raters x units matrix (rows = raters, None = missing)."""
    o = coincidences(data)
    definite = {v for row in data for v in row if v is not None}
    n_units = sum(
        1 for u in range(len(data[0])) if sum(row[u] is not None for row in data) >= 2
    )
    marginal: Counter = Counter()
    for (c, _k), w in o.items():
        marginal[c] += w
    n = sum(marginal.values(), Fraction(0))
    n_values = int(n)  # each pairable value contributes exactly 1 to n
    if n == 0:
        note = NOTE_NO_VARIANCE if len(definite) == 1 else NOTE_NO_PAIRABLE
        return Alpha(None, note, None, 0, 0)
    if len(definite) < 2:
        return Alpha(None, NOTE_NO_VARIANCE, None, n_values, n_units)
    observed = sum((w for (c, k), w in o.items() if c != k), Fraction(0)) / n
    expected = sum(
        (marginal[c] * marginal[k] for c in marginal for k in marginal if c != k), Fraction(0)
    ) / (n * (n - 1))
    if expected == 0:
        return Alpha(None, NOTE_NO_EXPECTED_DISAGREEMENT, None, n_values, n_units)
    exact = 1 - observed / expected
    return Alpha(float(exact), None, exact, n_values, n_units)
