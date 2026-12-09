# Limitations

What SceneLab does not do, and what its results cannot support. Read this before quoting a number
from the repository. [`status.md`](status.md) is the ledger of what is verified; this page is the
list of reasons a verified result is still narrower than it may sound.

## What the system is

A research prototype that builds a Unity (URP) scene from a prompt, runs it, criticises it from real
evidence, mutates it and replays the winner. The six-week claim is deliberately narrow: actual Unity
evidence of a deliberately faulty scene causes a cited critique, a structured mutation, a new
candidate execution and a measurable improvement, without manual scene editing. It is not universal
autonomous scene generation.

## Limits of the simulated world

* **Kinematic, simple motion.** The robot follows waypoints; there is no wheel-ground physics, no
  slip, no sensing and no control loop. "Motion repair" means moving a waypoint. Contact with the pipe
  wall is detected with capsule envelopes, not a dynamic simulation.
* **URP light proxy.** The bright exterior at the pipe's far end is an inward-facing spot light
  standing in for daylight spill, plus a sun and a flat ambient term. The photometric model
  (`unity_io_contract.md` section 4) maps the spec's unitless intensities onto URP values with two
  documented constants; it is not a physically based lighting solution and a different render
  pipeline would need new constants and new calibration.
* **A single benchmark family.** Every case is the same robot in a straight 20 m pipe with three
  fixed camera views. The four engineering fixtures and the ten draft held-out prompts are variations
  of that one task. Nothing here shows the approach works for other scene types.
* **The hard gates are the family's, not the prompt's.** The recomputed gates (centreline 20 m within
  5 cm, the robot's route end, wall contact, clearance, travel time) are frozen for the benchmark
  family; `evaluate_hard_gates` does not read the compiled goal. A prompt for a different scene
  still compiles to a goal with its own constraints, but the verifier would fail it against the
  frozen ones, so `scenelab run` is for prompts of the benchmark family.
* **Fixed capture set.** Nine frames from three canonical cameras at fixed times, one lamp gain
  draw and a small position and yaw perturbation per replay seed (EpisodeProtocol v1). Three replay
  episodes are a screening check, not a reliability guarantee.

## Limits of the judging

* **V is calibrated against AI agents, not people.** The visual gate was frozen on 2026-10-14 (X1) from
  the operator's decisions DEC-7 (amendments 1 to 3: the widened exit region, caveats that do not veto,
  the measured framing rules) and DEC-8 (a +/-2 EV absolute exposure window), against twelve calibration
  scenes rated by two independent, blinded AI agent raters (Opus 5.5 and Sonnet 5.5, DEC-17). **No person
  has rated the calibration set.** A real run's `v_calibrated=true` therefore means "judged by the frozen V,
  which agrees with two model raters on the calibration set", not "agrees with human judgement"; the
  release keeps a standing `human_calibration` marker for this. The raters are a different model family
  from the critic (DeepSeek), so the calibration is not circular, but two models from one family can share
  biases that two people would not. Simulated rehearsals keep the interim rule and say
  `v_calibrated=false`. Since DEC-43 (2026-10-21) the live critic is Claude Haiku 5.5; DEC-44 froze `visual-gate-v2`, the same
  rule calibrated on that critic over the same twelve scenes (the same decision as the DeepSeek critic on all twelve), but
  its raters are the critic's own family (Claude), so V2's calibration is same-family agreement, weaker than V1's.
* **V has blind spots the calibration set exposes.** The luminance ratios cancel exposure, so a scene that is three and a half stops too dark or too bright has the same ratios as a good one, and on the twelve calibration scenes the live critic scored both such scenes 4/4/3/3 and 4/4/4/4. Since X1 the frozen V adds DEC-8's absolute exposure window on the exit and mid medians, which rejects both of them; the window covers only those two regions, so exposure elsewhere in a frame is still judged only by the critic.
* **One model family, every role.** All roles, including the three "independent" vision trajectories
  of condition F, ran on DeepSeek V4 Flash in stage 2 and the held-out pilot, and run on Claude Haiku 5.5 since
  DEC-43 (2026-10-21); results from the two models are not like-for-like. Independent contexts reduce correlated mistakes in
  prompting but not the shared biases of a single model, so agreement between them is weaker evidence
  than agreement between different models.
* **Critics are model judgments.** Hard gates are recomputed from bytes and cannot be overruled by a
  model; the ordinal visual scores and the pairwise ranker are model outputs recorded as given.

## Limits of the evidence so far

