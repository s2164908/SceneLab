"""S3-B33: the clearance numbers behind DM3's blocked(0) (``scripts/stage3_apartment_clearance.py``) use the registry's own parameters and the gate's rule: the nearest object to the t = 0 path, its distance, the clearance asked."""

from __future__ import annotations

import runpy
from pathlib import Path

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from tests.contracts_v2.conftest import CATALOGUE_OF
from tests.verify_v2.trace_support import kinematic_trace

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "stage3_apartment_clearance.py"


def test_the_clearance_script_reads_the_gates_parameters_and_reports_the_nearest_object_per_robot() -> (
    None
):
    module = runpy.run_path(str(SCRIPT))
    gate = module["blocked_gate_def"]()
    assert gate.gate == "H.dyn_blocked_at_start"
    assert gate.params["radius_jackal_m"] == 0.455 and gate.params["voxel_m"] == 0.025
    spec = SceneSpec.model_validate_json(
        (REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (REPO / "fixtures" / "v2" / "catalogues" / f"{CATALOGUE_OF['apartment']}.json").read_bytes()
    )
    result = module["nearest_to_the_path"](gate, spec, kinematic_trace(spec, catalogue))
    assert set(result) == set(spec.robots)
    for entry in result.values():
        assert "path_at_t0" in entry or (
            entry["clearance_asked_m"] > 0 and isinstance(entry["flagged"], bool)
        )
