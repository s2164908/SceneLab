#!/usr/bin/env python3
"""Write the reference apartment's catalogue and scene for another door width into OUT (an experiment, not a fixture): the same defs with door.width_m changed,
the catalogue rebuilt from the committed probe (sizes come from the defs' targets), the reference generator run on it.
usage: make_door_variant.py WIDTH OUT   (from the repo root)"""

import importlib.util, json, shutil, sys, tempfile
from pathlib import Path

REPO = Path.cwd()
W = float(sys.argv[1])
OUT = Path(sys.argv[2]).resolve()


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


bake = load("bake", "scripts/stage3_catalogue_bake.py")
ref = load("ref", "scripts/stage3_apartment_reference.py")
with tempfile.TemporaryDirectory() as t:
    root = Path(t)
    for rel in (bake.MANIFEST, bake.DEFS):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / rel, root / rel)
    defs = json.loads((root / bake.DEFS).read_text())
    defs["door"]["width_m"] = W
    (root / bake.DEFS).write_text(json.dumps(defs, indent=1, sort_keys=True) + "\n")
    shutil.copy2(REPO / bake.PROBE_COPY, root / "probe_in.json")
    assert bake.do_catalogue(root, root / "probe_in.json") == 0
    files = ref.build(root)
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / bake.CATALOGUE, OUT / "catalogue.json")
    for name, data in files.items():
        (OUT / name).write_bytes(data)
print("wrote", sorted(p.name for p in OUT.iterdir()))
