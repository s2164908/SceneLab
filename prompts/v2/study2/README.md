# Study 2 construction-role prompts (S3-B22)

E2 owns these prompts (07 §3.1, S3-B22: "role prompts by E2"); the manager lane (an AI agent) drafted
them for E2's review, the leakage audit (S3-B17) and the freeze at Prereg-2. The orchestrators in
`src/scenelab/runs_v2/study2.py` load `prompts/v2/_shared.md` followed by `<name>.md` from this
folder and record the sha256 of the text per run. Hy and Hy-inv share prompts, so the two differ only
in whether notifications are sent; every zone (object) owner of an organisation shares one prompt.

| Organisation | Files |
|---|---|
| SC | `sc_constructor.md` |
| Fn | `fn_layout.md`, `fn_placement.md`, `fn_motion.md`, `fn_physics.md`, `fn_lighting.md`, `fn_camera.md` |
| Hi | `hi_supervisor.md`, `hi_zone_owner.md`, `hi_robot_owner.md`, `hi_lights_owner.md` |
| Hi-obj | `hiobj_supervisor.md`, `hiobj_object_owner.md` |
| Hy, Hy-inv | `hy_composition.md`, `hy_zone_owner.md`, `hy_robot_owner.md`, `hy_lighting_service.md` |

Every call carries, as JSON text blocks: `task`, `goal_spec`, `catalogue`, `stage` with `scope`
(organisation, role, the write classes it holds and, for a scoped owner, its zones or objects) and
`draft_spec` (the whole current draft, read-only beyond the role's scope). Depending on the stage it
also carries `live_findings` (repair), `precheck_errors` (Fn bounce), `rejection` (SC revision, Hi
review, Hy tie-break), `merge_review` (Hi), `events` (Hy notification: event, pointers, before and after
hashes) or `request` (a typed request from another role). At a child the `stage` block also gives `child_kind` (debug or refine). The roles read the draft only: a
role's `rationale` is recorded, never sent to another role, and the zone partition is the instance's seed's
(fixed in Study 2 by the plan's write maps). The reply is `ConstructionDraft` (its JSON
schema is appended to the system text): a rationale, operations on the role's own prefixes (none
means `ack`) and at most one typed request. The prompts must not name defects, thresholds or the
study's hypotheses.

E2's content review (lane D, an AI agent, 25 Oct 2026): `docs/stage3/study2_prompt_review_e2.md`.
