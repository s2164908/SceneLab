| steps | class | n | median | 95th | 99th | max |
|---|---|---|---|---|---|---|
| moving (> 0.1 m/s), no contact | all | 3576 | 0.3 cm | 2.4 cm | 18.6 cm | 23.6 cm |
| moving (> 0.1 m/s), no contact | straight | 2435 | 0.2 cm | 1.8 cm | 20.7 cm | 23.6 cm |
| moving (> 0.1 m/s), no contact | corner | 1141 | 0.5 cm | 2.7 cm | 4.3 cm | 6.6 cm |
| moving (> 0.1 m/s), no contact | squeeze | 794 | 0.7 cm | 3.0 cm | 5.3 cm | 7.2 cm |
| the same, no mover within 1.5 m | all | 1035 | 0.2 cm | 1.4 cm | 2.9 cm | 4.2 cm |
| the same, no mover within 1.5 m | straight | 788 | 0.2 cm | 0.9 cm | 1.4 cm | 1.9 cm |
| the same, no mover within 1.5 m | corner | 247 | 0.6 cm | 2.8 cm | 3.7 cm | 4.2 cm |
| the same, no mover within 1.5 m | squeeze | 195 | 0.6 cm | 2.9 cm | 3.8 cm | 4.2 cm |
| every step, no contact | all | 4522 | 0.3 cm | 3.1 cm | 21.4 cm | 23.6 cm |
| every step, no contact | straight | 3183 | 0.2 cm | 3.1 cm | 21.7 cm | 23.6 cm |
| every step, no contact | corner | 1339 | 0.6 cm | 3.1 cm | 4.7 cm | 6.6 cm |
| every step, no contact | squeeze | 1032 | 0.7 cm | 3.2 cm | 5.4 cm | 7.2 cm |

