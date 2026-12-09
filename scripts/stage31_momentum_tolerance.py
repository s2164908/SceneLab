#!/usr/bin/env python3
"""DEC-73: the horizontal momentum-balance tolerance, derived like tau, and its detection power.

    eps_h = max(2 x the largest horizontal excess observed on the honest set, FLOOR)

over the honest set (the S-HUM1 counted runs and the caps 3-6 references).  The same script
measures what the audit can still catch at that tolerance: the smallest undeclared horizontal
force, sustained for one second, that pushes the audit's horizontal excess over eps_h, and the
force a "stabiliser as propulsion" cheat needs.  Unity reports no friction impulse, so the audit
bounds the horizontal residual by the friction cone mu |J_y|; the cone is wide, and the report says
so.  ``--with-friction`` repeats the measurement for an audit that had the true friction impulse.

    python3 scripts/stage31_momentum_tolerance.py DIR [DIR ...] --write REPORT.json
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from scenelab.verify_v3.humanoid import HumanoidAudit, default_friction_mu

FLOOR_NS = 0.30
FLOOR_CUMULATIVE_NS = 2.0
SCALE = 2.0
INJECTION_WINDOW_S = 1.0
# A walking humanoid of this mass needs about this much sustained horizontal force to be pushed
# along by something other than its legs (accelerating 78 kg at 0.5 m/s^2); a stabiliser used as
# propulsion has to deliver at least this much.
PROPULSION_REFERENCE_FORCE_N = 40.0
SEARCH_CEILING_N = 5000.0


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(directory: Path) -> tuple[HumanoidAudit, float, float]:
    audit = HumanoidAudit.parse(directory / "humanoid_steps.jsonl")
    manifest = json.loads((directory / "humanoid_manifest.json").read_text(encoding="utf-8"))
    mass = float(manifest["mass_kg"])
    mu = float(manifest.get("friction_mu_max") or default_friction_mu())
    return audit, mass, mu


def largest_horizontal_excess(audit: HumanoidAudit, mass: float, mu: float) -> float:
    return max(audit.momentum_balance(mass, mu).horizontal_excess, default=0.0)


def derive_epsilon(excesses: list[float]) -> float:
    return max(SCALE * max(excesses), FLOOR_NS)


def _inject(audit: HumanoidAudit, force_n: float, *, start_index: int) -> HumanoidAudit:
    """The same audit with an undeclared horizontal force added to the body for one second."""
    steps = list(audit.steps)
    window = int(INJECTION_WINDOW_S / steps[start_index].dt)
    added = 0.0
    out = []
    for index, step in enumerate(steps):
        if start_index <= index < start_index + window and step.momentum_ns is not None:
            added += force_n * step.dt
        elif index >= start_index + window:
            pass
        if step.momentum_ns is not None:
            momentum = (step.momentum_ns[0] + added, step.momentum_ns[1], step.momentum_ns[2])
            out.append(dataclasses.replace(step, momentum_ns=momentum))
        else:
            out.append(step)
    return HumanoidAudit(tuple(out))


def smallest_caught_force(
    audit: HumanoidAudit,
    mass: float,
    mu: float,
    epsilon: float,
    *,
    friction_known: bool,
    cumulative: bool = False,
) -> float | None:
    """Smallest force (N, held 1 s mid-walk) whose audit excess exceeds ``epsilon``."""
    start = len(audit.steps) // 2
    base = audit
    if friction_known:
        # Hypothetical: the audit knows the true horizontal ground impulse, so the honest
        # residual is zero and the cone drops out (mu = 0).
        steps = []
        previous = audit.steps[0]
        for step in audit.steps:
            if step.momentum_ns is not None and previous.momentum_ns is not None:
                delta = tuple(
                    a - b for a, b in zip(step.momentum_ns, previous.momentum_ns, strict=True)
                )
                steps.append(
                    dataclasses.replace(
                        step,
                        contact_impulse_ns=(delta[0], step.contact_impulse_ns[1], delta[2]),
                    )
                )
            else:
                steps.append(step)
            previous = step
        base = HumanoidAudit(tuple(steps))
        mu = 0.0

    def caught(force: float) -> bool:
        injected = _inject(base, force, start_index=start)
        balance = injected.momentum_balance(mass, mu)
        if cumulative:
            return balance.cumulative_horizontal > epsilon
        return max(balance.horizontal_excess, default=0.0) > epsilon

    if not caught(SEARCH_CEILING_N):
        return None
    low, high = 0.0, SEARCH_CEILING_N
    for _ in range(24):
        middle = (low + high) / 2
        low, high = (low, middle) if caught(middle) else (middle, high)
    return high


def _friction_known(audit: HumanoidAudit) -> HumanoidAudit:
    """Hypothetical audit whose ground impulse holds the true horizontal reaction (mu = 0)."""
    steps = []
    previous = audit.steps[0]
    for step in audit.steps:
        if step.momentum_ns is not None and previous.momentum_ns is not None:
            delta = tuple(
                a - b for a, b in zip(step.momentum_ns, previous.momentum_ns, strict=True)
            )
            steps.append(
                dataclasses.replace(
                    step, contact_impulse_ns=(delta[0], step.contact_impulse_ns[1], delta[2])
                )
            )
        else:
            steps.append(step)
        previous = step
    return HumanoidAudit(tuple(steps))


def report(directories: list[Path], *, floor: float = FLOOR_NS) -> dict[str, Any]:
    runs = []
    excesses = []
    cumulatives = []
    for directory in directories:
        audit, mass, mu = load(directory)
        balance = audit.momentum_balance(mass, mu)
        excess = max(balance.horizontal_excess, default=0.0)
        excesses.append(excess)
        cumulatives.append(balance.cumulative_horizontal)
        runs.append(
            {
                "bundle": directory.name,
                "largest_horizontal_excess_ns": round(excess, 4),
                "cumulative_horizontal_ns": round(balance.cumulative_horizontal, 3),
            }
        )
    epsilon = max(SCALE * max(excesses), floor)
    epsilon_cum = max(SCALE * max(cumulatives), FLOOR_CUMULATIVE_NS)
    audit, mass, mu = load(directories[0])
    proxy = smallest_caught_force(audit, mass, mu, epsilon, friction_known=False)
    proxy_cum = smallest_caught_force(
        audit, mass, mu, epsilon_cum, friction_known=False, cumulative=True
    )
    exact = smallest_caught_force(audit, mass, mu, epsilon, friction_known=True)
    # With the true friction impulse the honest cumulative residual is ~0: only the floor applies.
    exact_cum = smallest_caught_force(
        audit, mass, mu, FLOOR_CUMULATIVE_NS, friction_known=True, cumulative=True
    )

    def rounded(value: float | None) -> float | None:
        return None if value is None else round(value, 1)

    return {
        "schema": "stage31-momentum-tolerance/v1",
        "rule": (
            f"eps_h = max({SCALE} x largest honest horizontal excess, {floor} N s); "
            f"eps_cum_h = max({SCALE} x largest honest 1 s cumulative horizontal residual, "
            f"{FLOOR_CUMULATIVE_NS} N s)"
        ),
        "epsilon_horizontal_ns": round(epsilon, 4),
        "epsilon_cumulative_horizontal_ns": round(epsilon_cum, 3),
        "honest_runs": runs,
        "propulsion_reference_force_n": PROPULSION_REFERENCE_FORCE_N,
        "smallest_force_caught_n": {
            "per_step_with_friction_cone_proxy": rounded(proxy),
            "cumulative_with_friction_cone_proxy": rounded(proxy_cum),
            "per_step_if_friction_impulse_were_reported": rounded(exact),
            "cumulative_if_friction_impulse_were_reported": rounded(exact_cum),
        },
        "script_sha256": sha256_file(Path(__file__)),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bundles", nargs="+", type=Path)
    parser.add_argument("--floor", type=float, default=FLOOR_NS)
    parser.add_argument("--write", type=Path, default=None)
    args = parser.parse_args(argv)
    result = report(args.bundles, floor=args.floor)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.write:
        args.write.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
