# Track G: compiled GoalSpecs against RA's template records (DRAFT)

46 of 46 prompts compiled. Record elements 1129, missing 64 (rate 0.057); compiled elements 1111, extra 48 (rate 0.043). Prompts with nothing missing: 18; with nothing extra: 19.

| Category | Record | Missing | Missing rate | Compiled | Extra | Extra rate |
|---|---|---|---|---|---|---|
| objects | 565 | 25 | 0.044 | 546 | 8 | 0.015 |
| relations | 153 | 27 | 0.176 | 151 | 25 | 0.166 |
| movers | 68 | 0 | 0.0 | 68 | 0 | 0.0 |
| close_pass | 92 | 10 | 0.109 | 95 | 13 | 0.137 |
| features | 26 | 0 | 0.0 | 26 | 0 | 0.0 |
| lights | 64 | 2 | 0.031 | 64 | 2 | 0.031 |
| shadow | 23 | 0 | 0.0 | 23 | 0 | 0.0 |
| robot | 138 | 0 | 0.0 | 138 | 0 | 0.0 |

Record relations whose wording the relation convention table never compiles (rows, pairs, opposite, walls...), not counted above: 20.

Sun pose: 39 compared, 31 within 15 degrees in both azimuth and elevation, median azimuth difference 5.0 degrees.

## DEV-AH-1

- parameter: relation near side_table_01 bed_single_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near armchair_01 floor_lamp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [90, 26], compiled [90.0, 20.0] (azimuth off 0.0, elevation off 6.0)

## DEV-AJ-1

- parameter: relation near bench_01 coat_rack_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near bin_01 bar_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [258, 25], compiled [260.0, 15.0] (azimuth off 2.0, elevation off 10.0)

## DEV-AJ-2

- no difference

## DEV-YH-1

- **missing objects**: workshop_01 (building_e)
- **missing relations**: near planter_01 workshop_01 ('planter box by the workshop')
- **extra relations**: near planter_box workshop
- sun: record [270, 19], compiled [270.0, 20.0] (azimuth off 0.0, elevation off 1.0)

## DEV-YH-2

- **extra relations**: near terrace offices
- parameter: relation near planter_01 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.85}
- parameter: relation near planter_02 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.85}
- parameter: relation near sign_01 light_01: record {'max_distance_m': 2.0}, compiled {'max_distance_m': 0.2}
- sun: record [85, 11], compiled [90.0, 10.0] (azimuth off 5.0, elevation off 1.0)

## DEV-YJ-1

- **missing objects**: shop_01 (building_a); house_01 (building_c)
- **missing relations**: near planter_01 shop_01 ('Outside the shop are a planter box')
- **extra relations**: near planter_box shop; near stop_sign shop; near bollard shop; near sedan street
- parameter: relation near bush_01 fence_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- sun: record [2, 70], compiled [180.0, 70.0] (azimuth off 178.0, elevation off 0.0)

## G-AH-01

- parameter: relation near chair_01 table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near chair_02 table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near chair_03 table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near chair_04 table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}

## G-AH-02

- **extra close_pass**: double_bed
- parameter: relation facing sofa_01 tv_01: record {'max_angle_deg': 25.0}, compiled {'max_angle_deg': 22.5}
- parameter: close pass min_count: record 2, compiled [3]
- sun: record [100, 17], compiled [90.0, 15.0] (azimuth off 10.0, elevation off 2.0)

## G-AH-03

- parameter: relation near bench_01 coat_rack_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near desk_chair_01 desk_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [268, 13], compiled [270.0, 15.0] (azimuth off 2.0, elevation off 2.0)

## G-AH-04

- **missing relations**: on box_02 box_01 ('pile of two cardboard boxes')
- parameter: relation facing lounge_chair_01 sofa_01: record {'max_angle_deg': 25.0}, compiled {'max_angle_deg': 22.5}
- parameter: relation facing lounge_chair_02 sofa_01: record {'max_angle_deg': 25.0}, compiled {'max_angle_deg': 22.5}

## G-AH-05

- **missing relations**: near planter_01 ramp_01 ('planter box beside the ramp')
- **missing close_pass**: armchair_01; planter_01
- **missing lights**: lamp_desk (point)
- **extra relations**: near desk_chair study_desk
- parameter: relation near chair_01 round_table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near chair_02 round_table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [320, 52], compiled [315.0, 35.0] (azimuth off 5.0, elevation off 17.0)

## G-AH-06

