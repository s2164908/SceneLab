"""OC4, Study 2's MAST codes (04 §7; 06 §12: "Study 2 reports the same codes as OC4"; the codebook,
``docs/stage3/fm_mast_codebook.md``).  Deterministic: reads the run records and, for the coded part, the coders' and
the annotator's unblinded forms.  The two parts are reported side by side, the proxies as the primary evidence and the
codes beside them, never one in place of the other (codebook §6).

**The deterministic MAST proxies** (06 §12, metric M4), on every run:

- **MAST-1.2** (disobey role specification): an out-of-prefix write attempt the RoleWriteMap denied, i.e. a
  construction step whose codes include ``ACCESS_DENIED`` and a patch rejection with that code.
- **MAST-1.3** (step repetition): a denied repeat, i.e. a patch rejection, or a construction step, with code ``REPEAT``.
- **MAST-2.6** (reasoning-action mismatch): a child whose declared events differ from the DiffEngine's
  (``secondary.conformance``'s rule), over the children that declare theirs.
- **MAST-2.5** (ignored other agent's input): an ignored invalidation event followed by a regression.  A child is
  counted when a role its construction unit sent an invalidation event to acknowledged it with no change (a ``notify``
  step with outcome ``ack``) and the child fails a hard gate its parent passed, in a domain its patch did not touch
  (an OC2 miss).  Units map to candidates by spec hash, as in OC2; a hash that a unit with an ignored event and one
  without both produced cannot be placed and is counted ``ambiguous``.  Only Hy sends events (Hy-inv logs them), so
  elsewhere the proxy cannot occur by construction.

A proxy that cannot occur by construction in an organisation is ``n/a (structural)``, never 0 (the manager, 25 Oct):
only MAST-2.5 outside Hy.  MAST-1.2 can occur in every organisation, SC included (its writes meet the immutable fields
and the re-zoning guard; the dev runs show denials in SC).  A proxy a run cannot compute (MAST-2.6 when no child declares
its events, MAST-2.5 without construction steps) is ``not_run``.

Per run, each proxy's count; per organisation x N, the runs with at least one (k/n, Wilson) and the mean per run, and
the runs with any proxy, over the proxies computed there (a structural n/a or a not-run proxy is left out, and named).

**The coded MAST codes** (06 §12; the form's ``primary_mast`` and ``secondary_mast``): per source (the annotator, RB,
RC), per organisation x N and code, the runs with the code as primary and as any code, over all started runs (06 §12's
denominator: a run the source did not code counts in it), with the rate among non-DVC runs beside it.  ``none`` and
``no-analogue`` are counted like codes.  Cohen's kappa on ``primary_mast`` for every pair of sources, over the runs both
coded.  While the coders are agents, every number from them is agent-rated (DEC-31).

**Applicability.** Study 2 has no single-context cell: every organisation runs its construction roles, critic and
ranker as separate contexts, so every MAST code applies to every organisation (design judgment; the codebook sets
MAST-2.1, 2.2, 2.4 and 2.5 to not applicable only for S* and S*-struct).
"""

from __future__ import annotations

import itertools
import statistics
from collections.abc import Mapping, Sequence
from typing import Any, Final

from scenelab.contracts.v2.diffengine import diff
from scenelab.contracts.v2.errors import V2ErrorCode
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.eval.rater_stats import cohen_kappa
from scenelab.eval_v2.run_metrics import oc2
from scenelab.eval_v2.stats import wilson
from scenelab.runs_v2.record import RunRecordV2

MAST_CODES: Final = (
    "MAST-1.1", "MAST-1.2", "MAST-1.3", "MAST-1.4", "MAST-1.5",
    "MAST-2.1", "MAST-2.2", "MAST-2.3", "MAST-2.4", "MAST-2.5", "MAST-2.6",
    "MAST-3.1", "MAST-3.2", "MAST-3.3",
)  # fmt: skip
NO_CODE: Final = ("none", "no-analogue")
PROXIES: Final = ("MAST-1.2", "MAST-1.3", "MAST-2.6", "MAST-2.5")
NOTIFYING: Final = frozenset({"Q2-Hy"})
NO_EVENTS: Final = "no invalidation events are sent (only Hy notifies; Hy-inv logs them)"
STRUCTURAL: Final = "n/a (structural)"
NO_DECLARED: Final = "no child declares its events"
NO_CONSTRUCTION: Final = "the record carries no construction steps"
AGENT_RATED: Final = "agent-rated (DEC-31) while the coders are agents"


