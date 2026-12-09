# Stage 3.1 manager scripts (reference copies)

The live copies run from `~/.local/state/scenelab/lane-notes/` on the worker, and lanes call `lane-precheck.sh` from
there. These copies keep them with the code for a team that takes over (see
[`docs/stage31/team_handbook.md`](../../docs/stage31/team_handbook.md)). They hard-code this machine's paths
(`/home/user/...`, `/data/...`, `/mnt/cold`). Adapt the paths before using them elsewhere.

| Script | Who runs it | What it does |
|---|---|---|
| `mgr-integrate.sh <n> "<summary>" <branch>@<sha> …` | manager | The integration gate into `int/stage31`. One gate at a time (flock). It refuses a dirty tree or unpushed commits unless `MGR_KEEP_LOCAL=1`. It merges, runs the generators, grammar, ruff, mypy and schemas, repins the lock (int's side on a lock-only conflict), runs the gate's pytest selection (900 s timeout), checks the lock and pushes |
| `lane-precheck.sh [--static] [ref]` | every lane, before every push | The same checks on the branch merged onto current int, in a per-lane scratch worktree. It pushes nothing, and runs one pytest at a time across lanes |
| `mgr-train-prep.sh <n>` | manager | A merge train to main: the branch from int, main merged in, the release manifest, the local CI checks, then the full suite |
| `mgr-fullsuite.sh <sha>` | manager | The full pytest suite as a systemd unit in the frozen suite worktree (nice 15, 900 s timeout) |
| `cold-move.sh` | manager | A verified move of cold data to `/mnt/cold`: copy, checksum-verify, then a link at the old path; `backup()` keeps the original |
| `reap-compiler-servers.sh` | a transient timer | Stops Unity's idle Roslyn compiler servers older than 150 s (memory) |
| `mgr-go.sh check\|go <tag>` | manager | The rehearsal GO: `check` lists what blocks it (read-only); `go` stops the mirror, integrity, backup and reaper timers and lane E's dev units, re-checks a quiet worker, runs lane C's setup for rehearse, official and MEV, and arms the two waiters. It starts nothing |
| `mgr-timers-rearm.sh` | manager, after mev.done | Re-creates the two transient manager timers (HDD backup 04:40, compiler reaper every 2 min) that the GO's stop deletes, and starts the mirror and integrity timers again |

Edit them by writing a new file and renaming it over the old one: bash reads a running script from the same inode.
