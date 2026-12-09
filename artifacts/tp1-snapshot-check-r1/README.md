# S3-B03, E2's half: the warm Library snapshot check for `UnityProjectV2/` (r1), 2026-10-16

`scripts/unity_v2_snapshot_check.py` measured what a job pays to start from a warm `Library/`: it copied
the `Library/` of a warm workspace three times with `shutil.copytree` (what `run_smoke(..., warm_library=...)` does)
and compared a content hash of the source and of the first copy. It launches nothing and takes no worker
lock; the workspace came from the S-URP run (branch `ws-b/s-urp-step`, 22 PlayMode launches of the v2
template under the worker lock on 2026-10-16, Unity 6000.3.25f1, Vulkan), kept with `--keep-workspace`.

**Result** (`summary.json`):

| Quantity | Value | Target (05 §11, S3-B32) |
|---|---|---|
| Library size | 1,745,498,918 bytes (1.75 GB) in 28,394 files | not set |
| Copy time (three copies) | 4.78 s, 6.24 s, 4.54 s | ≤ 10 s: met |
| Copy equal to the source | yes (tree hash `88fe866f...`) | |
| Time to hash the tree | 6.84 s | |

Limits. The copies ran right after the hash pass had read every source file, so the source was in the page
cache: a cold copy (after a reboot, or after the nightly mirror has pushed the pages out) takes longer and
should be timed once before G0. The disk is the worker's NVMe. A Library after 22 launches is somewhat larger
than the first warm one. This is the W0 snapshot check only; the TP1 timing probe, ten warm pipe jobs with
`-timestamps`, is the ops lane's and E2 reads its logs from Mon 26 Oct (S3-B03).

First v2 timing sample, from the same series (not TP1; it is the v2 template, not the pipe path): the cold
build launch takes about 57 to 62 s, the EditMode launch about 22 s, a PlayMode launch about 27 s warm
(`artifacts/humanoid-placeholder-r4/*/summary.json` on `ws-a/humanoid`; the S-URP launches took 27 to 28 s each).
