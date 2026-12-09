"""eval_v4 adapters (Lane D): Lane C item-batch results -> v3-form run records + eval_v4 run indices.

eval_v4 v1.0 (tag eval-v4-v1.0, frozen) scores run records in the v3 form named by a run index
(`eval_v4/run_index/v1`, eval_v4/runner.py). Lane C's item batches (WP1 parents and mutants, WP8 sweeps) have no
run record: one `results.json` (schema `isarc27-v4-run-results/v1`) lists one row per launch. This package writes,
OUTSIDE the eval_v4 package (whose source sha256 must not change), one record per launch and the run indices, so the
frozen evaluator scores those launches unchanged.

    uv run python -m tools.eval_v4_adapters results --kind wp1-parent|wp1-mutant|wp8|wp8-v2 --results R --batch NAME
                                                    [--items FILE] [--evidence-manifest FILE (wp8-v2)]
                                                    [--out-root DIR] [--allow-dirty]
    uv run python -m tools.eval_v4_adapters wp10 --parents-results R --parents-batch DIR --batch NAME
                                                 [--out-root DIR] [--allow-dirty]
    uv run python -m tools.eval_v4_adapters wp4 --phase before|after --input DIR --batch NAME [--out-root DIR]
    uv run python -m tools.eval_v4_adapters wp5 --input DIR --sheets-dir DIR --batch NAME [--out-root DIR]
    uv run python -m tools.eval_v4_adapters wp6 --export FILE [--other-export FILE ...] [--batch NAME]
                                                [--out-root DIR]
    uv run python -m tools.eval_v4_adapters check DIR [DIR ...]     rebuild in memory, compare bytes with DIR

See `convert` for every field of a record and where it comes from, the output layout and the WP10 combined index;
wp4.py for WP4 rebuild launches; wp5.py for WP5 template batches (run index entries with eval_v4's `template` object,
one index per seed, experiment wp5); wp6.py for the WP6 rerun (normal runs indexed in place, a run ended by the
reachability hook given a record synthesized from its evidence launch, one index per experiment).
"""