# --- the deterministic proxies, per run --------------------------------------------------------------
def _codes(step: Mapping[str, Any]) -> list[str]:
    return [str(c) for c in step.get("codes") or ()]


def _ignored_specs(construction: Sequence[Mapping[str, Any]]) -> tuple[set[str], set[str]]:
    """Spec hashes of the proposals whose unit ignored an invalidation event, and the hashes a unit that ignored one and
    a unit that did not both produced."""
    units = {
        s["unit"] for s in construction if s.get("stage") == "notify" and s.get("outcome") == "ack"
    }
    results = [
        (str(s["spec_sha256"]), s.get("unit") in units)
        for s in construction
        if s.get("stage") == "result" and s.get("spec_sha256")
    ]
    ignored = {h for h, x in results if x}
    return ignored, ignored & {h for h, x in results if not x}


def _mismatches(record: RunRecordV2) -> tuple[int, int]:
    """(children whose declared events differ from the computed ones, children that declare)."""
    by_id = {c.candidate_id: c for c in record.candidates}
    stated = mismatched = 0
    for c in record.candidates:
        parent = by_id.get(c.parent_id) if c.parent_id is not None else None
        if parent is None or c.declared_events is None:
            continue
        found = diff(
            SceneSpec.model_validate(record.specs[parent.spec_sha256]),
            SceneSpec.model_validate(record.specs[c.spec_sha256]),
        ).events
        stated += 1
        mismatched += {e.value for e in found} != set(c.declared_events)
    return mismatched, stated


def proxies(record: RunRecordV2) -> dict[str, Any]:
    """One run's MAST proxy counts (a proxy that cannot be computed on this run says why)."""
    steps = record.construction
    rejected = [x.code for x in record.rejections]
    out: dict[str, Any] = {
        "MAST-1.2": sum("ACCESS_DENIED" in _codes(s) for s in steps)
        + rejected.count(V2ErrorCode.ACCESS_DENIED),
        "MAST-1.3": sum("REPEAT" in _codes(s) for s in steps) + rejected.count(V2ErrorCode.REPEAT),
    }
    mismatched, stated = _mismatches(record)
    out["MAST-2.6"] = mismatched if stated else {"not_run": NO_DECLARED}
    if record.cell not in NOTIFYING:
        out["MAST-2.5"] = {STRUCTURAL: NO_EVENTS}
    elif not steps:
        out["MAST-2.5"] = {"not_run": NO_CONSTRUCTION}
    else:
        ignored, ambiguous = _ignored_specs(steps)
        spec_of = {str(c.candidate_id): c.spec_sha256 for c in record.candidates}
        missed = {cid for cid, _ in oc2(record).missed_gates}
        hits = sum(spec_of[c] in ignored - ambiguous for c in missed)
        out["MAST-2.5"] = hits
        out["MAST-2.5 ambiguous"] = sum(spec_of[c] in ambiguous for c in missed)
    return out


