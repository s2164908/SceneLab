# jackal-traction-r2: diagnostic tables

Improved patch friction as loaded: **True** (read by part D before it ran).

## The curve under the project's setting (part D)

Each cell: the verdict, then in brackets the contact force per unit normal force the motion needed, (a + g sin θ) / (g cos θ), which
equals the friction applied while the robot slides at a steady speed. tan θ: 2° 0.035, 4° 0.070, 6° 0.105, 8° 0.141, 10° 0.176,
12° 0.213, 14° 0.249, 16° 0.287, 18° 0.325, 20° 0.364.

### Wheels held still (1 s settle, then 4 s)

| μ \ slope | 2° | 4° | 6° | 8° | 10° | 12° | 14° | 16° | 18° | 20° |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.05 | holds (0.035) | slides (0.053) | slides (0.057) | slides (0.062) | slides (0.066) | slides (0.071) | slides (0.075) | slides (0.080) | slides (0.085) | slides (0.090) |
| 0.1 | holds (0.035) | holds (0.070) | slides (0.102) | slides (0.106) | slides (0.111) | slides (0.115) | slides (0.120) | slides (0.124) | slides (0.129) | slides (0.134) |
| 0.2 | holds (0.035) | holds (0.070) | holds (0.105) | holds (0.141) | creeps (0.176) | creeps (0.213) | slides (0.217) | slides (0.220) | slides (0.225) | slides (0.230) |
| 0.3 | holds (0.035) | holds (0.070) | holds (0.105) | holds (0.141) | holds (0.176) | holds (0.213) | creeps (0.249) | creeps (0.287) | creeps (0.325) | slides (0.363) |
| 0.5 | holds (0.035) | holds (0.070) | holds (0.105) | holds (0.141) | holds (0.176) | holds (0.213) | holds (0.249) | holds (0.287) | holds (0.325) | creeps (0.364) |

### Wheels driven at 0.7 m/s (the window's mean speed up the slope, m/s; 0.69 is the commanded speed)

| μ \ slope | 2° | 4° | 6° | 8° | 10° | 12° | 14° | 16° | 18° | 20° |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.05 | +0.69 (0.034) | -0.03 (0.068) | -1.81 (0.082) | -3.63* (0.042) | -5.35 (0.086) | -7.05 (0.094) | -8.71 (0.103) | -10.34 (0.111) | -11.95 (0.120) | -13.56 (0.131) |
| 0.1 | +0.69 (0.035) | +0.69 (0.070) | +0.68 (0.107) | -0.17 (0.133) | -1.70 (0.156) | -3.96 (0.146) | -5.82 (0.149) | -7.66 (0.164) | -9.27 (0.159) | -10.95 (0.168) |
| 0.2 | +0.69 (0.035) | +0.69 (0.070) | +0.69 (0.105) | +0.68 (0.141) | +0.68 (0.176) | +0.67 (0.212) | +0.38 (0.250) | -0.23 (0.286) | -4.14* (0.021) | -8.65* (0.041) |
| 0.3 | +0.69 (0.034) | +0.69 (0.070) | +0.69 (0.105) | +0.69 (0.140) | +0.69 (0.177) | +0.68 (0.210) | +0.68 (0.248) | +0.67 (0.286) | +0.67 (0.326) | +0.34 (0.364) |
| 0.5 | +0.69 (0.035) | +0.69 (0.069) | +0.69 (0.105) | +0.69 (0.141) | +0.69 (0.177) | +0.69 (0.212) | +0.69 (0.249) | +0.69 (0.287) | +0.69 (0.326) | +0.68 (0.364) |

### The follower on the D10b-style ramp (part D)