- parameter: relation near sofa_01 coffee_table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near armchair_01 coffee_table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [250, 22], compiled [270.0, 20.0] (azimuth off 20.0, elevation off 2.0)

## G-AH-07

- parameter: relation near chair_01 round_wood_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near chair_02 round_wood_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near stove_01 drawers_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [70, 37], compiled [90.0, 30.0] (azimuth off 20.0, elevation off 7.0)

## G-AH-08

- **missing objects**: floor_lamp_01 (lamp_round_floor)
- **missing relations**: near armchair_01 floor_lamp_01 ('armchair beside the reading lamp')
- **extra objects**: reading_lamp (lamp_square_table)
- **extra relations**: near armchair reading_lamp
- parameter: relation near plant_01 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near coffee_table_01 sofa_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}

## G-AH-09

- **missing relations**: near desk_chair_01 desk_01 ('desk with a desk chair')
- parameter: relation near bookshelf_01 bookcase_wide_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.3}
- parameter: relation near box_01 box_02: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [85, 9], compiled [90.0, 15.0] (azimuth off 5.0, elevation off 6.0)

## G-AH-10

- **missing close_pass**: bar_01; bin_01
- **extra lights**: floor_lamp_light
- parameter: relation facing sofa_01 tv_01: record {'max_angle_deg': 25.0}, compiled {'max_angle_deg': 22.5}
- parameter: relation near floor_lamp_01 sofa_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [245, 24], compiled [255.0, 18.0] (azimuth off 10.0, elevation off 6.0)

## G-AJ-01

- parameter: relation facing sofa_01 tv_01: record {'max_angle_deg': 25.0}, compiled {'max_angle_deg': 22.5}
- parameter: relation near floor_lamp_01 sofa_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [95, 22], compiled [90.0, 15.0] (azimuth off 5.0, elevation off 7.0)

## G-AJ-02

- parameter: relation near stove_01 cabinet_02: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation facing bar_01 stove_01: record {'max_angle_deg': 25.0}, compiled {'max_angle_deg': 22.5}

## G-AJ-03

- sun: record [358, 55], compiled [0.0, 60.0] (azimuth off 2.0, elevation off 5.0)
- no difference

## G-AJ-04

- **extra relations**: near coat_rack hall_door_leaf
- parameter: relation near chair_01 table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near chair_02 table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near bin_01 bar_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [262, 16], compiled [255.0, 15.0] (azimuth off 7.0, elevation off 1.0)

## G-AJ-05

- **extra relations**: near jackal_0 fridge
- parameter: relation near stove_01 drawers_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near box_01 box_02: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [80, 25], compiled [90.0, 30.0] (azimuth off 10.0, elevation off 5.0)

## G-AJ-06

- **missing objects**: floor_lamp_01 (lamp_round_floor)
- **extra relations**: facing lounge_chair_2 television
- parameter: relation facing sofa_01 tv_01: record {'max_angle_deg': 25.0}, compiled {'max_angle_deg': 22.5}
- parameter: relation facing lounge_chair_01 tv_01: record {'max_angle_deg': 25.0}, compiled {'max_angle_deg': 22.5}

## G-AJ-07

- **missing objects**: desk_lamp_01 (lamp_square_table)
- **missing relations**: on desk_lamp_01 desk_01 ('lamp on the desk')
- **extra relations**: on desk_lamp desk
- **extra lights**: study_spot
- parameter: relation near desk_chair_01 desk_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near planter_01 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near plant_01 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [75, 8], compiled [90.0, 10.0] (azimuth off 15.0, elevation off 2.0)

## G-AJ-08

- **missing lights**: lamp_floor (point)
- **extra relations**: near upper_cabinet base_cabinet_1
- parameter: relation near upper_01 cabinet_02: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.3}
- parameter: relation near chair_01 round_table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near chair_02 round_table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near chair_03 round_table_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near coffee_table_01 sofa_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [255, 18], compiled [270.0, 20.0] (azimuth off 15.0, elevation off 2.0)

## G-AJ-09

- parameter: relation near armchair_01 round_wood_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near rug_01 sofa_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near plant_01 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- sun: record [50, 40], compiled [45.0, 35.0] (azimuth off 5.0, elevation off 5.0)

## G-AJ-10

- **missing objects**: bed_lamp_01 (lamp_square_table)
- **missing relations**: on bed_lamp_01 side_table_01 ('lamp on the side table')
- parameter: relation near side_table_01 bed_single_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}
- parameter: relation near desk_chair_01 desk_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.3}

