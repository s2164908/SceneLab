"""OB-PROX's measured distances on recorded episodes, against the goal's own limit and DEC-58's close pass."""
import json, sys
from pathlib import Path
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec, ObProx
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2 import relation_conventions as rc
from scenelab.verify_v2.obligations import ob_prox
from scenelab.verify_v2.traces import load_trace
ROBOT={"jackal_ab_v1":"jackal","humanoid_kin_v1":"humanoid"}
out=[]
for run in map(Path, sys.argv[1:]):
    s=json.loads((run/"summary.json").read_text())
    spec=SceneSpec.model_validate_json(Path(s["spec"]).read_bytes()); goal=GoalSpec.model_validate_json(Path(s["goal"]).read_bytes())
    cat=Catalogue.model_validate_json(Path(s["catalogue"]).read_bytes())
    prefab=goal.robot_obligation().params.prefab_id; cp=rc.CLOSE_PASS_M[ROBOT[prefab]]
    for seed in ("11","22","33"):
        tr=load_trace(run/f"seed_{seed}"/"first_in_session"/"trace")
        for ob in goal.obligations:
            if not isinstance(ob, ObProx): continue
            ok, why, subj = ob_prox(ob, spec, tr, cat)
            for sid,v in subj.items():
                if sid in spec.objects:
                    d=v.get("min_distance_m")
                    out.append({"run":run.name,"seed":seed,"subject":sid,"min_distance_m":d,"goal_limit_m":ob.params.max_distance_m,"close_pass_m":cp,
                                "passes_goal":ok,"passes_close_pass": d is not None and d<=cp+1e-9})
print(json.dumps(out,indent=1))
