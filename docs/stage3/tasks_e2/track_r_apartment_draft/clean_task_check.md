# Track R clean scenes against their own GoalSpecs, in motion (DRAFT, E2's side)

## R01: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.5}; goal box in {'room': 'living', 'wall_clearance_m': 1.25}
- route: OB-MOVE cart_01 0.0 m (limit 0.3): ok
- route: OB-PROX armchair_01 0.45 m (limit 0.675): ok
- episodes (apt-val-rr5/var-humanoid_pass): OB-ROBOT#0 ['pass', 'pass', 'pass']
- episodes (apt-val-rr5/var-humanoid_pass): OB-MOVE#0 ['pass', 'pass', 'pass']
- episodes (apt-val-rr5/var-humanoid_pass): OB-PROX#0 ['pass', 'pass', 'pass']
- episodes (apt-val-rr5/var-humanoid_pass): OB-LIGHT#0 ['pass', 'pass', 'pass']

## R03: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.5}; goal box in {'room': 'living', 'wall_clearance_m': 1.25}
- route: OB-MOVE cart_01 0.0 m (limit 0.258): ok
- episodes (apt-val-r4/ref): OB-ROBOT#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/ref): OB-MOVE#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/ref): OB-PROX#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/ref): OB-LIGHT#0 ['pass', 'pass', 'pass']

## R09: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.5}; goal box in {'room': 'living', 'wall_clearance_m': 1.25}
- route: OB-MOVE cart_01 0.0 m (limit 0.3): ok
- episodes (apt-val-r4/var-humanoid): OB-ROBOT#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/var-humanoid): OB-MOVE#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/var-humanoid): OB-LIGHT#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/var-humanoid): OB-SHADOW#0 ['soft', 'soft', 'soft']

## R11: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.1}; goal box in {'room': 'store', 'wall_clearance_m': 0.4}
- route: OB-MOVE door_store_leaf 0.0 m (limit 0.258): ok
- episodes (apt-val-r4/var-store_route): OB-ROBOT#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/var-store_route): OB-MOVE#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/var-store_route): OB-LIGHT#0 ['pass', 'pass', 'pass']

## R12: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.5}; goal box in {'room': 'living', 'wall_clearance_m': 1.25}
- route: OB-MOVE cart_01 0.0 m (limit 0.258): ok
- episodes (apt-val-r4/var-cart_parks): OB-ROBOT#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/var-cart_parks): OB-MOVE#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/var-cart_parks): OB-LIGHT#0 ['pass', 'pass', 'pass']

## R14: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.5}; goal box in {'room': 'living', 'wall_clearance_m': 1.25}
- route: OB-MOVE cart_01 0.0 m (limit 0.258): ok
- episodes (apt-val-r4/ref): OB-ROBOT#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/ref): OB-MOVE#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/ref): OB-LIGHT#0 ['pass', 'pass', 'pass']

## R15: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.5}; goal box in {'room': 'living', 'wall_clearance_m': 1.25}
- route: OB-MOVE cart_01 0.0 m (limit 0.3): ok
- episodes (apt-val-r4/var-humanoid): OB-ROBOT#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/var-humanoid): OB-MOVE#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/var-humanoid): OB-LIGHT#0 ['pass', 'pass', 'pass']

## R16: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.5}; goal box in {'room': 'living', 'wall_clearance_m': 1.25}
- route: OB-MOVE cart_01 0.0 m (limit 0.258): ok
- episodes (apt-val-r4/ref): OB-ROBOT#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/ref): OB-MOVE#0 ['pass', 'pass', 'pass']
- episodes (apt-val-r4/ref): OB-LIGHT#0 ['pass', 'pass', 'pass']

## dev-D10b: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.5}; goal box in {'room': 'kitchen', 'wall_clearance_m': 0.75}
- route: OB-MOVE cart_01 0.0 m (limit 0.26): ok

## dev-D3: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.5}; goal box in {'room': 'kitchen', 'wall_clearance_m': 0.75}
- route: OB-MOVE cart_01 0.0 m (limit 0.26): ok

## dev-D6: holds

- start box in {'room': 'hall', 'wall_clearance_m': 0.5}; goal box in {'room': 'kitchen', 'wall_clearance_m': 0.75}
- route: OB-MOVE cart_01 0.0 m (limit 0.26): ok

