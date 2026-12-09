# Capability 7 forced entry with a 15.5 kg carried payload (SCRIPTED, never counted)

Lane D, 28 Oct 2026. This is a scripted physical check of the DEC-68 sinking case, not a benchmark task:
`job.input.json` is the canonical s31-c7 scene with `actors[jackal].carried_payload_kg = 15.5` and the chassis
body mass raised to 37.731 kg by hand (no compile, no TaskTruth, no verify_v3 verdict).

Result (forced_entry episode metrics): after 17.89 m of dry driving the Jackal is fully submerged
(observed 1.0, predicted 1.0 = 33.931 kg gravity-carrying mass over 0.03256 m3 of collider volume, clamped)
and sinks: chassis origin y goes 0.064 -> -0.204 (t 16 s) -> -1.56 m (t 28 s). It has not reached the 4 m
lake bed by the end of the 30 s episode because the arm links currently have useGravity=false: the net
downward load is only 33.931 - 32.555 = 1.38 kg (terminal speed ~0.09 m/s). With arm gravity restored the
net load is 37.731 - 32.555 = 5.18 kg (terminal ~0.34 m/s), which reaches the bed in about 12 s.

Full V3 suite on this tree: EditMode 61/61; PlayMode 18 passed, 2 failed. The two failures
(CarSafetyTests.CapabilityNineReportsAConstrainedObstacleStop, SCar1PhysicalLaneChangeTracksQuinticTarget)
fail identically on a clean origin/int/stage31 32cc010f; they are lane A's vehicle tests.
