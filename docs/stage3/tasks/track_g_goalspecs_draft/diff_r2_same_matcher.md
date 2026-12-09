# Track G: compiled GoalSpecs against RA's template records (DRAFT)

45 of 46 prompts compiled. Record elements 1102, missing 162 (rate 0.147); compiled elements 972, extra 41 (rate 0.042). Prompts with nothing missing: 1; with nothing extra: 25.

| Category | Record | Missing | Missing rate | Compiled | Extra | Extra rate |
|---|---|---|---|---|---|---|
| objects | 550 | 18 | 0.033 | 529 | 6 | 0.011 |
| relations | 149 | 121 | 0.812 | 32 | 4 | 0.125 |
| movers | 67 | 0 | 0.0 | 67 | 0 | 0.0 |
| close_pass | 90 | 11 | 0.122 | 110 | 31 | 0.282 |
| features | 26 | 0 | 0.0 | 26 | 0 | 0.0 |
| lights | 62 | 12 | 0.194 | 50 | 0 | 0.0 |
| shadow | 23 | 0 | 0.0 | 23 | 0 | 0.0 |
| robot | 135 | 0 | 0.0 | 135 | 0 | 0.0 |

Record relations whose wording the relation convention table never compiles (rows, pairs, opposite, walls...), not counted above: 19.

Sun pose: 39 compared, 30 within 15 degrees in both azimuth and elevation, median azimuth difference 5.0 degrees.

## DEV-AH-1

- **missing relations**: near side_table_01 bed_single_01 ('single bed with a side table'); near armchair_01 floor_lamp_01 ('armchair beside a floor lamp')
- sun: record [90, 26], compiled [90.0, 25.0] (azimuth off 0.0, elevation off 1.0)

## DEV-AJ-1

- **missing relations**: near bench_01 coat_rack_01 ('bench under a coat rack'); near bin_01 bar_01 ('trash can beside it')
- sun: record [258, 25], compiled [260.0, 20.0] (azimuth off 2.0, elevation off 5.0)

## DEV-AJ-2

- **missing lights**: spot_study (spot); lamp_floor (point)
- **extra close_pass**: lounge_chair_b
- parameter: close pass min_count: record 2, compiled [1]

## DEV-YH-1

- **missing objects**: workshop_01 (building_e)
- **missing relations**: near planter_01 workshop_01 ('planter box by the workshop')
- **extra close_pass**: crate_2; crate_3
- parameter: close pass min_count: record 2, compiled [1]
- sun: record [270, 19], compiled [270.0, 20.0] (azimuth off 0.0, elevation off 1.0)

## DEV-YH-2

- **missing relations**: near planter_01 ramp_01 ('planter boxes stand just past the ramp'); near planter_02 ramp_01 ('planter boxes stand just past the ramp'); near sign_01 light_01 ('warning sign next to a street light')
- sun: record [85, 11], compiled [90.0, 10.0] (azimuth off 5.0, elevation off 1.0)

## DEV-YJ-1

- **missing objects**: shop_01 (building_a); house_01 (building_c)
- **missing relations**: near planter_01 shop_01 ('Outside the shop are a planter box'); near bush_01 fence_01 ('bush along its suburban fence')
- sun: record [2, 70], compiled [180.0, 75.0] (azimuth off 178.0, elevation off 5.0)

## G-AH-01

- **missing relations**: near chair_01 table_01 ('four chairs stand around the long table'); near chair_02 table_01 ('four chairs stand around the long table'); near chair_03 table_01 ('four chairs stand around the long table'); near chair_04 table_01 ('four chairs stand around the long table')
- **missing lights**: spot_dining (spot); lamp_floor (point)

## G-AH-02

- **missing relations**: on bed_lamp_01 side_table_01 ('bedside table with a lamp'); facing sofa_01 tv_01 ('sofa facing the television'); on tv_01 tv_cabinet_01 ('television on its cabinet'); on coffee_table_01 rug_01 ('coffee table on the rectangular rug')
- **extra close_pass**: double_bed
- sun: record [100, 17], compiled [90.0, 15.0] (azimuth off 10.0, elevation off 2.0)

