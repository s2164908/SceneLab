# S-BUOY, Jackal, final basis (lane D, 28 Oct 2026)

Three fresh launches of the canonical capability 7 job (seed 11) on `s31-d/jackal-forced` after lane C's arm-gravity fix
(int/stage31 2a2d2675): the wheeled as-built Jackal, 22.231 kg with every link weighing, buoyancy displacing the summed oriented
volume of every as-built collider (0.03256 m3; wheel meshes as their oriented local bounding boxes, see `unity_io_contract_v3.md`).
Only the forced-entry episode matters here; launch 1 is the full V3 suite, launches 2 and 3 run the episode test.

| launch | observed submerged fraction | offline prediction | dry distance at entry (m) |
|---|---|---|---|
| 1 | 0.68278 | 0.68287 | 17.85 |
| 2 | 0.68282 | 0.68287 | 17.86 |
| 3 | 0.68257 | 0.68287 | 17.85 |

Largest deviation 0.00030 (S-BUOY allows 0.03 absolute, ±3 %): met by a factor of about 98. `gravity_disabled_links` is empty; mass 22.231 kg = gravity-carrying mass 22.231 kg.

Honest limits: this is Unity's own measurement against the manifest prediction (the fractions are the same ratio of submerged to total displaced volume);
lane E's verifier recomputes the observed fraction from the chassis telemetry row and the manifest part table. The three launches are identical
to four decimals because the seed applies no perturbation yet (lane C is wiring it). Launch 1's PlayMode shows 2 failures, `CarSafetyTests.CapabilityNineReportsAConstrainedObstacleStop` and
`SCar1PhysicalLaneChangeTracksQuinticTarget`: lane A's vehicle tests, failing identically on a clean origin/int/stage31 32cc010f.
