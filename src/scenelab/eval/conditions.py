"""A-F condition configuration (plan section 6).

The mechanism flags have one source of truth: :data:`scenelab.orchestration.pipeline.MECHANISMS`,
which the run pipeline itself consumes.  :class:`ConditionConfig` is the evaluation-side view that
also fixes the resource/acceptance profile shared by every condition.
"""

from __future__ import annotations

from dataclasses import dataclass

from scenelab.contracts.runs import Condition
from scenelab.orchestration.pipeline import MECHANISMS, Mechanisms

# Every condition runs the identical executor, evidence schema, hard gates and final assessor with
# the same caps; the flags below only decide which evidence reaches the later agents.
EQUAL_PROFILE: dict[str, object] = {
    "candidate_cap": 12,
    "exploration_rounds": 3,
    "wall_time_s": 3600,
    "inference_usd": 10.0,
    "unity_worker_s": 2700,
    "generation_concurrency": 1,
    "final_assessor": "frozen_v_same_for_all_conditions",
    "final_replay_seeds": (11, 22, 33),
}


@dataclass(frozen=True)
class ConditionConfig:
    """The mechanism flags plus the shared resource/acceptance profile for one condition."""

    condition: Condition
    compile_repair: bool
    rich_execution_feedback: bool
    vision_trajectories: int
    branching_tournament: bool
    targeted_search: bool
    ensemble_meta_review: bool
    initial_candidates: int
    profile: dict[str, object]

    @classmethod
    def for_condition(cls, name: Condition) -> ConditionConfig:
        mechanisms: Mechanisms = MECHANISMS[name]
        if mechanisms.condition != name:
            raise ValueError(f"MECHANISMS[{name!r}] describes condition {mechanisms.condition!r}")
        return cls(
            condition=name,
            compile_repair=True,  # bounded compiler repair exists in every condition
            rich_execution_feedback=mechanisms.rich_feedback,
            vision_trajectories=mechanisms.vision_trajectories,
            branching_tournament=mechanisms.tournament,
            targeted_search=mechanisms.targeted_search,
            ensemble_meta_review=mechanisms.ensemble,
            initial_candidates=mechanisms.initial_candidates,
            profile=dict(EQUAL_PROFILE),
        )

    @property
    def final_assessor_hidden_from_generation(self) -> bool:
        """A/B never receive final-assessor output as generation feedback."""
        return self.vision_trajectories == 0


def all_conditions() -> list[Condition]:
    return ["A", "B", "C", "D", "E", "F"]