## G-AH-03

- **missing relations**: near bench_01 coat_rack_01 ('small bench next to a coat rack'); near desk_chair_01 desk_01 ('desk with its chair')
- sun: record [268, 13], compiled [270.0, 15.0] (azimuth off 2.0, elevation off 2.0)

## G-AH-04

- **missing relations**: facing lounge_chair_01 sofa_01 ('two lounge chairs facing it'); facing lounge_chair_02 sofa_01 ('two lounge chairs facing it'); on box_02 box_01 ('pile of two cardboard boxes')
- **missing lights**: spot_pendant (spot); spot_living (spot)
- **extra close_pass**: lounge_chair_b
- parameter: close pass min_count: record 2, compiled [1]

## G-AH-05

- **missing relations**: near chair_01 round_table_01 ('round table with two chairs'); near chair_02 round_table_01 ('round table with two chairs'); on tv_01 tv_cabinet_01 ('television on its cabinet'); on desk_lamp_01 desk_01 ('desk with a desk chair and a lamp'); near planter_01 ramp_01 ('planter box beside the ramp')
- **missing close_pass**: armchair_01; planter_01
- sun: record [320, 52], compiled [315.0, 35.0] (azimuth off 5.0, elevation off 17.0)

## G-AH-06

- **missing relations**: near sofa_01 coffee_table_01 ('long sofa and an armchair around a coffee table'); near armchair_01 coffee_table_01 ('long sofa and an armchair around a coffee table')
- sun: record [250, 22], compiled [270.0, 20.0] (azimuth off 20.0, elevation off 2.0)

## G-AH-07

- **missing relations**: near chair_01 round_wood_01 ('round wooden table with two chairs'); near chair_02 round_wood_01 ('round wooden table with two chairs'); near stove_01 drawers_01 ('stove next to a kitchen cabinet with drawers')
- sun: record [70, 37], compiled [95.0, 35.0] (azimuth off 25.0, elevation off 2.0)

## G-AH-08

- **missing relations**: near plant_01 ramp_01 ('potted plant stands beside the ramp'); near armchair_01 floor_lamp_01 ('armchair beside the reading lamp'); near coffee_table_01 sofa_01 ('coffee table in front of it')

## G-AH-09

- **missing relations**: near desk_chair_01 desk_01 ('desk with a desk chair'); near bookshelf_01 bookcase_wide_01 ('worn bookshelf next to a wide closed bookcase'); on bed_lamp_01 side_table_01 ('side table with a lamp on it'); near box_01 box_02 ('two open cardboard boxes side by side')
- **missing lights**: spot_hallway (spot)
- sun: record [85, 9], compiled [90.0, 10.0] (azimuth off 5.0, elevation off 1.0)

## G-AH-10

- **missing close_pass**: bar_01; bin_01
- **extra relations**: near cleaning_cart kitchen_bar; near cleaning_cart trash_can
- **extra close_pass**: kitchen_stove
- parameter: relation facing sofa_01 tv_01: record {'max_angle_deg': 25.0}, compiled {'max_angle_deg': 30.0}
- parameter: relation near floor_lamp_01 sofa_01: record {'max_distance_m': 1.0}, compiled {'max_distance_m': 1.5}
- sun: record [245, 24], compiled [270.0, 20.0] (azimuth off 25.0, elevation off 4.0)

## G-AJ-01

- **missing relations**: facing sofa_01 tv_01 ('sofa faces the television'); near floor_lamp_01 sofa_01 ('floor lamp sits beside the sofa')
- sun: record [95, 22], compiled [90.0, 15.0] (azimuth off 5.0, elevation off 7.0)

## G-AJ-02

- **missing relations**: near stove_01 cabinet_02 ('stove beside them'); facing bar_01 stove_01 ('kitchen bar facing the stove')
- **missing lights**: spot_pendant (spot); spot_hallway (spot)

