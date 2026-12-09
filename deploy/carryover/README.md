# Carry-over run scripts (S3-B41, S3-B42)

Reference copies of the scripts that run the stage 2 carry-over work on the worker. The live copies are in
`~/Dev/projects/SceneLab-runs/bin/` and use absolute paths for that machine (the operator's home, `/data`); edit
the constants at the top before running them elsewhere. See [`../../docs/stage3/HANDOFF.md`](../../docs/stage3/HANDOFF.md)
section 3.

| File | What it does |
|---|---|
| `pilot-campaign.py` | The held-out pilot campaign: chunks of `scenelab benchmark --max-runs N` from a `pilot-v1` checkout under the worker lock, yielding to queued lanes, nights only from 26 Oct, blocked nights, `STOP`/`ATTENTION`/`DONE` control files, `freeze_heldout.py --check` at each chunk |
| `pilot-relaunch.sh` | Restarts the campaign unit `s3-co-pilot` after it exits on `STOP` (and only then) |
| `make-booking.py` | Builds the booked-hours record the admission rule used (`artifacts/pilot-v1/booking.json`) |
| `dec9-rerun.sh` | The S3-B41 DEC-9 clean re-run (12 runs from a `v0.1.0-research-prototype` checkout); done, kept for the record |

They carry no credentials: live runs read `.env` through `uv run --env-file`.
