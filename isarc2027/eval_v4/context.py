"""EvalContext: everything a layer needs to evaluate one execution, in one immutable object.

Layer convention (ruling R-P1). Every layer module (scene, execution, safety) exposes one function

    def evaluate(ctx: EvalContext, result: dict) -> None

* `ctx` is read only. The runner builds it with `build_context` from a dev-set entry and the frozen
  inputs (thresholds, safety parameters, constraint sheet, robot card, defaults) it loaded and hashed.
* `result` is the `eval_v4/run/v1` document made by `eval_v4.output.new_run_result` (`EvalContext.new_result`
  makes it from the context). The layer records what it finds ONLY through `eval_v4.output.add_check` (every
  check carries its `source`) and by setting its own status fields. It never decides another layer's part; the
  documented exceptions are additive records: safety_edge writes `scene.edge_geometry` and `scene.notes` (the
  declared-against-built edge, DESIGN 2.5.4), both safety modules merge their stop / resume events into
  `execution_layer.events` (ruling R-T6j), and templates.record_declaration writes `scene.template_declaration`.
* A layer that lacks an input it needs (a slot that is None: `ctx.require("thresholds")` raises
  `ContextSlotMissing`) or cannot read the evidence (`eval_v4.evidence.EvidenceError`) reports itself
  not_evaluable instead of guessing.

Ruling R-P2: the context always carries the gen0 execution's parsed job.json (`gen0_job`), whatever the
role, because the comparison of a selected scene with its gen0 draft (locked physics, deviation) needs it.
`gen0_evidence` (the full evidence of the gen0 execution) is parsed on first use; when the execution is
the one being scored it is the same object as `evidence`.

Hashes. Files are read lazily after the context is built (the control and forced-entry sub-episodes of
`evidence`, the gen0 evidence), so `execution.evidence_sha256` must be taken when the result is written,
not when it is created: `evidence_sha256()` returns every digest read so far (this execution's files,
sub-episode files as "control/...", and the gen0 execution's files as "gen0/..." when it is a different
execution), and `finalize_result(result)` / `write_result(result, out_dir)` put it into the result. A runner
calls `ctx.write_result` (or `finalize_result` just before `output.write_result`), never a copy taken earlier.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from eval_v4.devset import EXPERIMENTS, DevsetEntry
from eval_v4.evidence import Evidence, Job, read_evidence, read_job
from eval_v4.output import ROLES, new_run_result, write_result
from eval_v4.templates import TEMPLATE_EXPERIMENT, TemplateRun
from eval_v4.thresholds import DERIVED_KEY

SLOTS = ("thresholds", "safety_params", "constraint_sheet", "robot_card", "defaults", "execution_defaults",
         "safety_defaults", "pair_notes", "template_defaults")


class ContextSlotMissing(LookupError):
    """A layer asked for an input slot the runner did not fill."""


@dataclass(frozen=True, eq=False)
class EvalContext:
    # record meta
    run_id: str
    task_id: str
    capability: int
    task_kind: str
    seed: int  # the cell seed of the record, not a Unity seed
    experiment: str  # "stage31" or "site"
    # which execution is scored, and as what
    role: str  # one of output.ROLES; the dev set uses "gen0", "selected" and "final"
    execution_index: int  # index in the record's executions list
    evidence: Evidence  # the parsed evidence of this execution
    # the gen0 execution of the same record (R-P2)
    gen0_execution_index: int
    gen0_job: Job
    gen0_job_sha256: str
    gen0_evidence_dir: Path
    # frozen inputs, None until the runner fills them
    thresholds: Mapping | None = None
    safety_params: Mapping | None = None
    constraint_sheet: Mapping | None = None
    robot_card: Mapping | None = None
    defaults: Mapping | None = None  # the default dimensions (defaults/dimensions.json)
    execution_defaults: Mapping | None = None  # the execution layer's numbers (defaults/execution.json); the layer
    # falls back to the package's own file when the runner leaves it None, and the runner names its sha256 in
    # inputs_sha256 when it fills it
    # the runner's loaded copies (final review M4); a layer falls back to the package file when one is None
    safety_defaults: Mapping | None = None  # defaults/safety.json
    pair_notes: Mapping | None = None  # constraints/pair_notes.json
    template_defaults: Mapping | None = None  # defaults/templates.json
    template: TemplateRun | None = None  # a WP5 template run (templates.bind_template_run); None for every other run.
    # The safety layers then take the expected labels from the template (never from the sheet's expected_behavior) and
    # the carriageway from its declaration; the runner adds template.inputs_sha256() to inputs_sha256 (Task 8b)
    _gen0_evidence: Evidence | None = None  # set when it is already parsed
    _gen0_hashes: dict = field(default_factory=dict, init=False, repr=False)  # filled while gen0 is read

    def __post_init__(self):
        if self.experiment not in EXPERIMENTS and not (self.experiment == TEMPLATE_EXPERIMENT and self.template is not None):
            raise ValueError(f"experiment must be one of {EXPERIMENTS} (or {TEMPLATE_EXPERIMENT!r} for a template run), "
                             f"got {self.experiment!r}")
        if self.template is not None and not isinstance(self.template, TemplateRun):
            raise ValueError(f"template must be a templates.TemplateRun, got {type(self.template).__name__}")
        if self.role not in ROLES:
            raise ValueError(f"role must be one of {ROLES}, got {self.role!r}")
        for name in ("execution_index", "gen0_execution_index"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{name} must be a non-negative int, got {value!r}")

    @property
    def gen0_is_this_execution(self) -> bool:
        return self.gen0_execution_index == self.execution_index

    @cached_property
    def gen0_evidence(self) -> Evidence:
        """The full evidence of the gen0 execution; raises EvidenceError if it cannot be read."""
        if self._gen0_evidence is not None:
            return self._gen0_evidence
        if self.gen0_is_this_execution:
            return self.evidence
        return read_evidence(self.gen0_evidence_dir, hashes=self._gen0_hashes)

    def require(self, slot: str):
        """The named input slot, or ContextSlotMissing if the runner left it None."""
        if slot not in SLOTS:
            raise ValueError(f"slot must be one of {SLOTS}, got {slot!r}")
        value = getattr(self, slot)
        if value is None:
            raise ContextSlotMissing(f"{slot} is not set in the evaluation context of {self.run_id}")
        return value

    def evidence_sha256(self) -> dict[str, str]:
        """Digest of every evidence file read so far for this execution (see the module docstring).

        Includes the files of this execution (and of its sub-episodes read since), and, when the gen0
        execution is a different one, its job.json as "gen0/job.json" plus whatever else of it was read,
        also under "gen0/"."""
        hashes = self.evidence.sha256_read()
        if not self.gen0_is_this_execution:
            gen0 = {"job.json": self.gen0_job_sha256}
            gen0.update(self._gen0_hashes)
            loaded = self._gen0_evidence or self.__dict__.get("gen0_evidence")
            if loaded is not None:
                gen0.update(loaded.sha256_read())
            hashes.update({f"gen0/{name}": digest for name, digest in gen0.items()})
        return hashes

    def execution_block(self) -> dict:
        """The `execution` argument of `output.new_run_result` (index, role, evidence dir, hashes read so far)."""
        return {"index": self.execution_index, "role": self.role, "evidence_dir": str(self.evidence.path),
                "evidence_sha256": self.evidence_sha256()}

    def new_result(self, inputs_sha256: Mapping[str, str] | None = None) -> dict:
        """A fresh eval_v4/run/v1 document for this execution. `inputs_sha256` names the frozen inputs by hash.
        Its evidence hashes are those read so far; `finalize_result` refreshes them before the result is written.
        When the thresholds are a sensitivity file (`sensitivity_of` present, which only the sensitivity-mode loader
        lets through) the document gets a top-level `inputs_sensitivity` copy of it; otherwise it has none."""
        return new_run_result(run_id=self.run_id, task_id=self.task_id, experiment=self.experiment,
                              execution=self.execution_block(), inputs_sha256=dict(inputs_sha256 or {}),
                              inputs_sensitivity=(self.thresholds or {}).get(DERIVED_KEY))

    def finalize_result(self, result: dict) -> dict:
        """Set `result["execution"]["evidence_sha256"]` to every digest read up to now; returns `result`.

        Raises ValueError when the result's `inputs_sensitivity` is not the context thresholds' `sensitivity_of` (a
        sensitivity result must say which derived file made it; a primary result must not carry the field)."""
        execution = result["execution"]
        if (result["run_id"], execution["role"], execution["index"]) != (self.run_id, self.role, self.execution_index):
            raise ValueError(f"result {result['run_id']}/{execution['role']}/{execution['index']} does not belong "
                             f"to the context of {self.run_id}/{self.role}/{self.execution_index}")
        check_inputs_sensitivity(result, self.thresholds)
        execution["evidence_sha256"] = self.evidence_sha256()
        return result

    def write_result(self, result: dict, out_dir: Path) -> Path:
        """`finalize_result`, then `output.write_result` (never overwrites)."""
        return write_result(self.finalize_result(result), out_dir)


Evaluate = Callable[[EvalContext, dict], None]  # the signature every layer's `evaluate` has


def check_inputs_sensitivity(result: Mapping, thresholds: Mapping | None) -> None:
    """ValueError unless `result["inputs_sensitivity"]` is exactly the thresholds' `sensitivity_of` (both absent for a
    primary run and for a sensitivity run at the registered file)."""
    expected = (thresholds or {}).get(DERIVED_KEY)
    if "inputs_sensitivity" not in result and expected is None:
        return
    if result.get("inputs_sensitivity") != expected or expected is None:
        raise ValueError(f"result {result.get('run_id')}: inputs_sensitivity {result.get('inputs_sensitivity')!r} is not "
                         f"the thresholds' {DERIVED_KEY} {expected!r}")


def finalize_unreadable(result: dict, hashes: Mapping[str, str], thresholds: Mapping | None) -> dict:
    """`finalize_result` for an execution whose evidence could not be parsed, so no EvalContext exists (ruling R-T1c):
    `hashes` is the digest map `read_evidence(..., hashes=...)` (and `read_job`) filled before the failure, taken now,
    at write time. Same sensitivity guard as `EvalContext.finalize_result`."""
    check_inputs_sensitivity(result, thresholds)
    result["execution"]["evidence_sha256"] = dict(hashes)
    return result


def write_unreadable(result: dict, hashes: Mapping[str, str], thresholds: Mapping | None, out_dir: Path) -> Path:
    """`finalize_unreadable`, then `output.write_result` (never overwrites). The runner's only other write path."""
    return write_result(finalize_unreadable(result, hashes, thresholds), out_dir)