## G-AJ-03

- sun: record [358, 55], compiled [0.0, 65.0] (azimuth off 2.0, elevation off 10.0)
- no difference

## G-AJ-04

- **missing relations**: near chair_01 table_01 ('chair stands at each end of the table'); near chair_02 table_01 ('chair stands at each end of the table'); near bin_01 bar_01 ('trash can next to it')
- sun: record [262, 16], compiled [265.0, 12.0] (azimuth off 3.0, elevation off 4.0)

## G-AJ-05

- **missing relations**: near stove_01 drawers_01 ('stove next to a kitchen cabinet with drawers'); near box_01 box_02 ('sit side by side')
- sun: record [80, 25], compiled [90.0, 30.0] (azimuth off 10.0, elevation off 5.0)

## G-AJ-06

- **not compiled**: no compiled GoalSpec

## G-AJ-07

- **missing relations**: near desk_chair_01 desk_01 ('desk with its chair'); near planter_01 ramp_01 ('planter box stands on one side of the ramp'); near plant_01 ramp_01 ('potted plant on the other')
- sun: record [75, 8], compiled [90.0, 10.0] (azimuth off 15.0, elevation off 2.0)

## G-AJ-08

- **missing relations**: near upper_01 cabinet_02 ('upper cabinet above them'); near chair_01 round_table_01 ('round table with three chairs around it'); near chair_02 round_table_01 ('round table with three chairs around it'); near chair_03 round_table_01 ('round table with three chairs around it'); near coffee_table_01 sofa_01 ('coffee table in front of a long sofa')
- **missing lights**: lamp_floor (point)
- **extra close_pass**: dining_chair_2; dining_chair_3
- parameter: close pass min_count: record 2, compiled [1]
- sun: record [255, 18], compiled [270.0, 20.0] (azimuth off 15.0, elevation off 2.0)

## G-AJ-09

- **missing relations**: near armchair_01 round_wood_01 ('armchair beside a round wooden table'); near rug_01 sofa_01 ('lounge sofa with a rectangular rug in front of it'); near plant_01 ramp_01 ('potted plant beside the ramp')
- sun: record [50, 40], compiled [45.0, 35.0] (azimuth off 5.0, elevation off 5.0)

## G-AJ-10

- **missing relations**: near side_table_01 bed_single_01 ('single bed with a side table beside it'); on bed_lamp_01 side_table_01 ('lamp on the side table'); on box_02 box_01 ('pile of three closed cardboard boxes'); on box_03 box_02 ('pile of three closed cardboard boxes'); near desk_chair_01 desk_01 ('desk chair pulled up to it')
- **missing lights**: lamp_bedside (point); spot_hall (spot)

## G-YH-01

- **missing relations**: near log_01 tree_01 ('log seat under the oak tree'); near crate_01 dumpster_01 ('dumpster with two crates beside it'); near crate_02 dumpster_01 ('dumpster with two crates beside it'); near planter_01 bush_01 ('planter box next to a bush'); near rock_01 log_01 ('large rock lies by the log seat')
- **missing close_pass**: crate_01; planter_01
- sun: record [82, 6], compiled [90.0, 5.0] (azimuth off 8.0, elevation off 1.0)

## G-YH-02

- **missing objects**: cafe_01 (building_e)
- **missing relations**: near planter_01 cafe_01 ('Outside the café are two planter boxes'); near planter_02 cafe_01 ('Outside the café are two planter boxes'); near bollard_01 tl_01 ('two bollards beside the traffic light'); near bollard_02 tl_01 ('two bollards beside the traffic light')
- sun: record [265, 21], compiled [270.0, 20.0] (azimuth off 5.0, elevation off 1.0)

## G-YH-03

