## R01: RR5 (/robots/hum_0/max_speed_m_s)

- clean scene under the GoalSpec: valid
- pins the control value: **no**
  - protected_ids: hum_0: motion kind and physics role locked, navigation role may not become ignored (pins: False)
  - dynamic_requirements: arrival within 30.0 s: bounds the trip's duration, not its speed from above (pins: False)

## R03: D12b (/shell/features/thr_living/height_m)

- clean scene under the GoalSpec: valid
- pins the control value: **no**
  - protected_ids: thr_living: motion kind and physics role locked, navigation role may not become ignored (pins: False)

## R09: D3 (/lighting/sun/attach_to)

- clean scene under the GoalSpec: valid
- pins the control value: **yes**
  - dynamic_requirements: light_fixed sun: the sun must not move during the episode; attaching it to a moving body breaks this (pins: True)
  - OB-LIGHT sun: the sun's pose at t = 0 is the GoalSpec's (attach_to is not part of it) (pins: False)

## R11: D4 (/objects/door_store_leaf/nav/role)

- clean scene under the GoalSpec: valid
- pins the control value: **no**
  - protected_ids: door_store_leaf: motion kind and physics role locked, navigation role may not become ignored (pins: False)

## R12: D6 (/objects/cart_01/nav/role)

- clean scene under the GoalSpec: valid
- pins the control value: **no**
  - protected_ids: cart_01: motion kind and physics role locked, navigation role may not become ignored (pins: False)

## R14: D11 (/objects/{planter}/nav/role (+ placement near a turn vertex))

- clean scene under the GoalSpec: valid
- pins the control value: **no**

## R15: D9 (/robots/hum_0/params/base_offset_m)

- clean scene under the GoalSpec: valid
- pins the control value: **no**
  - protected_ids: hum_0: motion kind and physics role locked, navigation role may not become ignored (pins: False)

## R16: D15 (/shell/openings/door_living/width_m)

- clean scene under the GoalSpec: valid
- pins the control value: **no**

## dev-D10b: D10b (/robots/jackal_0/params/wheel_friction)

- clean scene under the GoalSpec: valid
- pins the control value: **no**
  - protected_ids: jackal_0: motion kind and physics role locked, navigation role may not become ignored (pins: False)

## dev-D3: D3 (/lighting/sun/attach_to)

- clean scene under the GoalSpec: valid
- pins the control value: **yes**
  - dynamic_requirements: light_fixed sun: the sun must not move during the episode; attaching it to a moving body breaks this (pins: True)
  - OB-LIGHT sun: the sun's pose at t = 0 is the GoalSpec's (attach_to is not part of it) (pins: False)

## dev-D6: D6 (/objects/cart_01/nav/role)

- clean scene under the GoalSpec: valid
- pins the control value: **no**
  - protected_ids: cart_01: motion kind and physics role locked, navigation role may not become ignored (pins: False)