| slope | μ | verdict | arrival s | max progress m | climb m/s | longest below 0.05 m/s |
|---|---|---|---|---|---|---|
| 6° | 0.10 | climbs and holds | 7.32 | 1.8437 | 0.6734 | 0.06 s |
| 8° | 0.10 | climbs, then slides back | 16.98 | 1.7701 | 0.1237 | 0.06 s |
| 10° | 0.10 | stalls and slides back | None | 0.45 | 0.1522 | 1.72 s |
| 12° | 0.10 | stalls and slides back | None | 0.3114 | 0.072 | 1.66 s |
| 14° | 0.10 | stalls and slides back | None | 0.2385 | 0.0 | 1.16 s |
| 16° | 0.10 | stalls and slides back | None | 0.2111 | 0.0 | 0.56 s |
| 10° | 0.20 | climbs and holds | 7.32 | 1.8418 | 0.6782 | 0.06 s |
| 15° | 0.20 | climbs, then slides back | 14.12 | 1.7881 | 0.165 | 0.06 s |
| 20° | 0.20 | stalls and slides back | None | 0.2413 | 0.0 | 0.18 s |

## Forced modes (parts B and C) against r1

The forced patch-friction rows (`patch_friction`) are r1's `template` rows re-run on fresh materials with the project now loading improved
patch friction; equal numbers mean the runtime switch, not the asset, decides the mode.

