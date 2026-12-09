"""Regenerate every derived paper artefact from the pinned data.

The derived JSON, the human table (Markdown) and the WP5, WP8 and WP8-v2 figures (SVG, in ``figures/wp5/``,
``figures/wp8/`` and ``figures/wp8v2/``; the paper's WP8-v2 boundary figure as TikZ, ``figures/wp8v2/paper_boundary.tikz``)
go to
``data/derived/``; the numbers macros and the LaTeX tables go into the generated blocks of
``overleaf/main.tex`` (``analysis.tex_blocks``), the paper's only .tex file (R32). The macros carry no comment there;
each one's value and meaning are in ``data/derived/macros.tsv``, written in the same run.
"""

import argparse
import json
import sys
from pathlib import Path

from analysis.author_check_numbers import author_check_numbers, load_author_check_inputs
from analysis.examples import ExamplesError, examples_json, examples_md, examples_summary
from analysis.execution import capability_table_tex, load_records, load_stage31, stage31_summary
from analysis.fault_census import fault_census, load_census_inputs, table_census_tex
from analysis.human import HumanDataError, human_outputs, table_human_md
from analysis.manifest import verify_manifest
from analysis.off_lane_tikz import PAPER_FIGURE as LANE_FIGURE
from analysis.off_lane_tikz import fig_lane_tex, lane_tikz
from analysis.paper_numbers import MACROS_TSV, PaperNumberError, macros_tsv, numbers_tex
from analysis.per_check import load_per_check_inputs, per_check, table_percheck_tex
from analysis.pilot import (
    PilotDesignError,
    ab_failed_runs,
    child_candidates,
    design_summary,
    gate_summary,
    load_slots,
    pilot_summary,
    rerun_summary,
    rerun_table_tex,
    table_a_tex,
)
from analysis.rebuild import load_launches, rebuild_stability, table_rebuild_tex
from analysis.results_table import results_table_tex, table_results_data
from analysis.review_v1 import ReviewError, review_summary, review_tables_md, wp4_after_launches_md, wp4_launches_md
from analysis.rq1_detection import detection_layers, table_rq1_tex
from analysis.sample_checks import NOTE as SAMPLE_NOTE
from analysis.sample_checks import OPERATOR_RESULTS, load_sample_inputs, note_md, operator_results_csv, sample_checks
from analysis.site import (
    SiteTableError,
    load_fidelity,
    recompute_summary,
    site_derived,
    site_details,
    site_summary,
    site_table_tex,
)
from analysis.site_design import SiteDesignError, drop_conventions, site_design_summary
from analysis.site_reference import SiteReferenceError, load_fig2, site_reference_summary
from analysis.study_design import StudyDesignError, study_design_summary_from_code
from analysis.taxonomy import coverage, load_taxonomy, table_checks_tex, table_coverage_tex
from analysis.tex_blocks import MAIN_TEX, BlockError, replace_blocks
from analysis.wp5_figures import wp5_figures
from analysis.wp8 import wp8_figures
from analysis.wp8v2_review import wp8v2_figures
from analysis.wp8v2_tikz import PAPER_FIGURE, Wp8v2TikzError, boundary_tikz

