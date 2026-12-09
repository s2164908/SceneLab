# RC1 tau evidence (lane E, 31 Oct 2026)

| file | what |
|---|---|
| `sdet.json` | `stage31_determinism.py analyze` of `/data/scenelab-stage31/sdet-rc0` (S-DET on the RC0 runtime, int 179; 9 jobs x 5 launches) with the DEC-131 exclusion `capability-6/fresh-3/control` |
| `reference_sdet.json` | the same analyze over the night's reference tau launches (`/data/scenelab-stage31/runs/reference/references/s31-c{1,2,4,5,6,7,8,9}/<valid attempt>/fresh`, 5 fresh launches each; c5 and c6 attempt 2, the others attempt 1) |
| `tau.json` | `stage31_tau.py merge --report sdet.json --report reference_sdet.json --exclude-job capability-3=...`: **tau_sha256 `3bca5bba661c21c4be71179d9db06b777f930216c7c049e5f34d0fbd6ae3c8d6`**, 694 metrics, no problems; carries `exclusions` (DEC-131) and `excluded_jobs` (DEC-136) with their reasons |
| `tau_all9_for_record.json` | the same merge without the job exclusion: tau_sha256 `f0011844e43a6f18f2164b00c94ddef48abd81597ab4a44440b8e59297adef3b`. Not used; kept so both maps' hashes are on record |
| `check_sdet.json` | `stage31_tau.py check --out sdet-rc0 --tau tau.json --report sdet.json`: passed; 0 pair failures, 0 flips; cap 6 fresh-3 flip accepted as the recorded exclusion (DEC-131); cap 3's tau pairs skipped (`tau_excluded`), its verdicts still compared |
| `tau_for_reference_check.json` | `tau.json` minus its `exclusions` key (same `tau` map and hash) |
| `check_reference.json` | `stage31_tau.py check --out <the 8 reference fresh dirs as capability-N> --tau tau_for_reference_check.json --report reference_sdet.json`: passed; 0 failures, 0 flips |

Why `tau_for_reference_check.json`: the exclusion in `tau.json` names `capability-6/fresh-3/control`, which is the S-DET job. The reference jobs
carry the same names (`capability-6` ...), and `check` rightly refuses a tau file whose exclusions differ from the report it is given, so the reference
dirs are checked against the same tau map with the S-DET exclusion removed. Nothing else differs.

DEC-136: cap 3 falls on every launch (DEC-90, honest). Its spread is flailing, not a tolerance; under "largest tau wins" it set the tau of 115 of
the 694 metrics (107 of them shared with other capabilities: `contacts.impulse_sum_ns` 2755 N s, foot path lengths 105 to 124 m), which would make
the clean-replay scalar comparison vacuous for every capability. Cap 3 is in the 81-run gate and fails honestly there; its replay scalars matter
only if a cap 3 candidate passes, and that candidate then faces the others' tight tau.

The reference check directory was a scratch directory of symlinks, `<dir>/capability-N -> .../references/s31-cN/attempt-X/fresh`.
