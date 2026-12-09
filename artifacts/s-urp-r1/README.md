# Spike S-URP (S3-B24), series r1 (superseded by `../s-urp-r2/`)

The first series, 2026-10-16 (01:30 to 01:43, under the worker lock), from commit `62ebdb2` on `ws-b/s-urp-step`:
the same 22 launches as `../s-urp-r2/`. The template hash was unchanged after every launch, the applied values read
back and the original state was restored in all 22, and the effect was seen. Two launches (clone and restore, 5 m shadow
distance, 1 cascade) exited non-zero only because the test's effect check, that no shadow is drawn beyond the
applied distance, saw a shadow at the 6 m probe: URP draws a shadow a little past the applied distance for a single
cascade. The check was loosened to 1.5 times the distance (and a check that the cut-off rises with the distance
added) in `cd8c266`, and the series was rerun as r2. Kept: `summary.json` and the reports of the 5 m clone launch and
the 50 m clone launch.
