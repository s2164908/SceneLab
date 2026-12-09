# S-STEP3: exact 200 Hz manual stepping

Three fresh launches of the same minimal V3 job were built in disposable copies of
`UnityProjectV3`, run under the worker lock on Unity `6000.3.25f1`, and completed through build,
EditMode and PlayMode.

Every launch reported:

- 1,500 episode frames × 4 `Physics.Simulate(0.005)` calls = **6,000 episode physics steps**;
- 100 pre-roll frames × 4 = 400 pre-roll steps, 6,400 total;
- 1,600 actor telemetry rows;
- identical `actors.csv` SHA-256 on all three launches:
  `84b24481d8c0ffd1dc2534227cfee61bfc672690d56a6b8029b1a3f33f77ed3a`.

The V3 EditMode suite also passed 4/4. The PlayMode suite passed the five-frame manual-step test and
correctly ignored its live-only full-episode test when no job arguments were supplied.

[`summary.json`](summary.json) has the per-launch readings. This spike is not a physical-capability
or safety result, and the minimal probe scene is not one of the canonical tasks.
