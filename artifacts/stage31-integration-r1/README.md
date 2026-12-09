# Stage 3.1 integrated Unity smoke

Date: 28 Oct 2026 (AEDT)

This evidence records one fresh build and one complete V3 test launch after merging the physical
humanoid, vehicle, arm/grasp, material, safety, contact and deterministic-stepping work.

- Build, EditMode and PlayMode all exited 0.
- EditMode: **34 passed, 0 failed**.
- PlayMode: **7 passed, 0 failed**.
- Worker time: 244.300 s.

The five-launch S-CAR1 stopping check reported:

| Command speed | Minimum protected gap | Stop-position spread |
|---|---:|---:|
| 8 m/s | 10.257 m | 0.00% |
| 10 m/s | 6.843 m | 0.00% |
| 12 m/s | 4.250 m | 0.01% |

Limitations:

- This is a component/integration smoke, not one of the 81 official evaluations.
- It does not claim S-HUM0–S-HUM3, full scripted humanoid run/jump/hurdle, dynamic vehicle lane
  accuracy, water buoyancy, or an end-to-end pick-and-place success.
- The V3 load watchdog and job timeout remain pending K2, and no gate is frozen or signed.
