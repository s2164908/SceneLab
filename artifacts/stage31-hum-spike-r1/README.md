# S-HUM0 baseline (28 Oct 2026, lane B, an AI agent's spike run)

Existing PhysHumanoidV3 (int/stage31 58b94b82) + `HumanoidSpikeTests` harness, PlayMode, ManualStepClock (4 x 5 ms),
flat Support-layer ground, `-nographics` fast loop (`hum_run.py`, persistent workspace, under the fair worker lock).

- `shum0_stand.json`: 10 s standing, worst tilt 0.084 deg (after a 1 s settle: 0), pelvis drift 1.3 mm, stabiliser maximum 21.2 N m (ceiling 100 N m).
- `shum0_push_off.json`: stabiliser disabled, a 40 N s forward impulse on the torso: worst tilt 98 deg, final pelvis height 0.17 m (fell).
- Both pass. These are spike evidence, not a capability verdict.

`artifacts/stage31-hum-spike-r2` is the S-HUM1 baseline of the same code: with a 1.5 m/s command the existing force-aided gait
moves 0.0096 m in 20 s (`shum1_baseline.json`). The gait does not walk.
