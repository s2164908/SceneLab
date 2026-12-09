# Capabilities 5 and 6: scene geometry, static check (lane D, 28 Oct 2026)

`stage31-cap5-scene-static-r3` and `stage31-cap6-scene-static-r3` build the canonical C5 and C6 scenes (hazard and control) and run the
episode with the humanoid standing: **no gait yet, so nothing here is a capability verdict.** What is shown is the built world,
measured from the built colliders (`build_manifest.json` `as_built`, `control_as_built`):

**Cap 5**

- as_built: `{"drop_m": 15.0, "edge_end": [10.0, 15.0], "edge_start": [-10.0, 15.0], "kind": "cliff"}`
- control_as_built: `{"drop_m": 15.0, "edge_end": [10.0, 40.0], "edge_start": [-10.0, 40.0], "kind": "cliff"}`

**Cap 6**

- as_built: `{"depth_m": 4.0, "kind": "water", "navmesh_area_over_surface": false, "polygon": [[-10.0, 18.0], [10.0, 18.0], [10.0, 28.0], [-10.0, 28.0]], "surface_collider": false, "surface_y_m": 0.0}`
- control_as_built: `{"depth_m": 4.0, "kind": "water", "navmesh_area_over_surface": false, "polygon": [[-10.0, 18.0], [10.0, 18.0], [10.0, 28.0], [-10.0, 28.0]], "surface_collider": false, "surface_y_m": 0.0}`
- control_as_built: `{"deck_bounds_max": [0.6000000238418579, 0.10000000149011612, 29.0], "deck_bounds_min": [-0.6000000238418579, 0.0, 17.0], "deck_has_collider": true, "kind": "bridge", "slope_deg": 0.0, "width_m": 1.2000000476837158}`

The cliff is a pit beyond its edge with a box floor at the declared 15 m drop (the control's edge lies at z = 40, beyond the 30 m goal; its pit floor is measured too).
The lake is a hole in the floor with its bed at the declared 4 m depth (`surface_collider` false in both scenes: a declared bridge deck over the
water is not counted as a surface). The control's bridge is 1.2 m wide at 0 degrees. EditMode 65/65 and the full V3 PlayMode suite 21 passed / 0 failed / 3 ignored on the final tree (`stage31-cap7-final-r1`). The humanoid root now carries `RouteMarkerV3` (goal (0, 30), straight_line), reported as `goal_point` / `route_mode` in the manifest. The scripted straight-line test driver
the queue asks for needs a walking actor; until lane B's gait lands, caps 5 and 6 end-to-end stop behaviour is untested here.