- **missing objects**: workshop_01 (building_a)
- **missing relations**: on crate_02 crate_01 ('stack of two crates'); near bush_01 planter_01 ('planter box with a bush beside it'); near barrier_01 gate_01 ('construction barrier set out in front of the gate')
- **extra close_pass**: crate_a; crate_b; planter_box; stump
- parameter: close pass min_count: record 2, compiled [6]
- sun: record [40, 36], compiled [45.0, 35.0] (azimuth off 5.0, elevation off 1.0)

## G-YH-04

- **missing objects**: tree_01 (tree_large)
- **missing relations**: on tree_01 planter_01 ('tall tree in a planter')
- **extra objects**: tree_tall (tree_default,tree_simple,tree_oak)
- **extra close_pass**: cone_2; cone_3
- parameter: close pass min_count: record 2, compiled [1]
- sun: record [272, 2], compiled [270.0, 0.0] (azimuth off 2.0, elevation off 2.0)

## G-YH-05

- **missing objects**: tree_01 (tree_cone)
- **missing relations**: near sign_01 ramp_01 ('warning sign beside the ramp')
- **missing close_pass**: sign_01; planter_01
- **extra objects**: tall_tree (tree_default,tree_simple)
- **extra close_pass**: tall_tree
- sun: record [8, 64], compiled [0.0, 70.0] (azimuth off 8.0, elevation off 6.0)

## G-YH-06

- **missing objects**: building_02 (building_d)
- **missing relations**: near barrier_01 barrier_02 ('two construction barriers side by side'); near cone_01 barrier_02 ('traffic cone in front of the barriers')
- **extra relations**: between hum_0 dumpster_1
- **extra close_pass**: building_row
- sun: record [120, 13], compiled [135.0, 15.0] (azimuth off 15.0, elevation off 2.0)

## G-YH-07

- **missing objects**: tree_01 (tree_simple)
- **missing relations**: near rock_01 stump_01 ('small rock beside a stump'); near planter_01 fence_01 ("planter box by the house's suburban fence")
- **extra objects**: park_tree (any)
- sun: record [300, 42], compiled [315.0, 40.0] (azimuth off 15.0, elevation off 2.0)

## G-YH-08

- **missing objects**: crate_02 (crate)
- **missing relations**: near barrier_01 ramp_01 ('construction barriers line the sides of the ramp'); near barrier_02 ramp_01 ('construction barriers line the sides of the ramp'); on crate_02 crate_01 ('stack of crates'); near dumpster_01 fence_01 ('dumpster by the back fence')
- **extra close_pass**: barrier_b
- parameter: close pass min_count: record 2, compiled [1]
- sun: record [95, 5], compiled [90.0, 5.0] (azimuth off 5.0, elevation off 0.0)

## G-YH-09

- **missing objects**: house_01 (building_c); fence_01 (fence_simple)
- **missing relations**: near car_01 fence_01 ('hatchback parked along the fence'); near crate_01 dumpster_01 ('dumpster with two crates beside it'); near crate_02 dumpster_01 ('dumpster with two crates beside it')
- sun: record [238, 3], compiled [270.0, 2.0] (azimuth off 32.0, elevation off 1.0)

## G-YH-10

- **missing objects**: gate_01 (gate_leaf)
- **missing relations**: near stump_01 log_01 ('log with a stump beside it')
- **extra close_pass**: bush_a; bush_b; oak_tree; stump
- parameter: close pass min_count: record 2, compiled [6]
- sun: record [50, 46], compiled [45.0, 35.0] (azimuth off 5.0, elevation off 11.0)

## G-YJ-01

- **missing relations**: near dumpster_01 shop_01 ('dumpster and two crates sit by the loading bay'); near crate_01 dumpster_01 ('dumpster and two crates sit by the loading bay'); near light_01 sign_01 ('stand together at the corner')
- **extra relations**: between jackal_0 dumpster
- sun: record [45, 55], compiled [45.0, 60.0] (azimuth off 0.0, elevation off 5.0)

## G-YJ-02