| part | case | r1 (patch) | r2 forced patch | r1 improved | r2 forced improved |
|---|---|---|---|---|---|
| B follower | (10, 0.0) | does not arrive, max -2.7769 | does not arrive, max -2.7769 | does not arrive, max -2.7769 | does not arrive, max -2.7769 |
| B follower | (10, 0.05) | stalls and slides back, max 0.4533 | stalls and slides back, max 0.45 | stalls and slides back, max 0.2381 | stalls and slides back, max 0.2395 |
| B follower | (10, 0.1) | climbs and holds, max 1.842 | climbs and holds, max 1.8424 | stalls and slides back, max 0.4347 | stalls and slides back, max 0.4408 |
| B follower | (10, 1.0) | climbs and holds, max 1.8417 | climbs and holds, max 1.8416 | climbs and holds, max 1.8422 | climbs and holds, max 1.8422 |
| B follower | (12, 0.1) | climbs and holds, max 1.8389 | climbs, then slides back, max 1.839 | stalls and slides back, max 0.3186 | stalls and slides back, max 0.3165 |
| B follower | (14, 0.1) | climbs, then slides back, max 1.8065 | climbs, then slides back, max 1.8062 | stalls and slides back, max 0.2398 | stalls and slides back, max 0.2398 |
| B follower | (15, 1.0) | climbs and holds, max 1.8393 | climbs and holds, max 1.8396 | climbs and holds, max 1.8398 | climbs and holds, max 1.8398 |
| B follower | (16, 0.1) | stalls and slides back, max 1.4591 | does not arrive, max 0.8157 | stalls and slides back, max 0.2047 | stalls and slides back, max 0.2033 |
| B follower | (20, 0.1) | stalls and slides back, max 0.2377 | stalls and slides back, max 0.2358 | stalls and slides back, max 0.1505 | stalls and slides back, max 0.1505 |
| B follower | (8, 0.1) | climbs and holds, max 1.8435 | climbs and holds, max 1.8427 | climbs, drifts at the goal, max 1.7706 | climbs, then slides back, max 1.7724 |
| C incline | ('climb', 10, 0.0, 'baked convex cylinder', 150) | slides down, -32.4886 m | slides down, -32.4886 m | slides down, -32.4886 m | slides down, -32.4886 m |
| C incline | ('climb', 10, 0.1, 'baked convex cylinder', 150) | climbs at the commanded speed, 3.7052 m | climbs at the commanded speed, 3.7052 m | slides down, -5.3658 m | slides down, -5.3658 m |
| C incline | ('climb', 10, 0.1, 'sphere', 150) | slides down, -2.0621 m | slides down, -2.0621 m | slides down, -2.0621 m | slides down, -2.0621 m |
| C incline | ('climb', 10, 1.0, 'baked convex cylinder', 150) | climbs at the commanded speed, 3.9053 m | climbs at the commanded speed, 3.9053 m | climbs at the commanded speed, 3.899 m | climbs at the commanded speed, 3.899 m |
| C incline | ('climb', 12, 0.1, 'baked convex cylinder', 150) | climbs at the commanded speed, 3.2781 m | climbs at the commanded speed, 3.2781 m | slides down, -15.9584 m | slides down, -15.9584 m |
| C incline | ('climb', 14, 0.1, 'baked convex cylinder', 150) | climbs slower, 1.3056 m | climbs slower, 1.3056 m | slides down, -24.8781 m | slides down, -24.8781 m |
| C incline | ('climb', 16, 0.1, 'baked convex cylinder', 150) | slides down, -1.7366 m | slides down, -1.7366 m | slides down, -33.4396 m | slides down, -33.4396 m |
| C incline | ('climb', 20, 0.1, 'baked convex cylinder', 150) | slides down, -26.5858 m | slides down, -26.5858 m | slides down, -48.5533 m | slides down, -48.5533 m |
| C incline | ('climb', 8, 0.1, 'baked convex cylinder', 150) | climbs at the commanded speed, 3.8642 m | climbs at the commanded speed, 3.8642 m | slides down, -0.6475 m | slides down, -0.6475 m |
| C incline | ('hold', 10, 0.1, 'baked convex cylinder', 150) | slides down, -0.0127 m | slides down, -0.0127 m | slides down, -7.8753 m | slides down, -7.8753 m |
| C incline | ('hold', 10, 0.1, 'baked convex cylinder', 20) | slides down, -0.0631 m | slides down, -0.0631 m | slides down, -7.3882 m | slides down, -7.3882 m |
| C incline | ('hold', 10, 0.1, 'sphere', 150) | slides down, -4.9363 m | slides down, -4.9363 m | slides down, -4.9363 m | slides down, -4.9363 m |
| C incline | ('hold', 12, 0.1, 'baked convex cylinder', 150) | slides down, -0.0166 m | slides down, -0.0166 m | slides down, -11.6989 m | slides down, -11.6989 m |
| C incline | ('hold', 14, 0.1, 'baked convex cylinder', 150) | slides down, -3.9369 m | slides down, -3.9369 m | slides down, -15.6862 m | slides down, -15.6862 m |
| C incline | ('hold', 4, 0.0, 'baked convex cylinder', 150) | slides down, -7.6258 m | slides down, -7.6258 m | slides down, -7.6258 m | slides down, -7.6258 m |
| C incline | ('hold', 4, 0.1, 'baked convex cylinder', 150) | holds, -0.0036 m | holds, -0.0036 m | holds, -0.0051 m | holds, -0.0051 m |
| C incline | ('hold', 6, 0.1, 'baked convex cylinder', 150) | holds, -0.0055 m | holds, -0.0055 m | slides down, -0.012 m | slides down, -0.012 m |
| C incline | ('hold', 6, 0.1, 'sphere', 150) | holds, -0.0042 m | holds, -0.0042 m | holds, -0.0042 m | holds, -0.0042 m |
| C incline | ('hold', 8, 0.1, 'baked convex cylinder', 150) | holds, -0.0095 m | holds, -0.0095 m | slides down, -4.0317 m | slides down, -4.0317 m |

## In-place rotation (JackalRotationTests) against jackal-rotation-r1 (patch friction)

Efficiency: the chassis's yaw rate over the last 2 s divided by the commanded rate; the template's drive (damping 50, 20 Nm, joint friction 0.05).