* **What the accepted real results are.** Since X2 (2026-10-14) two real seeded-defect repairs, geometry
  and motion, are ACCEPTED under the frozen V with live models, repaired from the cited evidence and the
  stated requirements (the evolution prompt no longer holds the targets, DEC-9). They are two cases of the
  benchmark's own seeded defects on one scene family, judged by a V calibrated against AI agent raters,
  not a measure of how often repairs succeed: the third case (lighting) failed when the vision critic
  returned no usable assessment on one replay, which is the critic's reliability limit, not a measured
  defect. The offline demonstrations still use the simulated executor and the offline evidence-reading
  model; they show the mechanism, are marked `simulated=true`, and are rejected by production policy.
* **The colleague replay was an agent's.** X5 holds by DEC-23: an AI agent, not a second person,
  replayed the reference from a clean clone of `main` using only the documents. Its run was ACCEPTED and
  verified, and the 20 gaps it found were fixed. The release keeps a standing `colleague_replay` marker
  for this; a replay by a person would remove it.
* **Builder history matters.** The first real capture (builder v1) could not satisfy V because of
  pipeline defects; those runs are kept as the "before". Only builder-v2 evidence says anything
  about the frozen gate.
* **A/B results.** The engineering A/B comparison covers four fixtures and three generation seeds.
  The real run (24 slots, conditions A and B) is a descriptive baseline check: nothing was accepted
  because V is uncalibrated, the report's formal repaired count is 0/9 for both conditions by its own
  definition, and A's hard-failing runs stop after one job, so the cost and time differences compare
  strategies, not equal work. The offline run exercises the controls and shows the intended contrast.
* **Uncalibrated statistical generalisation.** Correlated runs (the same prompt, the same seeds,
  children that share a parent) are never independent samples, and ten prompts or four fixtures are
  far too few to estimate a population effect. Confidence intervals, if shown, resample whole prompt
  blocks and are exploratory. There is no significance claim, no claim that results transfer to other
  prompts or scenes, and no statement about the reliability of three-seed replay.
* **Conditions D to F are verified offline and have run for real only as single runs.** The
  tournament, branching, targeted search and meta-review are wired into the run pipeline and tested
  with scripted roles. Real prompt runs exist for D (`run-r1-D`), F (`run-r2-F` and the F demos) and E
  (`run-r3-E-search`), and seven slots of a D/F engineering comparison are recorded, but retrieval has
  never succeeded inside a run (search was unavailable in both runs that attempted it), so E has not
  yet shown what retrieval adds. The earlier real runs (`mvp-demo-r2` to `r4`) predate this wiring, so
  no D, E or F comparison, and no A to F comparison, exists.
* **Soft quality is unmeasured.** There is no blinded human rating of the generated scenes.

## Limits of the platform

* **One worker, one GPU, one licence seat.** Unity Personal on a single RTX 3060 laptop. Concurrency
  stays at 1; the two-worker isolation experiment is not run. Two editors on one project are never
  supported.
* **Generated C# is disabled.** `security.extensions_enabled=false`. The Roslyn allowlist validator
  works, but the containment probes (a low-privilege account, firewall rules, an egress-blocked
  render) need elevation and have not run, so no model-written code is executed.
* **No scheduler daemon.** The API creates and inspects runs; runs are driven by the CLI pipeline or
  recovered with `scenelab recover-run`. Cancelling a run records intent and lets the scheduler close
  it; a cancel stops an in-flight real editor at the driver's next 5 s poll (verified on the Linux
  worker, 2026-10-14).
* **n8n delivery is single-attempt.** The accepted, stopped, cancelled and failed branches of the workflow
  have run live (Linux worker, 2026-10-14, authorized by DEC-20); NEEDS_OPERATOR has no producer, so its
  branch is never reached. A delivery that fails is retried only by `scenelab watchdog --retry-callback`;
  receiver acknowledgement, automatic retry and durability across an n8n restart are stage 3 work (E-15,
  DEC-21; the design is chosen, DEC-27, not built), and the other delivery limits are in `protocol.md`.
* **Local artifact store.** Raw evidence lives on one disk with 14-day retention (accepted bundles are
  kept until deleted by hand). The only off-machine copy is the published demonstration bundle (a GitHub
  release asset, DEC-13); every other bundle and capture exists only on the worker.
* **Cost and time.** A real defect-repair case needs several editor launches (minutes each) and a
  handful of paid model calls. The 24-run engineering A/B and the 180-run held-out pilot are large
  multiples of that; the pilot only runs if the preregistered admission rule fits the booked capacity.