| run | steps read | footprint to the nearest baked obstacle | where | centre to it | planned route to it | footprint to a solid the planner does not see | route clearance minus footprint clearance | steps touching (< 5 mm, of 0.02 s) | steps in contact (0.02 s, left out) | largest cross-track error (free, moving) | read up to the first tilt |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `diag-ref/var-store_route` | 1501 | 0.1401 m | wall:2 at 5.92 s | 0.3544 m | 0.3473 m | 0.0 m (26 steps touching) | 0.2072 m | 0 | 26 | 21.9 cm | 13.84 |
| `diag-store-route-nothr` | 1501 | 0.1406 m | wall:2 at 8.22 s | 0.351 m | 0.3473 m | 0.0 m (28 steps touching) | 0.2067 m | 0 | 27 | 21.2 cm | 14.84 |
| `flip-c1` | 1501 | 0.1411 m | wall:2 at 7.54 s | 0.3505 m | 0.3473 m | 0.0 m (22 steps touching) | 0.2062 m | 0 | 18 | 21.7 cm | 13.26 |
| `flip-c2` | 1501 | 0.1382 m | wall:2 at 5.9 s | 0.3506 m | 0.3473 m | 0.0 m (26 steps touching) | 0.209 m | 0 | 24 | 21.6 cm | 14.1 |
| `flip-c3` | 1501 | 0.139 m | wall:2 at 5.9 s | 0.352 m | 0.3473 m | 0.6194 m (0 steps touching) | 0.2083 m | 0 | 0 | 22.1 cm | 6.44 |
| `flip-v1` | 1501 | 0.1427 m | wall:2 at 8.24 s | 0.3539 m | 0.3473 m | 0.0 m (24 steps touching) | 0.2046 m | 0 | 24 | 21.8 cm | 15.3 |
| `flip-v2` | 1501 | 0.0852 m | wall:16 at 14.34 s | 0.3185 m | 0.3473 m | 0.0 m (296 steps touching) | 0.262 m | 0 | 754 | 21.5 cm | - |
| `flip-v3` | 1501 | 0.1427 m | wall:9 at 12.3 s | 0.3505 m | 0.3473 m | 0.0 m (28 steps touching) | 0.2046 m | 0 | 27 | 21.2 cm | 14.58 |
| `val-d5/unity-d5-seeded` | 1501 | 0.0735 m | armchair_01 at 4.62 s | 0.2833 m | 0.2923 m | 0.5834 m (0 steps touching) | 0.2188 m | 0 | 0 | 2.1 cm | - |
| `val-d5/var-chair_route` | 1501 | 0.1701 m | armchair_01 at 4.82 s | 0.3781 m | 0.3858 m | 0.5834 m (0 steps touching) | 0.2157 m | 0 | 0 | 2.2 cm | - |
| `val-d5b/apt-cal1-seeded` | 1501 | 0.0 m | wall:2 at 6.9 s | 0.2438 m | 0.3489 m | 0.5834 m (0 steps touching) | 0.3489 m | 55 | 141 | 3.7 cm | 7.96 |
| `val-d5b/unity-d5-seeded` | 1501 | 0.0772 m | armchair_01 at 4.62 s | 0.2853 m | 0.2923 m | 0.5834 m (0 steps touching) | 0.2151 m | 0 | 0 | 1.7 cm | - |
| `val-s1/apt-cal2-seeded` | 1501 | 0.2783 m | wall:2 at 2.68 s | 0.4941 m | 0.5 m | 0.5834 m (0 steps touching) | 0.2217 m | 0 | 0 | 1.5 cm | - |
| `val-s1/apt-cal3-seeded` | 1501 | None m | - at - s | None m | 0.3457 m | None m (0 steps touching) | None m | 0 | 0 | nan cm | 0.0 |
| `val-s1/apt-d15-seeded` | 1501 | 0.0 m | wall:2 at 6.44 s | 0.2387 m | 0.3489 m | 0.5835 m (0 steps touching) | 0.3489 m | 40 | 105 | 8.6 cm | 7.22 |
| `val-s1/apt-d6-seeded-on-the-reference-first-run` | 1501 | 0.2736 m | wall:2 at 2.68 s | 0.4921 m | 0.5 m | 0.5835 m (0 steps touching) | 0.2264 m | 0 | 0 | 1.9 cm | - |
| `val-s1/ref` | 1501 | 0.2795 m | wall:2 at 2.68 s | 0.4947 m | 0.5 m | 0.5834 m (0 steps touching) | 0.2205 m | 0 | 0 | 1.2 cm | - |
| `val-s2/apt-d10a-control` | 1501 | 0.2778 m | wall:2 at 2.68 s | 0.4923 m | 0.5 m | 0.5834 m (0 steps touching) | 0.2222 m | 0 | 0 | 1.5 cm | - |
| `val-s2/apt-d10a-seeded` | 1501 | 0.2764 m | wall:2 at 2.66 s | 0.4875 m | 0.5 m | 0.5834 m (0 steps touching) | 0.2236 m | 0 | 0 | 2.0 cm | 3.48 |
| `val-s2/apt-d10b-seeded` | 1501 | 0.2687 m | wall:2 at 2.68 s | 0.4905 m | 0.5 m | 0.5835 m (0 steps touching) | 0.2313 m | 0 | 0 | 3.0 cm | - |
| `val-s2/var-ramp15` | 1501 | 0.2706 m | wall:2 at 3.28 s | 0.4904 m | 0.5 m | 0.5834 m (0 steps touching) | 0.2294 m | 0 | 0 | 2.1 cm | - |
| `val-s2/var-ramp20` | 1501 | 0.2718 m | wall:2 at 2.68 s | 0.494 m | 0.5 m | 0.5835 m (0 steps touching) | 0.2282 m | 0 | 0 | 1.5 cm | 5.04 |
| `val-s2b/apt-d10a-control` | 1501 | 0.2763 m | wall:2 at 2.68 s | 0.4921 m | 0.5 m | 0.5835 m (0 steps touching) | 0.2237 m | 0 | 0 | 1.6 cm | - |
| `val-s2b/apt-d10a-seeded` | 1501 | 0.266 m | wall:2 at 2.66 s | 0.4793 m | 0.5 m | 0.5833 m (0 steps touching) | 0.234 m | 0 | 0 | 3.2 cm | 3.34 |
| `val-s2b/apt-d10b-seeded` | 1501 | 0.2665 m | wall:2 at 2.7 s | 0.4824 m | 0.5 m | 0.5834 m (0 steps touching) | 0.2335 m | 0 | 0 | 3.5 cm | - |
| `val-s2b/var-ramp15` | 1501 | 0.2766 m | wall:2 at 2.66 s | 0.4927 m | 0.5 m | 0.5835 m (0 steps touching) | 0.2234 m | 0 | 0 | 1.6 cm | - |
| `val-s2b/var-ramp20` | 1501 | 0.2801 m | wall:2 at 2.68 s | 0.495 m | 0.5 m | 0.5834 m (0 steps touching) | 0.2199 m | 0 | 0 | 1.2 cm | - |
| `val-s3a/apt-d4-seeded` | 1501 | 0.2078 m | wall:3 at 7.06 s | 0.4477 m | 0.4019 m | 0.6194 m (0 steps touching) | 0.1941 m | 0 | 22 | 22.9 cm | 7.44 |
| `val-s3a/var-cart_parks` | 1501 | 0.1474 m | living_shelves/0 at 10.98 s | 0.4081 m | 0.42 m | 0.3892 m (0 steps touching) | 0.2726 m | 0 | 0 | 2.1 cm | - |
| `val-s3a/var-store_route` | 1501 | 0.243 m | wall:4 at 20.4 s | 0.5469 m | 0.3879 m | 0.6194 m (0 steps touching) | 0.1449 m | 0 | 20 | 23.6 cm | - |
| `val-s3b/apt-d14-seeded` | 1501 | 0.2778 m | wall:2 at 2.68 s | 0.4937 m | 0.5 m | 0.5835 m (0 steps touching) | 0.2222 m | 0 | 0 | 1.4 cm | - |
| `val-s3b/apt-d3-seeded` | 1501 | 0.2801 m | wall:2 at 2.68 s | 0.495 m | 0.5 m | 0.5834 m (0 steps touching) | 0.2199 m | 0 | 0 | 1.2 cm | - |
| `val-s3b/apt-d4-seeded` | 1501 | 0.2921 m | wall:4 at 6.6 s | 0.5276 m | 0.5 m | 0.6194 m (0 steps touching) | 0.2079 m | 0 | 0 | 0.0 cm | 6.92 |
| `val-s3b/apt-d6-seeded` | 1501 | 0.2773 m | wall:2 at 2.68 s | 0.4939 m | 0.5 m | 0.5834 m (0 steps touching) | 0.2227 m | 0 | 4 | 1.4 cm | 4.7 |
| `val-s3b/var-store_route` | 1501 | 0.2396 m | wall:4 at 27.22 s | 0.5483 m | 0.3879 m | 0.6194 m (0 steps touching) | 0.1483 m | 0 | 4 | 6.0 cm | - |
| `val-s3c/apt-cal4-seeded` | 1501 | 0.2718 m | wall:2 at 2.68 s | 0.494 m | 0.5 m | 0.5835 m (0 steps touching) | 0.2282 m | 0 | 0 | 1.5 cm | - |
| `val-s3c/apt-d16-seeded` | 1501 | 0.2803 m | wall:2 at 2.68 s | 0.4944 m | 0.5 m | 0.5834 m (0 steps touching) | 0.2197 m | 0 | 0 | 1.2 cm | - |
| `val-s3c/apt-d4-seeded` | 1501 | 0.2915 m | wall:3 at 6.72 s | 0.5266 m | 0.5 m | 0.6194 m (0 steps touching) | 0.2085 m | 0 | 0 | 0.0 cm | 6.92 |
| `val-s3c/var-store_route` | 1501 | 0.1306 m | wall:2 at 22.7 s | 0.3411 m | 0.3473 m | 0.6194 m (0 steps touching) | 0.2167 m | 0 | 0 | 11.1 cm | - |
| `val-s3d/apt-d4-seeded` | 1501 | 0.2921 m | wall:3 at 4.34 s | 0.527 m | 0.5 m | 0.6194 m (0 steps touching) | 0.2079 m | 0 | 0 | 0.0 cm | 4.58 |
| `val-s3d/var-store_route` | 1501 | 0.1396 m | wall:16 at 28.4 s | 0.3554 m | 0.3473 m | 0.0 m (20 steps touching) | 0.2077 m | 0 | 28 | 21.5 cm | 28.46 |
| `val-s3e/apt-d4-seeded` | 1501 | 0.2919 m | wall:3 at 4.48 s | 0.528 m | 0.5 m | 0.6194 m (0 steps touching) | 0.2081 m | 0 | 1 | 0.0 cm | 4.56 |
| `val-s3e/var-store_route` | 1501 | 0.1409 m | wall:2 at 5.9 s | 0.3535 m | 0.3473 m | 0.6194 m (0 steps touching) | 0.2063 m | 0 | 0 | 21.8 cm | 6.36 |