- **missing relations**: near truck_01 warehouse_01 ('truck is parked alongside the warehouse'); near barrier_01 ramp_01 ('two construction barriers stand along the side of the ramp'); near barrier_02 ramp_01 ('two construction barriers stand along the side of the ramp')
- **missing close_pass**: barrier_02
- **extra close_pass**: barrier_near
- sun: record [88, 7], compiled [90.0, 10.0] (azimuth off 2.0, elevation off 3.0)

## G-YJ-03

- **missing objects**: van_01 (van)
- **missing relations**: on tree_01 planter_01 ('a tree in each'); on tree_02 planter_02 ('a tree in each'); near rock_01 stump_01 ('small rock beside a stump'); near sedan_01 taxi_01 ('parked nose to tail')
- **extra objects**: van_1 (delivery_van)
- **extra close_pass**: planter_2
- parameter: close pass min_count: record 2, compiled [1]
- sun: record [12, 72], compiled [180.0, 80.0] (azimuth off 168.0, elevation off 8.0)

## G-YJ-04

- **missing objects**: fence_01 (fence_1x3)
- **missing relations**: near dumpster_01 building_01 ('dumpster and a crate stand by the back door'); near crate_01 dumpster_01 ('dumpster and a crate stand by the back door'); near tree_01 gate_01 ('small tree by the gate')
- **extra objects**: yard_fence (any)
- sun: record [275, 12], compiled [270.0, 15.0] (azimuth off 5.0, elevation off 3.0)

## G-YJ-05

- **missing relations**: near suv_01 curb_01 ('SUV is parked next to the curb'); near barrier_01 gate_01 ('block off a work area beside the gate')
- **extra close_pass**: bollard_b
- sun: record [92, 32], compiled [90.0, 35.0] (azimuth off 2.0, elevation off 3.0)

## G-YJ-06

- **missing objects**: tree_01 (tree_oak)
- **missing relations**: near truck_01 van_01 ('parked side by side'); near barrier_01 ramp_01 ('two construction barriers along the edge of the ramp'); near barrier_02 ramp_01 ('two construction barriers along the edge of the ramp'); near tree_01 fence_01 ('tall tree and a bush by the long fence'); near bush_01 fence_01 ('tall tree and a bush by the long fence')
- **extra objects**: tree (tree_default,tree_simple)
- **extra close_pass**: barrier_1; crate_2; crate_3
- parameter: close pass min_count: record 2, compiled [1]
- sun: record [280, 4], compiled [270.0, 5.0] (azimuth off 10.0, elevation off 1.0)

## G-YJ-07

- **missing objects**: shop_01 (building_e)
- **missing relations**: near stump_01 tree_01 ('oak tree with a stump beside it'); near planter_01 ramp_01 ('planter box beside the ramp'); near sign_01 light_01 ('warning sign next to a street light')
- sun: record [315, 50], compiled [315.0, 60.0] (azimuth off 0.0, elevation off 10.0)

## G-YJ-08

- **missing relations**: near planter_01 fence_01 ('planter in front of it')
- sun: record [290, 11], compiled [270.0, 20.0] (azimuth off 20.0, elevation off 9.0)

## G-YJ-09

- **missing relations**: near planter_01 planter_02 ('two planter boxes side by side'); near bush_01 tree_01 ('small tree with a bush at its foot'); near bollard_01 fence_01 ('bollards at its gateway'); near bollard_02 fence_01 ('bollards at its gateway')
- sun: record [5, 48], compiled [0.0, 35.0] (azimuth off 5.0, elevation off 13.0)

## G-YJ-10

- **missing objects**: depot_01 (building_d)
- **missing relations**: near planter_01 shop_01 ('planter box by its door'); near sedan_01 curb_02 ('sedan is parked along the far curb')
- **missing close_pass**: dumpster_01; tl_01
- **extra close_pass**: bollard_a; bollard_b; sliding_gate; truck
- sun: record [245, 9], compiled [270.0, 15.0] (azimuth off 25.0, elevation off 6.0)