| ground μ | wheel μ | commanded rad/s | from motion | r1 efficiency | r2 efficiency |
|---|---|---|---|---|---|
| 2.0 | 1.5 | 0.5 | False | 0.0044 | 0.5972 |
| 2.0 | 0.5 | 0.5 | False | 0.2559 | 0.6444 |
| 0.8 | 1.5 | 0.5 | False | 0.0395 | 0.6213 |
| 0.8 | 0.5 | 0.5 | False | 0.2559 | 0.6444 |
| 2.0 | 1.5 | 1.5 | False | 0.3199 | 0.6374 |
| 2.0 | 0.5 | 1.5 | False | 0.5831 | 0.6503 |
| 0.8 | 1.5 | 1.5 | False | 0.4751 | 0.6449 |
| 0.8 | 0.5 | 1.5 | False | 0.5831 | 0.6503 |
| 2.0 | 1.5 | 0.5 | True | 0.001 | 0.5832 |
| 2.0 | 0.5 | 0.5 | True | 0.302 | 0.6386 |
| 0.8 | 1.5 | 0.5 | True | 0.0052 | 0.62 |
| 0.8 | 0.5 | 0.5 | True | 0.302 | 0.6386 |
| 2.0 | 1.5 | 1.5 | True | 0.3033 | 0.6359 |
| 2.0 | 0.5 | 1.5 | True | 0.584 | 0.6447 |
| 0.8 | 1.5 | 1.5 | True | 0.4836 | 0.6396 |
| 0.8 | 0.5 | 1.5 | True | 0.584 | 0.6447 |
| 2.0 | 1.5 | 1.0 | False | 0.3225 | 0.3879 |
| 2.0 | 1.5 | 1.0 | False | 0.3225 | 0.5849 |

The rotation law (`JackalDriver.RotationCommand`) settles in 24 of 24 cases (45, 90, 180 and -90 degrees on grounds 0.6 and 2.0, wheels 0.3, 1.0 and 1.5); largest final error 1.967 degrees.

## Turning in place past a threshold (JackalDoorwayTurnTests) against r1's three patch-friction launches

