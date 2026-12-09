"""SceneLab v2 contracts (stage 3): SceneSpec v2, GoalSpec v2, the typed patch protocol, the
RoleWriteMap and the shared pre-check (plan ``docs/stage3/03_agent_architecture.md`` §7; backlog
item S3-B08).  The frozen v1 contracts in :mod:`scenelab.contracts` are untouched; the held-out
pilot keeps running on them.  Import concrete names from the submodules."""

from scenelab.contracts.v2.validate import ValidatedChild, validate_patch, validate_root

__all__ = ["ValidatedChild", "validate_patch", "validate_root"]
