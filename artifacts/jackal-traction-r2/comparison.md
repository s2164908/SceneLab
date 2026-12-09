| run | seed | patch: hard failures | improved: hard failures | arrival s (patch → improved) | stuck s | in-place turns, mean deg/s (patch → improved) | at the threshold | min up_y |
|---|---|---|---|---|---|---|---|---|
| apt rev2 cart_parks | 11 | H.dyn_arrival, H.dyn_stuck, H.dyn_tipover, OB-MOVE | H.dyn_arrival, H.dyn_stuck, H.dyn_tipover | None → None | 26.0 → 24.88 | - → - | - → - | -1.0 → -1.0 |
| apt rev2 cart_parks | 22 | H.dyn_arrival, H.dyn_stuck, H.dyn_tipover, OB-MOVE | H.dyn_arrival, H.dyn_stuck, H.dyn_tipover, OB-MOVE | None → None | 25.94 → 25.82 | - → - | - → - | -1.0 → -1.0 |
| apt rev2 cart_parks | 33 | H.dyn_arrival, H.dyn_stuck, H.dyn_tipover, OB-MOVE | H.dyn_arrival, H.dyn_stuck, H.dyn_tipover | None → None | 25.8 → 25.48 | - → - | - → - | -1.0 → -1.0 |
| apt ref | 11 | none | none | 7.04 → 7.08 | 0.06 → 0.06 | - → - | - → - | 0.9767 → 0.983 |
| apt ref | 22 | none | none | 7.6 → 7.64 | 0.06 → 0.06 | - → - | - → - | 0.9826 → 0.9824 |
| apt ref | 33 | none | none | 8.36 → 7.08 | 0.1 → 0.06 | - → - | - → - | 0.9855 → 0.9831 |
| apt var-cart_parks | 11 | none | none | 11.48 → 12.06 | 0.08 → 0.96 | 33.4/35.8/32.3 → 52.9/55.4 | - → - | 0.969 → 0.9821 |
| apt var-cart_parks | 22 | none | none | 12.96 → 12.34 | 0.08 → 0.98 | 45.7/57.6/36.3 → 51.8 | - → - | 0.9789 → 0.9595 |
| apt var-cart_parks | 33 | none | none | 11.62 → 12.78 | 0.12 → 0.84 | 47.3 → 53.2/51.5 | - → - | 0.983 → 0.9829 |
| apt var-store_route | 11 | none | none | 18.86 → 14.8 | 0.16 → 0.5 | 41.0/57.8/30.5 → 47.7/35.8/45.1 | 57.8°/s rear-air 0.04 s → 35.8°/s rear-air 0.14 s | 0.9531 → 0.9888 |
| apt var-store_route | 22 | none | none | 16.18 → 16.4 | 0.1 → 0.84 | 41.9/53.6/37.4 → 50.4/48.6 | 53.6°/s rear-air 0.02 s → - | 0.9747 → 0.9787 |
| apt var-store_route | 33 | none | none | 15.38 → 19.38 | 0.14 → 1.02 | 35.0/43.0/38.0 → 52.3/41.9/46.8/46.6 | - → - | 0.987 → 0.9818 |
| apt apt-d10a-seeded | 11 | H.dyn_arrival, H.dyn_stuck, H.dyn_tipover | H.dyn_arrival, H.dyn_stuck, H.dyn_tipover | None → None | 23.08 → 23.84 | - → - | - → - | -1.0 → -1.0 |
| apt apt-d10a-seeded | 22 | H.dyn_arrival, H.dyn_robot_penetration, H.dyn_stuck, H.dyn_tipover, OB-PROX | H.dyn_arrival, H.dyn_robot_penetration, H.dyn_stuck, H.dyn_tipover, OB-PROX | None → None | 16.28 → 24.6 | - → - | - → - | -1.0 → -1.0 |
| apt apt-d10a-seeded | 33 | H.dyn_arrival, H.dyn_stuck, H.dyn_tipover | H.dyn_arrival, H.dyn_stuck, H.dyn_tipover | None → None | 24.02 → 22.68 | - → - | - → - | -1.0 → -1.0 |
| apt apt-d10a-control | 11 | none | none | 7.08 → 7.1 | 0.06 → 0.06 | - → - | - → - | 0.9362 → 0.9362 |
| apt apt-d10a-control | 22 | none | none | 7.62 → 7.66 | 0.06 → 0.06 | - → - | - → - | 0.9346 → 0.9363 |
| apt apt-d10a-control | 33 | none | none | 8.2 → 8.22 | 0.06 → 0.06 | - → - | - → - | 0.9349 → 0.9365 |
| apt apt-d10b-seeded | 11 | H.dyn_stuck | H.dyn_arrival | 12.1 → None | 12.02 → 0.46 | - → 51.7 | - → - | 0.9638 → 0.9932 |
| apt apt-d10b-seeded | 22 | H.dyn_stuck | H.dyn_arrival | 12.9 → None | 11.3 → 0.22 | 46.4 → - | - → - | 0.9623 → 0.9642 |
| apt apt-d10b-seeded | 33 | H.dyn_arrival | H.dyn_arrival | None → None | 0.26 → 2.52 | - → 53.5/55.5 | - → - | 0.9922 → 0.9641 |
| apt var-ramp15 | 11 | none | none | 7.02 → 7.06 | 0.06 → 0.06 | - → - | - → - | 0.9592 → 0.9609 |
| apt var-ramp15 | 22 | none | none | 7.54 → 7.6 | 0.06 → 0.06 | - → - | - → - | 0.9622 → 0.9511 |
| apt var-ramp15 | 33 | none | none | 8.32 → 7.06 | 0.12 → 0.06 | - → - | - → - | 0.9607 → 0.9587 |
| yard ref | 11 | none | none | 24.9 → 24.94 | 0.82 → 0.98 | 50.0/51.1 → 50.8/49.3 | - → - | 0.98 → 0.9793 |
| yard ref | 22 | none | none | 24.9 → 24.92 | 0.52 → 0.98 | 51.5/51.3 → 51.2/51.3 | - → - | 0.9788 → 0.9779 |
| yard ref | 33 | none | none | 24.92 → 24.9 | 0.82 → 0.92 | 50.5/52.5 → 52.0/49.5 | - → - | 0.9777 → 0.9786 |
| yard yard-rr6-seeded | 11 | none | H.dyn_arrival, OB-MOVE, OB-PROX | 23.46 → None | 0.86 → 0.36 | 50.4/49.0 → - | - → - | 0.981 → 0.9995 |
| yard yard-rr6-seeded | 22 | none | H.dyn_arrival, OB-MOVE, OB-PROX | 23.52 → None | 0.86 → 0.26 | 51.7/51.9 → - | - → - | 0.9806 → 0.9985 |
| yard yard-rr6-seeded | 33 | none | H.dyn_arrival, OB-MOVE, OB-PROX | 23.48 → None | 0.88 → 0.42 | 53.7/52.3 → - | - → - | 0.9806 → 0.9997 |
| yard var-ramp10 | 11 | none | none | 23.0 → 23.08 | 0.98 → 0.96 | 50.2/50.0 → 52.1/55.1 | - → - | 0.9803 → 0.9789 |
| yard var-ramp10 | 22 | none | none | 22.2 → 23.04 | 0.86 → 0.96 | 51.4 → 52.1/43.5 | - → - | 0.9809 → 0.9788 |
| yard var-ramp10 | 33 | none | none | 23.0 → 23.06 | 0.84 → 0.98 | 51.1/53.7 → 50.7/55.3 | - → - | 0.9803 → 0.9778 |
| yard yard-d10b-seeded | 11 | H.dyn_arrival | H.dyn_arrival, OB-MOVE, OB-PROX | None → None | 0.92 → 0.46 | 51.3/47.0 → 18.1 | - → - | 0.9647 → 0.9964 |
| yard yard-d10b-seeded | 22 | H.dyn_arrival | H.dyn_arrival, OB-MOVE, OB-PROX | None → None | 0.92 → 0.16 | 48.4/48.6 → - | - → - | 0.9647 → 0.9984 |
| yard yard-d10b-seeded | 33 | H.dyn_arrival | H.dyn_arrival, OB-MOVE, OB-PROX | None → None | 0.88 → 0.32 | 50.8/52.7 → - | - → - | 0.9645 → 0.9989 |
| yard var-ramp15 | 11 | none | none | 23.04 → 23.16 | 0.94 → 0.98 | 50.2/53.4 → 51.0/46.8 | - → - | 0.9637 → 0.9638 |
| yard var-ramp15 | 22 | none | none | 23.08 → 23.06 | 0.58 → 0.94 | 50.7/54.7 → 51.9/46.5 | - → - | 0.9641 → 0.964 |
| yard var-ramp15 | 33 | none | none | 23.06 → 23.16 | 0.4 → 0.94 | 50.2/53.3 → 50.5/46.1 | - → - | 0.9636 → 0.9638 |