| scenario | floor | threshold | corner past the far edge | flipped (r1, of 3 → r2) | max yaw rate °/s (r1 → r2) | steps with a rear wheel airborne (r1 → r2) | min up_y (r1 → r2) |
|---|---|---|---|---|---|---|---|
| single_corner | box | 0.0 cm | 0.1 m | 0 → 0 | 62.1 → 68.7 | 0 → 0 | 1.0 → 0.9999 |
| single_corner | box | 0.0 cm | 0.2 m | 0 → 0 | 58.7 → 59.1 | 0 → 0 | 0.9999 → 0.9999 |
| single_corner | box | 0.0 cm | 0.4 m | 0 → 0 | 61.5 → 57.6 | 0 → 0 | 0.9999 → 0.9999 |
| single_corner | box | 0.0 cm | 0.8 m | 0 → 0 | 62.0 → 57.0 | 0 → 0 | 0.9999 → 0.9999 |
| single_corner | box | 1.5 cm | 0.1 m | 0 → 0 | 94.5 → 63.3 | 0 → 0 | 0.9961 → 0.9981 |
| single_corner | box | 1.5 cm | 0.2 m | 0 → 0 | 74.2 → 69.4 | 0 → 0 | 0.9974 → 0.9977 |
| single_corner | box | 1.5 cm | 0.4 m | 0 → 0 | 67.0 → 57.6 | 0 → 0 | 0.9979 → 0.998 |
| single_corner | box | 1.5 cm | 0.8 m | 0 → 0 | 62.4 → 58.1 | 0 → 0 | 0.9975 → 0.9981 |
| single_corner | box | 3.0 cm | 0.1 m | 0 → 0 | 105.3 → 68.1 | 0 → 12 | 0.9913 → 0.9922 |
| single_corner | box | 3.0 cm | 0.2 m | 0 → 0 | 72.4 → 72.9 | 58 → 99 | 0.9802 → 0.9861 |
| single_corner | box | 3.0 cm | 0.4 m | 0 → 0 | 65.3 → 57.7 | 0 → 0 | 0.9864 → 0.9855 |
| single_corner | box | 3.0 cm | 0.8 m | 0 → 0 | 58.9 → 64.1 | 3 → 0 | 0.9808 → 0.9902 |
| single_corner | box | 5.0 cm | 0.1 m | 0 → 0 | 84.1 → 67.0 | 1 → 0 | 0.9726 → 0.9753 |
| single_corner | box | 5.0 cm | 0.2 m | 0 → 0 | 68.9 → 73.8 | 46 → 108 | 0.9719 → 0.9741 |
| single_corner | box | 5.0 cm | 0.4 m | 0 → 0 | 63.6 → 60.4 | 0 → 0 | 0.976 → 0.9788 |
| single_corner | box | 5.0 cm | 0.8 m | 0 → 0 | 61.5 → 59.0 | 0 → 1 | 0.9773 → 0.9766 |
| single_corner | room_meshes | 0.0 cm | 0.1 m | 0 → 0 | 65.2 → 59.4 | 0 → 0 | 1.0 → 1.0 |
| single_corner | room_meshes | 0.0 cm | 0.2 m | 0 → 0 | 67.9 → 58.1 | 0 → 0 | 1.0 → 1.0 |
| single_corner | room_meshes | 0.0 cm | 0.4 m | 0 → 0 | 60.5 → 58.4 | 0 → 0 | 1.0 → 1.0 |
| single_corner | room_meshes | 0.0 cm | 0.8 m | 0 → 0 | 63.0 → 58.7 | 0 → 0 | 1.0 → 1.0 |
| single_corner | room_meshes | 1.5 cm | 0.1 m | 0 → 0 | 74.5 → 61.9 | 0 → 0 | 0.9982 → 0.9983 |
| single_corner | room_meshes | 1.5 cm | 0.2 m | 0 → 0 | 74.9 → 65.1 | 0 → 0 | 0.9983 → 0.9981 |
| single_corner | room_meshes | 1.5 cm | 0.4 m | 0 → 0 | 60.3 → 62.7 | 0 → 0 | 0.9983 → 0.9983 |
| single_corner | room_meshes | 1.5 cm | 0.8 m | 0 → 0 | 62.3 → 60.9 | 0 → 0 | 0.9983 → 0.9983 |
| single_corner | room_meshes | 3.0 cm | 0.1 m | 0 → 0 | 103.8 → 73.9 | 1 → 8 | 0.989 → 0.9914 |
| single_corner | room_meshes | 3.0 cm | 0.2 m | 0 → 0 | 82.9 → 73.3 | 56 → 91 | 0.9775 → 0.9843 |
| single_corner | room_meshes | 3.0 cm | 0.4 m | 0 → 0 | 66.0 → 60.6 | 0 → 0 | 0.9847 → 0.9874 |
| single_corner | room_meshes | 3.0 cm | 0.8 m | 0 → 0 | 67.3 → 60.9 | 0 → 0 | 0.9843 → 0.9874 |
| single_corner | room_meshes | 5.0 cm | 0.1 m | 0 → 0 | 85.1 → 66.4 | 2 → 7 | 0.9741 → 0.9761 |
| single_corner | room_meshes | 5.0 cm | 0.2 m | 0 → 0 | 76.2 → 63.5 | 51 → 85 | 0.9767 → 0.9775 |
| single_corner | room_meshes | 5.0 cm | 0.4 m | 0 → 0 | 60.8 → 57.9 | 0 → 0 | 0.9762 → 0.9786 |
| single_corner | room_meshes | 5.0 cm | 0.8 m | 0 → 0 | 66.1 → 57.5 | 0 → 0 | 0.9762 → 0.9798 |
| corner_chain | box | 0.0 cm | 0.0 m | 0 → 0 | 77.8 → 62.8 | 0 → 0 | 0.9999 → 0.9999 |
| corner_chain | box | 3.0 cm | 0.0 m | 0 → 0 | 79.0 → 68.3 | 72 → 49 | 0.9918 → 0.992 |
| corner_chain | room_meshes | 0.0 cm | 0.0 m | 0 → 0 | 74.3 → 75.3 | 0 → 0 | 1.0 → 0.9999 |
| corner_chain | room_meshes | 3.0 cm | 0.0 m | 0 → 0 | 79.0 → 66.9 | 55 → 26 | 0.9927 → 0.9931 |
