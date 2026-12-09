"""The stage 3 campaign harness's contracts (``scenelab campaign-v2``; 06 §2, §3, §7, §8.4; the manager's design
judgments of 23 Oct, recorded here and in the Prereg-1 checklist §4).

* **The infrastructure policy** (preregistered text, frozen with its hash): the closed list of reasons that re-run a
  slot, at most twice automatically; the third failure raises ATTENTION. A run that ends by any cap, with failing gates
  or with nothing built is complete: its record is the outcome and it is never re-run.
* **The task set** (what a campaign may run) and **the order file** (06 §7: permuted super-blocks with seed 20261004,
  Track R placed evenly with alternating families, the cells of a block in a random order drawn with the same seed).
* **The campaign config** (one per ledger): the mode (``campaign`` or ``burn-in``), the design size (KD10), the caps
  from burn-in, when Study 2 joins, and the build the campaign must run from.
* **The slot**: one unit of the schedule. ``precompute`` (a Track R block's shared seeded root, seed 0, uncounted),
  ``run`` (a block x cell run with its selected candidate's replays), ``derived`` (a replay-only arm of a completed
  block: MA-1shot, B(k = 1), the execution-matched C1 sensitivity) or ``prevalence`` (one MA-static root, 3 replays).

The daemon holds the worker lock for a campaign chunk and tells the child so through ``LOCK_HELD_ENV``; the child's
executor runs without taking the lock only when that token names a lock that is held, and refuses otherwise.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import ContractModel, ShortId, canonical_json_bytes, sha256_hex

# --- the infrastructure policy (frozen; preregistered) -------------------------------------------------------------
INFRA_REASONS: Final[tuple[str, ...]] = (
    "unity_crash",  # the editor or player exited abnormally, or a launch left no summary
    "suite_timeout",  # a launch hit the suite's own timeout (not the run's job timeout cap)
    "worker_fault",  # the job or the harness was killed: reboot, OOM killer, signal
    "display_unavailable",  # the X11 display would not open
    "provider_outage",  # the model provider unreachable or failing after the provider's own retries
    "harness_defect",  # an exception in the harness, or a finished record that does not recompute
)
MAX_INFRA_RERUNS: Final = 2
INFRA_RULE: Final = (
    "A slot is re-run only for a reason in this closed list, at most twice automatically; the third failure raises "
    "ATTENTION and nothing re-runs until the operator decides. A run that ends by any cap, with failing gates or with "
    "nothing built is complete: its record is the outcome and it is never re-run. An aborted attempt's evidence is "
    "kept beside the ledger, and its model calls stay counted in the monthly spend. A job past its job timeout is the "
    "candidate's outcome unless infrastructure is evident in the same job; a launch stopped before its editor loaded "
    "the project (its own log shows no load: the load watchdog at p99.9 x 1.5 of the measured load time, for a build "
    "a log still ending on its start-up unload at p99.9 x 1.5 of the healthy builds' time, or a job timeout or "
    "backstop) is unity_crash, and a launch past the suite's per-launch backstop is suite_timeout."
)
# The load watchdog's bounds (s): p99.9 x 1.5 of the time to "[Project] Loading completed" over the 1,350 healthy
# stage 3 test launches of 19 to 23 Oct (EditMode 142.8 s, PlayMode 60.0 s), and for a build launch (no load marker:
# past the bound, a log still ending on its start-up unload has hung; the manager's option A of 23 Oct) of the build
# launch's whole time over the 564 healthy builds of 16 to 23 Oct (artifacts/editor-hangs-r1); the suite applies them,
# and the policy hash pins them with their derivation.
LOAD_WATCHDOG_S: Final[dict[str, float]] = {"editmode": 215.0, "playmode": 90.0, "build": 123.0}
LOAD_WATCHDOG_DERIVATION: Final[dict[str, dict[str, object]]] = {
    "editmode": {
        "quantity": 'launch to "[Project] Loading completed"',
        "sample": "the 1,350 healthy stage 3 test launches of 19 to 23 Oct",
        "p99_9_s": 142.8,
        "rule": "p99.9 x 1.5",
    },
    "playmode": {
        "quantity": 'launch to "[Project] Loading completed"',
        "sample": "the 1,350 healthy stage 3 test launches of 19 to 23 Oct",
        "p99_9_s": 60.0,
        "rule": "p99.9 x 1.5",
    },
    "build": {
        "quantity": "the build launch's whole time (the suite summary's build stage seconds, exit 0)",
        "sample": "the 564 healthy builds of 16 to 23 Oct",
        "p50_s": 61.6,
        "p99_s": 73.1,
        "p99_9_s": 81.8,  # with 564 builds, the largest
        "rule": "p99.9 x 1.5 = 122.7, rounded up",
        "stall": "the log still ends on its start-up 'Unloading N Unused Serialized files' (hung_before_load's build "
        "rule); a build whose log has moved past it runs on to its job timeout or backstop",
    },
}


def infra_policy() -> dict[str, object]:
    return {
        "reasons": list(INFRA_REASONS),
        "max_infra_reruns": MAX_INFRA_RERUNS,
        "rule": INFRA_RULE,
        "load_watchdog_s": dict(LOAD_WATCHDOG_S),
        "load_watchdog_derivation": {k: dict(v) for k, v in LOAD_WATCHDOG_DERIVATION.items()},
    }


def infra_policy_sha256() -> str:
    """The hash the Prereg-1 package cites for the policy above."""
    return sha256_hex(canonical_json_bytes(infra_policy()))


# The env var the campaign daemon sets for a chunk's child while it holds the worker lock (design judgment (d)).
LOCK_HELD_ENV: Final = "SCENELAB_WORKER_LOCK_HELD"
# The run id of the attempt in progress, set by the harness while a slot's runner runs: the Unity workspaces its jobs
# prepare record it in their marker, so recovering an interrupted attempt finds and reclaims its scratch (S3-B07).
ATTEMPT_ENV: Final = "SCENELAB_CAMPAIGN_ATTEMPT"
# The prevalence arm's run record (06 §2.3; the manager's ruling of 23 Oct): an MA-static Track G record of its P task,
# marked in the record by this selection rule and stop reason (and by the sidecar's "arm": "prevalence" and the
# ledger's slot kind); analysis keeps it out of MA-static's Table 1 runs and computes the prevalence-arm rate from it.
PREVALENCE_SELECTION_RULE: Final = "the prevalence arm's one root (06 §2.3)"
PREVALENCE_STOP_REASON: Final = "the prevalence arm: one root, one execution"
# The manager's ruling of 23 Oct (smoke 3; checklist §4, item 16): a root the validator or the pre-check rejects gets up
# to two more proposals, each shown the rejections so far (plan-time feedback, never motion-time); the one execution
# follows the first root that passes.  A pre-check rejection carries no motion information, so the static-dynamic gap
# among static-valid roots is untouched, and the arm keeps its n.
PREVALENCE_ROOT_PROPOSALS: Final = 3
# Study 2's wall (06 §8.4, frozen in Prereg-2): max(100 min, the slowest organisation's burn-in p90 run wall x 1.15)
STUDY2_WALL_FLOOR_S: Final = 100 * 60.0
STUDY2_WALL_FACTOR: Final = 1.15
STUDY2_CELLS: Final = ("Q2-SC", "Q2-Fn", "Q2-Hi", "Q2-Hi-obj", "Q2-Hy", "Q2-Hy-inv")
STUDY3B_CELLS: Final = ("EX-none", "EX-rand", "EX-ret")  # the 3b arms (06 §11)
EXIT_ATTENTION: Final = 3  # the suite's and the harness's ATTENTION exit code
DISK_FLOOR_BYTES: Final = (
    50 * 1024**3
)  # the pilot's rule: ATTENTION below 50 GB free on the evidence disk

# Study 3a runs outside the campaign (model calls only, 06 §11) and has no runner yet: its blocks are refused, before
# Prereg-2 as Study 2's and 3b's are and after it until its runner exists
Study = Literal["S1", "S2", "S3a", "S3b"]
SlotKind = Literal["precompute", "run", "derived", "prevalence"]
Robot = Literal["jackal", "humanoid"]
DerivedArm = Literal["MA-1shot", "B-k1", "C1-exec-matched"]
Mode = Literal["campaign", "burn-in"]
SlotKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/*+-]{0,127}$")]


class CampaignTask(ContractModel):
    """One task a campaign may run. ``dev`` tasks are burn-in's only (06 §8.4); campaign mode refuses them, and
    burn-in refuses every other task, a validation fixture and a held-out defect class (D11, D12)."""

    task_id: ShortId
    track: Literal["G", "R", "P"]  # P: the prevalence arm's prompts
    family: Literal["apartment_v1", "street_yard_v1"]
    robot: Robot
    dev: bool = False
    goal: str  # repository-relative paths
    catalogue: str
    seeded_root: str | None = None  # Track R
    prompt: str | None = None  # Track G and P
    # Study 2 (06 §2.1): the instance's root seed (a SceneSpec, the same in every organisation) and its object count N
    root_seed: str | None = None
    n_objects: Annotated[int, Field(ge=1, le=200)] | None = None
    heldout_class: bool = False  # D11 or D12: never in dev or burn-in runs
    # Track G: the prompt's balance pair within its family x robot stratum (one shadow prompt and one without; RA's
    # draft, adopted 23 Oct, checklist §4): the order puts a pair's two prompts in consecutive super-blocks
    balance_pair: Annotated[int, Field(ge=1)] | None = None

    @model_validator(mode="after")
    def _inputs_match_the_track(self) -> CampaignTask:
        if self.track == "R" and self.seeded_root is None:
            raise ValueError(f"{self.task_id}: a Track R task needs its seeded root")
        if self.track in ("G", "P") and self.prompt is None:
            raise ValueError(f"{self.task_id}: a Track G or prevalence task needs its prompt")
        return self


class TaskSet(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    tasks: list[CampaignTask]

    @model_validator(mode="after")
    def _unique(self) -> TaskSet:
        ids = [t.task_id for t in self.tasks]
        if len(set(ids)) != len(ids):
            raise ValueError("task ids must be unique")
        return self


class OrderBlock(ContractModel):
    block_id: ShortId
    study: Study = "S1"
    track: Literal["G", "R", "P"]
    task_id: ShortId
    super_block: int | None = (
        None  # Track G: its super-block (06 §7); a size keeps a prefix of them
    )
    cells: list[str]  # in the order they run


class CampaignOrder(ContractModel):
    """06 §7's order file: hashed into Prereg-1; the harness reads it, never re-draws it."""

    schema_version: Literal["1.0"] = "1.0"
    seed: int
    blocks: list[OrderBlock]

    def sha256(self) -> str:
        return sha256_hex(canonical_json_bytes(self.model_dump(mode="json")))


