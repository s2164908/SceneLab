## apartment-canonical (against `fixtures/v2/goals/apartment_canonical.json`)

- **relations**: `{"only_compiled": [], "only_hand_written": ["near:chair_01:table_01", "on:mug_01:table_01"]}`
- **dynamic_requirements**: `{"only_compiled": ["shadow_visible:jackal_0"], "only_hand_written": []}`
- **protected_ids**: `{"only_compiled": [], "only_hand_written": ["thr_kitchen"]}`
- **required_views**: `{"only_compiled": [], "only_hand_written": ["chase", "room_fixed"]}`
- **protected_feature_ranges**: `{"compiled": {}, "hand_written": {"thr_kitchen": {"max": 0.05, "min": 0.0}}}`
- **obligations**: `{"OB-PROX:thr_kitchen": {"compiled": null, "hand_written": {"max_distance_m": 0.0, "min_count": 1, "robot_id": "jackal_0"}}, "OB-ROBOT:jackal_0": {"compiled": {"goal_region": {"max_x": 6.25, "max_z": 1.75, "min_x": 5.75, "min_z": 1.25}, "payload_required": true, "prefab_id": "jackal_ab_v1", "start_region": {"max_x": 1.5, "max_z": 2.0, "min_x": 0.5, "min_z": 1.0}}, "hand_written": {"goal_region": {"max_x": 6.5, "max_z": 2.0, "min_x": 5.5, "min_z": 1.0}, "payload_required": true, "prefab_id": "jackal_ab_v1", "start_region": {"max_x": 2.0, "max_z": 3.0, "min_x": 0.5, "min_z": 0.5}}}}`

## apartment-reference (against `catalogue/apartment_v1/reference/goal.json`)

- **hard_constraints**: `{"only_compiled": [], "only_hand_written": ["openings:west_window", "rooms:store"]}`
- **relations**: `{"only_compiled": [], "only_hand_written": ["on:mug_01:kitchen_table_01", "on:tv_01:tv_cabinet_01"]}`
- **dynamic_requirements**: `{"only_compiled": ["shadow_visible:jackal_0"], "only_hand_written": []}`
- **protected_ids**: `{"only_compiled": [], "only_hand_written": ["thr_living"]}`
- **required_views**: `{"only_compiled": [], "only_hand_written": ["chase", "room_fixed"]}`
- **protected_feature_ranges**: `{"compiled": {}, "hand_written": {"thr_living": {"max": 0.05, "min": 0.0}}}`
- **obligations**: `{"OB-PROX:thr_living": {"compiled": null, "hand_written": {"max_distance_m": 0.0, "min_count": 1, "robot_id": "jackal_0"}}, "OB-ROBOT:jackal_0": {"compiled": {"goal_region": {"max_x": 6.75, "max_z": 1.75, "min_x": 6.25, "min_z": 1.25}, "payload_required": true, "prefab_id": "jackal_ab_v1", "start_region": {"max_x": 1.5, "max_z": 2.0, "min_x": 0.5, "min_z": 1.0}}, "hand_written": {"goal_region": {"max_x": 7.0, "max_z": 2.0, "min_x": 6.0, "min_z": 1.0}, "payload_required": true, "prefab_id": "jackal_ab_v1", "start_region": {"max_x": 2.0, "max_z": 3.0, "min_x": 0.5, "min_z": 0.5}}}}`

## yard-canonical (against `fixtures/v2/goals/street_yard_canonical.json`)

- **hard_constraints**: `{"only_compiled": ["objects:gate_01", "zones:z_yard"], "only_hand_written": []}`
- **required_views**: `{"only_compiled": [], "only_hand_written": ["chase", "gate_fixed"]}`
- **protected_feature_ranges**: `{"compiled": {}, "hand_written": {"curb_1": {"max": 0.12, "min": 0.0}}}`
- **obligations**: `{"OB-MOVE:gate_01,pedestrian_01": {"compiled": {"robot_id": "hum_0"}, "hand_written": null}, "OB-MOVE:pedestrian_01": {"compiled": null, "hand_written": {"robot_id": "hum_0"}}, "OB-ROBOT:hum_0": {"compiled": {"goal_region": {"max_x": 6.25, "max_z": 10.25, "min_x": 5.75, "min_z": 9.75}, "payload_required": false, "prefab_id": "humanoid_kin_v1", "start_region": {"max_x": 1.5, "max_z": 1.5, "min_x": 0.5, "min_z": 0.5}}, "hand_written": {"goal_region": {"max_x": 6.5, "max_z": 10.5, "min_x": 5.5, "min_z": 9.5}, "payload_required": false, "prefab_id": "humanoid_kin_v1", "start_region": {"max_x": 1.5, "max_z": 1.5, "min_x": 0.5, "min_z": 0.5}}}}`

## yard-reference (against `catalogue/street_yard_v1/reference/goal.json`)

- **hard_constraints**: `{"only_compiled": ["zones:z_yard"], "only_hand_written": []}`
- **dynamic_requirements**: `{"only_compiled": ["shadow_visible:jackal_0"], "only_hand_written": []}`
- **required_views**: `{"only_compiled": [], "only_hand_written": ["chase", "gate_fixed"]}`
- **protected_feature_ranges**: `{"compiled": {}, "hand_written": {"curb_east": {"max": 0.08, "min": 0.0}, "curb_west": {"max": 0.08, "min": 0.0}}}`
- **obligations**: `{"OB-PROX:curb_east": {"compiled": {"max_distance_m": 0.0, "min_count": 1, "robot_id": "jackal_0"}, "hand_written": null}, "OB-ROBOT:jackal_0": {"compiled": {"goal_region": {"max_x": 14.25, "max_z": 14.25, "min_x": 13.75, "min_z": 13.75}, "payload_required": true, "prefab_id": "jackal_ab_v1", "start_region": {"max_x": 2.5, "max_z": 8.5, "min_x": 1.5, "min_z": 7.5}}, "hand_written": {"goal_region": {"max_x": 15.0, "max_z": 15.0, "min_x": 13.0, "min_z": 13.0}, "payload_required": true, "prefab_id": "jackal_ab_v1", "start_region": {"max_x": 3.0, "max_z": 9.0, "min_x": 1.0, "min_z": 7.0}}}}`

