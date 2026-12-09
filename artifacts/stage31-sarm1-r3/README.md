# S-ARM1 r3 (lane C, 28 Oct 2026)

Plan §7 S-ARM1 on the wheeled as-built Jackal, DEC-70 definition: held error = largest change of the
object-to-pad-midpoint offset over the interval the grasp joint exists (created <= t < removed).
10 seeded trials (seeds 11-20) and 3 fresh launches of seed 11, frozen tree `CODE_COMMIT`
(36102ee5 on s31-c/grasp-attach). `s_arm1.json` is `scripts/s_arm1_report.py` over the raw telemetry
(held error from joint creation, from first contact and carry-only, base drift).

Compact set only (job, metrics, receipt, contacts, joint events, the unit's own verification.json from an
older verifier — lane E's DEC-70 verifier is the verdict). Full bundles including telemetry/actors.csv:
`/data/scenelab-tmp/lane-c/sarm1-tree/artifacts/stage31-sarm1-r3/`. Trial seed 17's first launch died (infra rc=3)
and was relaunched; see `unit.log`.
