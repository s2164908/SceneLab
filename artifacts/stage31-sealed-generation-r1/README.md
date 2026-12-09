# Stage 3.1 sealed-set generation r1 — COMPROMISED, SUPERSEDED

Status: **compromised on 2026-10-28; not to be used for any gate or rehearsal run.**

The r1 sets (R1, R2, O1, O2 and one spare each) were produced on 2026-10-28 by
`scripts/make_stage31_sealed.py`, which carried the R/O perturbation profile table in git. Anyone
with the repository could regenerate them byte for byte, so they were never sealed (plan §4
requires fresh firewalled authorship from `grammar_v1.md` alone).

What was done on 2026-10-28 (branch `s31-rv/sealed-firewall`):

- the eight r1 files and their index moved, unchanged and not deleted, from
  `/data/scenelab-stage31/sealed/` to `/data/scenelab-stage31/sealed-r1-compromised/` (directory
  0700, files 0600), as evidence of the r1 draft;
- the profile table, the prompt templates and the task builder were removed from
  `scripts/make_stage31_sealed.py`; it now only loads the sealed files from outside git, checks
  permissions (directory 0700, files 0600), validates the TaskTruthV3 schema through the blind
  validator and writes the prompt-free hash index;
- `/data/scenelab-stage31/sealed/` is empty until the new firewalled RV session writes R1, R2,
  O1, O2 and their spares there (Fri 30 Oct – Sun 1 Nov, after the grammar freeze K0);
- the new index will be committed as `artifacts/stage31-sealed/index.json` for the operator's
  signature at K1 (Mon 2 Nov).

`index.json` in this directory is kept only as the record of the r1 hashes (index hash
`4c26af88240b7c5b3335dab1e825b479bfa6477151ba8ec4b75ab3b1a3aa4c43`); nothing compares against it.
Earlier commits in git history still contain the old generator. That is why the r1 sets are
retired rather than patched: the replacement sets are written by hand by a session that has not
read them.