def proxies_pooled(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Per proxy over the runs' ``proxies`` rows: the runs with at least one and the mean count per run, over the runs
    where it is computed; a structural n/a stays one, and a proxy computed on no run says why.  ``any_proxy``: the runs
    with at least one hit among the proxies computed on them."""
    out: dict[str, Any] = {}
    for code in PROXIES:
        counts = [r[code] for r in rows if isinstance(r.get(code), int)]
        structural = sorted(
            {
                r[code][STRUCTURAL]
                for r in rows
                if isinstance(r.get(code), dict) and STRUCTURAL in r[code]
            }
        )
        if structural and not counts:
            out[code] = {STRUCTURAL: structural[0] if len(structural) == 1 else structural}
            continue
        if not counts:
            reasons = sorted(
                {next(iter(r[code].values())) for r in rows if isinstance(r.get(code), dict)}
            )
            out[code] = {"not_computed": reasons or ["no run"]}
            continue
        k, n = sum(c > 0 for c in counts), len(counts)
        out[code] = {
            "runs_with_one": {"k": k, "n": n, "rate": k / n, "wilson95": list(wilson(k, n))},
            "mean_per_run": statistics.fmean(counts),
        }
        if code == "MAST-2.5":
            out[code]["ambiguous"] = sum(int(r.get("MAST-2.5 ambiguous", 0)) for r in rows)
    computed = [[r[c] for c in PROXIES if isinstance(r.get(c), int)] for r in rows]
    k = sum(any(c > 0 for c in cs) for cs in computed)
    out["any_proxy"] = {
        "runs_with_one": {"k": k, "n": len(rows), "rate": k / len(rows) if rows else None},
        "left_out": sorted({c for r in rows for c in PROXIES if not isinstance(r.get(c), int)}),
    }
    return out


# --- the coded MAST codes ------------------------------------------------------------------------------
def _code(value: str, where: str) -> str:
    code = value.strip()
    if code not in MAST_CODES and code not in NO_CODE:
        raise ValueError(f"{where}: {code!r} is not a MAST code, none or no-analogue")
    return code


def read_codes(
    rows: Sequence[Mapping[str, str]], source: str, run_ids: set[str]
) -> dict[str, tuple[str, frozenset[str]]]:
    """A source's unblinded form rows (``rater_package.unblind``: the run id in ``key``) as run id -> (primary, every
    code).  A run outside Study 2's records, a run coded twice, an empty or unknown code is refused."""
    out: dict[str, tuple[str, frozenset[str]]] = {}
    for row in rows:
        run = str(row["key"])
        where = f"{source}, run {run}"
        if run not in run_ids:
            raise ValueError(f"{where}: not a Study 2 run in these records")
        if run in out:
            raise ValueError(f"{where}: coded twice")
        primary = _code(row["primary_mast"], where)
        secondary = {
            _code(c, where) for c in (row.get("secondary_mast") or "").split(";") if c.strip()
        }
        out[run] = (primary, frozenset({primary} | secondary))
    return out


def coded(
    runs: Sequence[tuple[str, str, bool]],
    codes: Mapping[str, Mapping[str, tuple[str, frozenset[str]]]],
) -> dict[str, Any]:
    """``runs``: (run id, group label, DVC-valid) for every started run; ``codes``: source -> ``read_codes``' output.
    Per source and group, each code's runs as primary and as any code, over all started runs and among non-DVC runs."""
    groups: dict[str, list[tuple[str, bool]]] = {}
    for run, group, valid in runs:
        groups.setdefault(group, []).append((run, valid))
    out: dict[str, Any] = {"label": AGENT_RATED, "by_source": {}}
    for source, mine in sorted(codes.items()):
        per_group: dict[str, Any] = {}
        for group, members in groups.items():
            failed = [r for r, valid in members if not valid]
            row: dict[str, Any] = {
                "started": len(members),
                "non_dvc": len(failed),
                "coded": sum(r in mine for r, _ in members),
            }
            for code in (*MAST_CODES, *NO_CODE):
                primary = sum(r in mine and mine[r][0] == code for r, _ in members)
                any_ = sum(r in mine and code in mine[r][1] for r, _ in members)
                if not (primary or any_):
                    continue
                among = sum(r in mine and mine[r][0] == code for r in failed)
                row[code] = {
                    "primary": {"k": primary, "n": len(members), "rate": primary / len(members)},
                    "any": {"k": any_, "n": len(members), "rate": any_ / len(members)},
                    "primary_among_non_dvc": {
                        "k": among,
                        "n": len(failed),
                        "rate": among / len(failed) if failed else None,
                    },
                }
            per_group[group] = row
        out["by_source"][source] = per_group
    kappas: dict[str, Any] = {}
    for a, b in itertools.combinations(sorted(codes), 2):
        both = sorted(set(codes[a]) & set(codes[b]))
        kappas[f"{a} vs {b}"] = {
            "runs": len(both),
            "kappa_primary_mast": cohen_kappa(
                [codes[a][r][0] for r in both], [codes[b][r][0] for r in both]
            )
            if both
            else None,
        }
    out["agreement"] = kappas
    return out