class CampaignCaps(ContractModel):
    """The caps burn-in sets (06 §3; DEC-32): the job timeout (p99 x 1.15) and the in-loop wall; Study 2's own wall
    from its burn-in (06 §8.4: max(100 min, the slowest organisation's burn-in p90 x 1.15); ``study2_wall``)."""

    job_timeout_s: Annotated[float, Field(gt=0)]
    in_loop_wall_s: Annotated[float, Field(gt=0)]
    study2_wall_s: Annotated[float, Field(ge=STUDY2_WALL_FLOOR_S)] | None = None


class CampaignConfig(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    campaign_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")]
    mode: Mode
    task_set: str  # repository-relative paths
    order: str
    design_size: Literal["S-plus", "S-full", "S-mid", "S-lean", "S-min", "S-min/FB5", "burn-in"]
    caps: CampaignCaps
    build_tag: str | None = None  # campaign mode: HEAD must be this tag, with a clean tree
    study2_from: str | None = None  # ISO date (06: Mon 11 Jan); Study 2 slots wait for it
    prereg2_sha256: str | None = None  # Study 2 and 3 slots are refused until Prereg-2 is public
    expected_models: list[str] = Field(
        default_factory=list
    )  # served model ids; any other is ATTENTION

    @model_validator(mode="after")
    def _mode_rules(self) -> CampaignConfig:
        if self.mode == "campaign" and self.build_tag is None:
            raise ValueError("a campaign runs only from its Prereg build tag (build_tag)")
        if (self.mode == "burn-in") != (self.design_size == "burn-in"):
            raise ValueError("burn-in mode and the burn-in design size go together")
        return self


class Slot(ContractModel):
    key: SlotKey
    study: Study
    kind: SlotKind
    position: Annotated[int, Field(ge=0)]  # in the study's stream
    block_id: ShortId
    track: Literal["G", "R", "P"]
    task_id: ShortId
    family: str
    robot: Robot
    cell: str | None = None  # the run's cell; a derived arm's parent cell
    arm: DerivedArm | None = None
    parent: SlotKey | None = None  # a derived slot's parent run slot
    super_block: int | None = None
