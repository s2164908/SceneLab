# x11-restore-r1: the worker's `:2` display restored (25 Oct 2026)

Lane C, an AI agent. The worker maintenance of 25 Oct, 13:19, purged TigerVNC and removed the `scenelab-x11` unit.
After that, every Unity launch exited at the build. The operator re-installed TigerVNC 1.15.0+dfsg-2build1. Lane C then
installed the new `scenelab-x11` (`deploy/systemd/`, branch `lane-c/g1b-soak-review`). It writes no log file, opens no VNC
TCP port and creates no password file. The steps and the restore recipe are in `docs/stage3/g1b_soak_runbook.md` §2.

`summary.json` holds the checks after the restore:

- **The display.** `:2` answers with the home cookie and refuses a client without it. The X server has no TCP
  listener, and nothing writes a log file.
- **`verify_runtime`** is valid, run under the worker lock.
- **One Unity smoke under the worker lock** (the apartment reference):
  - the build passed and EditMode passed 60 of 60;
  - PlayMode passed 22 of 23 and the episode completed, with 180 frames rendered (Vulkan, RTX 3060 Laptop);
  - the suite's rc 1 comes from the one PlayMode test that fails since the DEC-50 commit
    (`StepRule_NoTurnInPlaceWithAWheelOnAThreshold_DrivesOffFirst`, HANDOFF §0, open for lane B). It is not caused by
    the display.

The raw output, 55 MB, stays on the worker:
`~/Dev/projects/SceneLab-runs/lanec-x4/var/unity-v2/x11-restore-smoke-r1`.