## G-YH-01

- **extra relations**: near dumpster gate
- parameter: relation near log_01 tree_01: record {'max_distance_m': 2.0}, compiled {'max_distance_m': 0.2}
- parameter: relation near crate_01 dumpster_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: relation near crate_02 dumpster_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: relation near planter_01 bush_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: relation near rock_01 log_01: record {'max_distance_m': 2.0}, compiled {'max_distance_m': 0.2}
- sun: record [82, 6], compiled [90.0, 5.0] (azimuth off 8.0, elevation off 1.0)

## G-YH-02

- **missing objects**: cafe_01 (building_e)
- **missing relations**: near planter_01 cafe_01 ('Outside the café are two planter boxes'); near planter_02 cafe_01 ('Outside the café are two planter boxes')
- parameter: relation near bollard_01 tl_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: relation near bollard_02 tl_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- sun: record [265, 21], compiled [270.0, 15.0] (azimuth off 5.0, elevation off 6.0)

## G-YH-03

- **missing objects**: workshop_01 (building_a)
- **missing relations**: on crate_02 crate_01 ('stack of two crates'); near barrier_01 gate_01 ('construction barrier set out in front of the gate')
- **extra relations**: on crate_top crate_base
- **extra close_pass**: bush; crate_base; crate_top; planter_box; stump
- parameter: relation near bush_01 planter_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: close pass min_count: record 2, compiled [2, 7]
- sun: record [40, 36], compiled [45.0, 30.0] (azimuth off 5.0, elevation off 6.0)

## G-YH-04

- **missing objects**: tree_01 (tree_large)
- **missing relations**: on tree_01 planter_01 ('tall tree in a planter')
- **extra objects**: tree (tree_default,tree_simple,tree_cone)
- **extra relations**: on tree planter
- sun: record [272, 2], compiled [270.0, 0.0] (azimuth off 2.0, elevation off 2.0)

## G-YH-05

- **missing objects**: office_01 (building_f); tree_01 (tree_cone); bush_01 (bush_large)
- **missing close_pass**: sign_01; planter_01
- **extra objects**: bush (bush); tall_tree (tree_default,tree_simple)
- **extra relations**: near street_light ramp
- parameter: relation near sign_01 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- sun: record [8, 64], compiled [0.0, 70.0] (azimuth off 8.0, elevation off 6.0)

## G-YH-06

- **missing objects**: building_02 (building_d)
- **missing relations**: near cone_01 barrier_02 ('traffic cone in front of the barriers')
- **extra relations**: near traffic_cone barrier_a
- **extra close_pass**: building_row
- parameter: relation near barrier_01 barrier_02: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: close pass min_count: record 2, compiled [3]
- sun: record [120, 13], compiled [135.0, 15.0] (azimuth off 15.0, elevation off 2.0)

## G-YH-07

- **extra relations**: near park_rock park_tree
- parameter: relation near rock_01 stump_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: relation near planter_01 fence_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- sun: record [300, 42], compiled [315.0, 45.0] (azimuth off 15.0, elevation off 3.0)

## G-YH-08

- **extra close_pass**: crate_top
- parameter: relation near barrier_01 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- parameter: relation near barrier_02 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- parameter: relation near dumpster_01 fence_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- parameter: close pass min_count: record 2, compiled [3]
- sun: record [95, 5], compiled [90.0, 10.0] (azimuth off 5.0, elevation off 5.0)

## G-YH-09

- **missing objects**: fence_01 (fence_simple)
- **missing relations**: near car_01 fence_01 ('hatchback parked along the fence')
- **extra relations**: near hatchback plank_fence
- parameter: relation near crate_01 dumpster_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: relation near crate_02 dumpster_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- sun: record [238, 3], compiled [270.0, 3.0] (azimuth off 32.0, elevation off 0.0)

## G-YH-10

- **missing objects**: gate_01 (gate_leaf)
- **extra close_pass**: bush_a; bush_b; oak_tree
- parameter: relation near stump_01 log_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: close pass min_count: record 2, compiled [5]
- sun: record [50, 46], compiled [45.0, 35.0] (azimuth off 5.0, elevation off 11.0)

## G-YJ-01

- **missing relations**: near dumpster_01 shop_01 ('dumpster and two crates sit by the loading bay'); near crate_01 dumpster_01 ('dumpster and two crates sit by the loading bay')
- parameter: relation near light_01 sign_01: record {'max_distance_m': 2.0}, compiled {'max_distance_m': 0.85}
- sun: record [45, 55], compiled [45.0, 60.0] (azimuth off 0.0, elevation off 5.0)