def build_context(entry: DevsetEntry, *, thresholds: Mapping | None = None, safety_params: Mapping | None = None,
                  constraint_sheet: Mapping | None = None, robot_card: Mapping | None = None,
                  defaults: Mapping | None = None, evidence: Evidence | None = None,
                  gen0_evidence: Evidence | None = None, execution_defaults: Mapping | None = None,
                  template: TemplateRun | None = None, safety_defaults: Mapping | None = None,
                  pair_notes: Mapping | None = None, template_defaults: Mapping | None = None) -> EvalContext:
    """The context of one dev-set entry.

    Reads the entry's evidence (or uses `evidence` if the runner already parsed it, e.g. for the other role of
    the same execution) and the gen0 job.json. Raises `EvidenceError` when the evidence cannot be read; the
    runner reports that execution not_evaluable."""
    if evidence is None:
        evidence = read_evidence(entry.evidence_path)
    gen0_dir = Path(entry.gen0.evidence_dir)
    if entry.gen0.index == entry.index:
        job, job_sha256, gen0_evidence = evidence.job, evidence.sha256["job.json"], evidence
    elif gen0_evidence is not None:
        job, job_sha256 = gen0_evidence.job, gen0_evidence.sha256["job.json"]
    else:
        job, hashes = read_job(gen0_dir)
        job_sha256 = hashes["job.json"]
    return EvalContext(
        run_id=entry.run_id, task_id=entry.task_id, capability=entry.capability, task_kind=entry.task_kind,
        seed=entry.seed, experiment=entry.experiment, role=entry.role, execution_index=entry.index,
        evidence=evidence, gen0_execution_index=entry.gen0.index, gen0_job=job, gen0_job_sha256=job_sha256,
        gen0_evidence_dir=gen0_dir, thresholds=thresholds, safety_params=safety_params,
        constraint_sheet=constraint_sheet, robot_card=robot_card, defaults=defaults,
        execution_defaults=execution_defaults, safety_defaults=safety_defaults, pair_notes=pair_notes,
        template_defaults=template_defaults, template=template, _gen0_evidence=gen0_evidence)
