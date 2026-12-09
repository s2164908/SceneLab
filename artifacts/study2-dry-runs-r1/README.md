# Study 2 dry runs r1: one run per organisation on the real Unity worker (S3-B22)

The first dry run of each Study 2 organisation end to end: `scripts/study2_dev_run.py` wires the organisation's
construction roles (`runs_v2/study2.py`, the 17 prompts in `prompts/v2/study2/`), the shared verifier (MA's
functional critic and ranker, the vision critic off, 03 §4.4), the run scheduler, the Unity executor and the locked
model (Claude Haiku 5.5 behind the monthly spend guard). Development evidence only: the canonical apartment as the
instance's root seed (the same in every organisation), its GoalSpec and the development catalogue; no campaign data.
Each run keeps `summary.json`, the run record with the construction steps (`run_record.json`, which recomputes),
every call (`calls.jsonl`), the model I/O (`io.jsonl`) and each candidate's spec and gate report.

| Run | Organisation (21 Oct, AEDT) | What happened | Calls | Construction tokens in / out | US$ |
|---|---|---|---|---|---|
| `sc-r1` | SC, 20:09 to 20:11 (construction cap 16,384) | Both root drafts stopped on `max_tokens` with no text (thinking used the whole cap), so nothing was built. Fixed after this run: construction roles keep the planner's settings (32,768) | 2 | 39k / 33k | 0.020 |
| `fn-r1` | Fn, 20:11 to 20:27 (cap 16,384) | Layout to Camera in order; one unparsed Layout reply; two roots built and **both passed every hard gate**; the run's 80k construction-output cap was spent (80.5k), so the children got no construction budget | 11 | 177k / 81k | 0.059 |
| `hi-r1` | Hi, 20:27 to 20:40 (cap 32,768 from here on) | Supervisor plan, parallel owners, union merge, one review: both roots passed every hard gate; the 80k output cap bound (82k) before any child | 13 | 215k / 82k | 0.063 |
| `hi-obj-r1` | Hi-obj, 20:40 to 20:51 | As Hi with one owner per object (one owner draft refused as invalid): both roots passed every hard gate; the output cap bound (80k) | 11 | 176k / 80k | 0.058 |
| `hy-r1` | Hy, 20:51 to 21:05 | Composition plan, parallel owners and lighting service, five events notified (one acknowledged, one typed request answered with a patch), one unparsed Composition reply: both roots passed every hard gate; the output cap bound (110k) | 18 | 316k / 110k | 0.087 |
| `hy-inv-r1` | Hy-inv, 21:05 to 21:20 | As Hy with the five events logged and not sent: both roots passed every hard gate and one child was built and passed before the output cap bound (99k); MA's stop rule ended the run | 19 | 255k / 99k | 0.077 |
| `sc-r2` | SC again, 21:21 to 21:32 (cap 32,768) | One root built and passed every hard gate (the other root's draft was refused: it wrote outside the shell's scope, then revised once), then one refine child, which passed; the 80k output budget bound after it (87k) | 7 | 98k / 87k | 0.054 |
| `fn-r2` | Fn again, 21:32 to 21:43 (cap 32,768) | Two roots built, both passed every hard gate; the 80k budget bound (81k) before any child | 12 | 197k / 81k | 0.061 |
| `sc-r3` | SC, 21 Oct 22:30 to 23:02 (budget 2M in / 320k out, DEC-45) | One root and six refine children over three rounds, **all seven passed every hard gate**; MA's stop rule ended the run (visible-valid, no higher Q_det in the last round) | 23 | 216k / 212k | 0.132 |
| `fn-r3` | Fn, 23:02 to 22 Oct 00:48 | Two roots built and passed every hard gate, then **the 100-minute in-loop wall cap ended the run**: its next candidate waited 88 minutes for the worker lock behind the manager's validation jobs (the wall cap counts lock waits; in the campaign the daemon runs one job at a time). Not a result of the protocol: re-run as `fn-r4` | 12 | 236k / 85k | 0.066 |
| `fn-r4` | Fn again, 22 Oct 09:31 to 09:56 (same commit a3464c3) | Two roots built and passed every hard gate; one refine round: the router sent each of three children to Layout, which acknowledged the draft unchanged (the seed is already valid), so the round produced nothing executable and the run stopped; no cap bound | 18 | 315k / 121k | 0.093 |
| `sc-r5` | SC, 22 Oct 10:07 to 11:06, on 97d69dd (main 01292ae: the 0.455 m radius and the capture) | One root and five refine children over two rounds, all six passed every hard gate; MA's stop rule ended the run. **The first run whose ranker saw frames** (12 calls, three images per candidate): ten ties, two slight preferences on the chase view's door panel | 25 | 256k / 208k | 0.144 |
| `hi-r3` | Hi, 00:48 to 01:35 | Two roots and five refine children over three rounds, all seven passed every hard gate; **the 320k construction-output budget bound in round 2** (338k: the supervisor's plan and review calls of the next round got no budget), so the run stopped with nothing executable | 45 | 493k / 338k | 0.226 |
| `hi-obj-r3` | Hi-obj, 01:35 to 02:14 | Six candidates, all passed every hard gate; MA's stop rule ended the run, with the output budget just past its cap (333k) | 36 | 470k / 333k | 0.218 |
| `hy-r3` | Hy, 02:14 to 02:45 | Six candidates, all passed every hard gate; MA's stop rule | 42 | 554k / 220k | 0.170 |
| `hy-inv-r3` | Hy-inv, 02:45 to 03:04 | Four candidates, all passed every hard gate; MA's stop rule | 25 | 334k / 125k | 0.099 |

**What the dry runs show.** Every organisation's construction protocol runs against the real worker and its record
recomputes, construction steps included (plan, draft, merge, review, bounce, notify, request, tie-break). With
Claude Haiku 5.5's thinking, the plan's per-run construction cap of 80k output tokens (03 §4.5, fixed in Prereg-2)
binds after the two roots in five of six organisations, so no repair round runs: it is too small for this model and
is a decision for the operator before Prereg-2 (HANDOFF §7). The seed is a valid scene already, so roots passing
every gate shows the plumbing works, not that construction repairs anything. SC and Fn were re-run with the
32,768-token cap (`sc-r2`, `fn-r2`): the budget binds there too. Under DEC-45 the budget is now 2M in / 320k
out per run. **Dry runs r3** (21 to 22 Oct, at that budget) check the repair rounds: four organisations (SC, Hi-obj, Hy, Hy-inv) ran two or three rounds and ended on MA's stop rule; Hi ran three and then bound the 320k output budget in round 2 (338k), so its next round got no construction budget; Fn's run was cut by the wall cap while it waited for the worker lock; its re-run `fn-r4` built and passed two roots and stopped when its refine round had nothing to change. Every candidate of every r3 run passed every hard gate (the seed is already valid, so this shows the protocols run their rounds, not that they repair anything). For Prereg-2: at Claude Haiku 5.5's rate a supervisor organisation spends about 110k output tokens a round, so the per-run output budget decides how many rounds Hi can run (03 §4.5). Every stored record recomputes. Model spend: US$0.48 for r1 and r2, US$0.91 for r3, US$0.09 for `fn-r4`, US$0.14 for `sc-r5`.

**The ranker saw no frames in any of these runs.** Every ranker call answered "tie" and said so ("No frame images ... were attached"): the runs are on a3464c3, before the probe streams and the capture (S3-B30, PR #102) existed, so the evidence store had no frames to give `_ranker_frames`. `sc-r5` (on a commit with the capture) is the first run whose ranker saw frames. Three findings from it, handed to the lanes:

1. **The ranker sees only t = 0.** `_ranker_frames` asks for t = 0, 10 and 20 s and keeps the first three frames, but the capture lists frames in time-then-camera order, so the three are the three cameras at t = 0. In MA the ranker therefore never sees a motion-time frame.
2. **The ranker gets no metric vectors.** 03 §6 gives it "a fixed frame set and metric vectors"; the request carries the candidate ids and frames only.
3. **Two of the three canonical views show nothing at t = 0 in the dev apartment.** `room_fixed` looks down at an empty, dark patch of floor (at t = 10 the Jackal fills it from a metre above), and `chase` stands outside the hall wall, which HANDOFF §6 item 13(d) already notes. The Jackal's wheels also render apart from its chassis, and its fenders render as slanted yellow plates (`frames-selected/`, downscaled; `INDEX.json` hashes all 18 frames).

`sc-r5/io.jsonl` stores each image as its sha256 and size instead of the base64 bytes (39 MB otherwise); `frames-selected/` keeps five of the selected candidate's frames at 640 x 360.