## G-YJ-02

- **missing relations**: near truck_01 warehouse_01 ('truck is parked alongside the warehouse')
- **missing close_pass**: barrier_02
- **extra close_pass**: barrier_near
- parameter: relation near barrier_01 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- parameter: relation near barrier_02 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- sun: record [88, 7], compiled [90.0, 10.0] (azimuth off 2.0, elevation off 3.0)

## G-YJ-03

- **missing objects**: van_01 (van)
- **extra objects**: van (delivery_van)
- **extra relations**: near pedestrian jackal_0
- parameter: relation near rock_01 stump_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: relation near sedan_01 taxi_01: record {'max_distance_m': 5.0}, compiled {'max_distance_m': 3.05}
- sun: record [12, 72], compiled [180.0, 80.0] (azimuth off 168.0, elevation off 8.0)

## G-YJ-04

- **missing objects**: fence_01 (fence_1x3)
- **missing relations**: near dumpster_01 building_01 ('dumpster and a crate stand by the back door'); near crate_01 dumpster_01 ('dumpster and a crate stand by the back door')
- **extra objects**: yard_fence (any)
- parameter: relation near tree_01 gate_01: record {'max_distance_m': 2.0}, compiled {'max_distance_m': 0.2}
- sun: record [275, 12], compiled [270.0, 10.0] (azimuth off 5.0, elevation off 2.0)

## G-YJ-05

- **missing objects**: gate_01 (gate_leaf)
- **missing relations**: near barrier_01 gate_01 ('block off a work area beside the gate')
- parameter: relation near suv_01 curb_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- sun: record [92, 32], compiled [90.0, 30.0] (azimuth off 2.0, elevation off 2.0)

## G-YJ-06

- **missing objects**: tree_01 (tree_oak)
- **missing relations**: near tree_01 fence_01 ('tall tree and a bush by the long fence')
- **missing close_pass**: barrier_02
- **extra objects**: tree_1 (tree_default,tree_simple)
- **extra relations**: near tree_1 fence_1
- **extra close_pass**: barrier_1
- parameter: relation near truck_01 van_01: record {'max_distance_m': 3.0}, compiled {'max_distance_m': 1.55}
- parameter: relation near barrier_01 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- parameter: relation near barrier_02 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- parameter: relation near bush_01 fence_01: record {'max_distance_m': 2.0}, compiled {'max_distance_m': 0.2}
- sun: record [280, 4], compiled [270.0, 4.0] (azimuth off 10.0, elevation off 0.0)

## G-YJ-07

- **missing objects**: shop_01 (building_e)
- parameter: relation near stump_01 tree_01: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- parameter: relation near planter_01 ramp_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- parameter: relation near sign_01 light_01: record {'max_distance_m': 2.0}, compiled {'max_distance_m': 0.2}
- sun: record [315, 50], compiled [315.0, 60.0] (azimuth off 0.0, elevation off 10.0)

## G-YJ-08

- **missing objects**: house_01 (building_c); house_02 (building_f)
- parameter: relation near planter_01 fence_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- sun: record [290, 11], compiled [270.0, 15.0] (azimuth off 20.0, elevation off 4.0)

## G-YJ-09

- **missing objects**: bush_01 (bush)
- **missing relations**: near bush_01 tree_01 ('small tree with a bush at its foot'); near bollard_01 fence_01 ('bollards at its gateway'); near bollard_02 fence_01 ('bollards at its gateway')
- **extra objects**: garden_bush (any)
- **extra relations**: near garden_bush garden_tree
- parameter: relation near planter_01 planter_02: record {'max_distance_m': 1.5}, compiled {'max_distance_m': 0.2}
- sun: record [5, 48], compiled [0.0, 35.0] (azimuth off 5.0, elevation off 13.0)

## G-YJ-10

- **missing objects**: shop_01 (building_a)
- **missing relations**: on crate_02 crate_01 ('stack of two crates'); near planter_01 shop_01 ('planter box by its door')
- **missing close_pass**: dumpster_01; tl_01
- **extra relations**: on crate_top crate_bottom; near planter_box corner_shop
- parameter: relation near sedan_01 curb_02: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 0.2}
- sun: record [245, 9], compiled [270.0, 10.0] (azimuth off 25.0, elevation off 1.0)