REPO_ROOT = Path(__file__).resolve().parent.parent


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _outputs(root: Path) -> tuple[dict[str, str], dict[str, str]]:
    """(derived file path relative to root -> content, main.tex block name -> content); add new tables here."""
    slots = load_slots(root / "data/pilot_v1/slots.csv")
    rerun = load_slots(root / "data/pilot_rerun/runs.csv")
    s31 = load_stage31(root / "data/stage31")
    config = _read_json(root / "data/pilot_v1/pilot_config.json")
    design = _read_json(root / "data/pilot_v1/design.json")
    mechanisms = _read_json(root / "data/pilot_v1/mechanisms.json")
    v_calibration = _read_json(root / "data/pilot_v1/v_calibration.json")
    report = _read_json(root / "data/pilot_v1/report.json")
    gates = gate_summary(report, slots)
    pilot = pilot_summary(slots) | {
        "design": design_summary(config, design, mechanisms, v_calibration),
        "gates": gates,
        "ab_failed_runs": ab_failed_runs(gates),
        "child_candidates": child_candidates(report),
        "rerun": rerun_summary(rerun, slots),
    }
    site_readout = _read_json(root / "data/site/readout.json")
    site_records = load_records(root / "data/site/records")
    site_fidelity = load_fidelity(root / "data/site/fidelity.json")
    site_design_doc = _read_json(root / "data/site/design.json")
    site_design = site_design_summary(
        site_design_doc,
        _read_json(root / "data/site/matrix.json"),
        _read_json(root / "data/site/verifier_thresholds.json"),
    )
    site = site_derived(
        site_design,
        site_summary(site_readout, site_records, site_fidelity),
        site_details(site_readout, site_records, site_fidelity),
        drop_conventions(
            _read_json(root / "data/stage31/reference_cliff.json"),
            _read_json(root / "data/site/guide_conventions.json"),
        ),
        recompute_summary(_read_json(root / "data/site/w1-fidelity-recompute.json"), site_readout, site_records),
    )
    site_reference = site_reference_summary(load_fig2(root), site_design_doc)
    human = human_outputs(root / "data/human")
    review = review_summary(root) | {"table_results": table_results_data()}
    review["rq1_detection"] = detection_layers(review["wp1_batch1"])  # RQ1's detection layers (table_rq1)
    # A2: failure classes, operators and checks (tables tab:coverage, tab:checks), from data/v4/taxonomy
    review["taxonomy"] = coverage(load_taxonomy(root), review["wp1_batch1"])
    # A3: RQ3 rebuild stability (table tab:rebuild): the WP4 rebuilds and the one investigated scene (data/v4/nondet)
    review["rebuild"] = rebuild_stability(load_launches(root), review["wp4_before"], review["wp4_after"])
    # A5: RQ2 fault census (table tab:census, figure fig:lane), from data/v4/census and data/v4/off_lane_starts
    review["census"] = fault_census(load_census_inputs(root))
    # A4: per-check counts on the mutation batch and the old runs (table tab:percheck), W8/W9, the lane predicate
    review["per_check"] = per_check(review["wp1_batch1"], review["wp3_old_runs"], load_per_check_inputs(root),
                                    review["census"]["off_lane"]["hits"])
    # A13: the author check of the census classification (the AuthorCheck* macros), from data/v4/census/author_check.json
    review["author_check"] = author_check_numbers(load_author_check_inputs(root))
    # A9: the cold review's offline checks (parents, misses by parent, dates, guardrail controls, runtime facts)
    review["sample_checks"] = sample_checks(review, load_sample_inputs(root))
    examples = examples_summary(root)
    blocks = {
        "table_a": table_a_tex(slots),
        "table_rerun": rerun_table_tex(rerun, slots),
        "table_31": capability_table_tex(s31["readout"], s31["records"], s31["classification"]),
        "table_site": site_table_tex(site_readout, site_records, site_fidelity),
        "table_results": results_table_tex(
            s31["readout"], s31["records"], s31["classification"], site_readout, site_records, site_fidelity
        ),
    }
    outputs = {
        "data/derived/pilot.json": json.dumps(pilot, indent=2, sort_keys=True) + "\n",
        "data/derived/stage31.json": json.dumps(stage31_summary(s31), indent=2, sort_keys=True) + "\n",
        "data/derived/site.json": json.dumps(site, indent=2, sort_keys=True) + "\n",
        "data/derived/site_reference.json": json.dumps(site_reference, indent=2, sort_keys=True) + "\n",
        "data/derived/study_design.json": json.dumps(
            study_design_summary_from_code(root / "study/out/items.csv"), indent=2, sort_keys=True
        )
        + "\n",
        "data/derived/human.json": json.dumps(human, indent=2, sort_keys=True, allow_nan=False) + "\n",
        "data/derived/human_table.md": table_human_md(human),
        "data/derived/review_v1.json": json.dumps(review, indent=2, sort_keys=True, allow_nan=False) + "\n",
        "data/derived/review_v1_tables.md": review_tables_md(review),
        "data/derived/wp4_launches.md": wp4_launches_md(root),
        "data/derived/wp4_after_launches.md": wp4_after_launches_md(root),
        "data/derived/examples.json": examples_json(examples),
        "data/derived/examples.md": examples_md(examples),
        **wp5_figures(review["wp5"]),  # the WP5 figures, deterministic SVG (data/derived/figures/wp5/)
        **wp8_figures(review["wp8_frozen"]),
        **wp8v2_figures(review["wp8v2"]),  # WP8-sweep-v2 section 4.6 (data/derived/figures/wp8v2/)
        # A27: the paper's WP8-v2 boundary figure as TikZ, also kept as a derived file (its own tests read it)
        PAPER_FIGURE: boundary_tikz(review["wp8v2"]),
    }
    # Macros come from the serialized derived JSON of this very run, so they equal what the files say.
    derived = {Path(rel).name: json.loads(text) for rel, text in outputs.items() if rel.endswith(".json")}
    blocks["numbers"] = numbers_tex(derived)
    # A9: the derived note, from the serialized JSON too (its key order is the file's)
    outputs[SAMPLE_NOTE] = note_md(derived["review_v1.json"]["sample_checks"], derived["review_v1.json"]["census"])
    # A12: every operator's results under the checker, one row per operator and placement
    outputs[OPERATOR_RESULTS] = operator_results_csv(derived["review_v1.json"]["sample_checks"])
    outputs[MACROS_TSV] = macros_tsv(derived)  # A6b: each macro's value and meaning (main.tex carries no comments)
    # A29: the same picture in the generated block inside Lane B's fig:wp8 figure environment (caption and label are B's)
    blocks["fig_wp8v2"] = outputs[PAPER_FIGURE]
    blocks["table_rq1"] = table_rq1_tex(derived["review_v1.json"]["rq1_detection"])  # from the serialized JSON too
    blocks["table_coverage"] = table_coverage_tex(derived["review_v1.json"]["taxonomy"])  # A2: paper Table 1
    blocks["table_checks"] = table_checks_tex(derived["review_v1.json"]["taxonomy"])  # A2: paper Table 2
    blocks["table_rebuild"] = table_rebuild_tex(derived["review_v1.json"]["rebuild"])  # A3: paper Table 5
    blocks["table_census"] = table_census_tex(derived["review_v1.json"]["census"])  # A5: paper Table 4
    blocks["table_percheck"] = table_percheck_tex(derived["review_v1.json"]["per_check"])  # A4: per-check table
    # A5: paper Figure 2 (TikZ), also kept as a derived file (its own tests read it); the block is the whole float
    outputs[LANE_FIGURE] = lane_tikz(derived["review_v1.json"]["census"])
    blocks["fig_lane"] = fig_lane_tex(outputs[LANE_FIGURE], derived["review_v1.json"]["census"])
    return outputs, blocks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    root = parser.parse_args(argv).root
    problems = verify_manifest(root / "data/MANIFEST.json", root)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    try:
        outputs, blocks = _outputs(root)
    except PaperNumberError as error:
        print(f"paper numbers: {error}", file=sys.stderr)
        return 1
    except PilotDesignError as error:
        print(f"pilot design: {error}", file=sys.stderr)
        return 1
    except SiteDesignError as error:
        print(f"site design: {error}", file=sys.stderr)
        return 1
    except StudyDesignError as error:
        print(f"study design: {error}", file=sys.stderr)
        return 1
    except SiteTableError as error:
        print(f"site table: {error}", file=sys.stderr)
        return 1
    except SiteReferenceError as error:
        print(f"site reference: {error}", file=sys.stderr)
        return 1
    except HumanDataError as error:
        print(f"human data: {error}", file=sys.stderr)
        return 1
    except ReviewError as error:
        print(f"review numbers: {error}", file=sys.stderr)
        return 1
    except ExamplesError as error:
        print(f"examples: {error}", file=sys.stderr)
        return 1
    except Wp8v2TikzError as error:
        print(f"wp8v2 paper figure: {error}", file=sys.stderr)
        return 1
    main_tex = root / MAIN_TEX
    if not main_tex.is_file():
        print(f"{MAIN_TEX}: missing", file=sys.stderr)
        return 1
    try:
        outputs[MAIN_TEX] = replace_blocks(main_tex.read_text(encoding="utf-8"), blocks)
    except (BlockError, UnicodeDecodeError) as error:
        print(f"{MAIN_TEX}: {error}", file=sys.stderr)
        return 1
    for rel, content in outputs.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
