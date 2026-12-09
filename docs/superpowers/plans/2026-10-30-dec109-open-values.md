# DEC-109 open-value compile rule Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure which grammar-required values the public prompts leave open and how often their compiles fail the vote, then add ONE general compile-guide rule ("a value the structure requires that the prompt does not state takes the default listed here") whose every default already exists in the reference factory or the grammar, and prove it with the manager's A/B bar. Public material only; nothing sealed is read.

**Architecture:** `scripts/stage31_compile_open_values.py` replays recorded compiler replies (no provider call) through the current parser, validator and `field_wise_majority`, per public prompt, optionally only the records made under one compiler-prompt hash. The guide rule is one bullet plus the listed defaults in `compile_guide.py` (`CONVENTIONS`), tested against the reference factory.

**Tech Stack:** Python, pytest, uv, the Haiku scratch-lock compile smoke.

---

### Task 1: the open-value table (replay only)
- [ ] Write the failing test for the per-triple statistics (`triple_stats`: disagreeing field paths, no strict majority).
- [ ] Run it, see it fail.
- [ ] Implement `scripts/stage31_compile_open_values.py` (era-agnostic replay, `--since`, `--prompt-hash`, public sets C, D, D-fail, MEV-dev).
- [ ] Run the test, see it pass; run the script over the recorded corpus; keep the table.
- [ ] Commit.

### Task 2: the general rule and its defaults
- [ ] For each disagreeing field of the table, find the default in the reference factory or the grammar (file:line); a field without one is reported, not invented.
- [ ] Write the failing test: every default the guide lists equals the reference factory's / the grammar's value.
- [ ] Add the one rule and the listed defaults to `compile_guide.py`; regenerate the model lock and repin the draft lock.
- [ ] Run the test, see it pass. Commit.

### Task 3: the A/B bar (scratch-lock compiles, about US$1)
- [ ] d7-3 x 30 with and without the rule: zero "no strict majority", fewer disagreeing triples.
- [ ] d3-3, d4-1, c7 x 10 each: not worse. Every other public C prompt x 10: no new disagreement on a touched field, no expected_outcome / control_outcome flip.
- [ ] Precheck, push, report the table and the numbers.
