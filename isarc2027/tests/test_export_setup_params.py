import copy
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

import analysis.export_setup_params as export
import analysis.export_wp8_frozen as export_wp8_frozen
from analysis.export_setup_params import REFS, ExportError, GitRepo, collect, find_line, main
from analysis.manifest import sha256_file, verify_manifest

REPO = Path(__file__).resolve().parent.parent
COMMITTED = REPO / export.OUTPUT_DIR / export.OUTPUT_NAME
PRIMARY, SECOND, THIRD = (r.sha for r in REFS)

PROJECT_VERSION = "m_EditorVersion: 6000.3.25f1\nm_EditorVersionWithRevision: 6000.3.25f1 (e1dba0a9aba4)\n"
TIME_MANAGER = "%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!5 &1\nTimeManager:\n  m_ObjectHideFlags: 0\n" \
               "  Fixed Timestep: 0.02\n  Maximum Allowed Timestep: 0.33333334\n"
DYNAMICS = ("PhysicsManager:\n  m_DefaultContactOffset: 0.01\n  m_AutoSimulation: 1\n  m_FrictionType: 0\n"
            "  m_SolverType: 0\n  m_DefaultMaxAngularSpeed: 50\n")
DYNAMICS_PATH = f"{export.SETTINGS}/DynamicsManager.asset"
CLOCK = ("public static class ManualStepClock\n{\n    public const float FrameSeconds = 0.02f;\n"
         "    public const float PhysicsStepSeconds = 0.005f;\n    public const int StepsPerFrame = 4;\n"
         "    public static void Configure()\n    {\n        _previousIterations = Physics.defaultSolverIterations;\n"
         "        Physics.simulationMode = SimulationMode.Script;\n        Physics.defaultSolverIterations = 8;\n"
         "        Physics.defaultSolverVelocityIterations = 2;\n        Time.fixedDeltaTime = FrameSeconds;\n    }\n"
         "    public static void Restore()\n    {\n        Physics.simulationMode = _previousMode;\n"
         "        Physics.defaultSolverIterations = _previousIterations;\n"
         "        Time.fixedDeltaTime = _previousFixedDelta;\n    }\n"
         "    public static void StepFrame()\n    {\n        Physics.Simulate(PhysicsStepSeconds);\n    }\n}\n")
EPISODE = "public class EpisodeRunnerV3\n{\n    void Run()\n    {\n        ManualStepClock.Configure();\n    }\n}\n"
BODY_SETTINGS = ("public sealed class RuntimePhysicsSettingsV3\n{\n    public const int HumanoidIterations = 32;\n"
                 "    public const int HumanoidVelocityIterations = 8;\n}\n")
JACKAL_BODY = ("public static class JackalBody\n{\n        public const int SolverIterations = 150;\n"
               "        public const int SolverVelocityIterations = 150;\n}\n")
CAR = ("public class CarControllerV3\n{\n    public float latencySeconds = 0.05f;\n"
       "    public float calibratedDecelerationMps2 = 6.1f;\n    public const float FrozenLatencyS = 0.03f;\n"
       "    public const float FrozenDecelMps2 = 6.182f;\n    public float conflictCorridorHalfWidthM = 1.5f;\n"
       "    public float brakeDecelerationMps2 = 6.5f;\n    void Sense()\n    {\n"
       "            int directionCount = 9;\n    }\n}\n")
ARM = ('public static class JackalArm5V3\n{\n    public const string RigName = "jackal_arm_5dof";\n'
       "    public const int RevoluteJointCount = 5;\n}\n")
LOCK = {"editor_version": "6000.3.25f1", "template_dir": "UnityProjectV3", "template_sha256": "ab" * 32}


def _link(parent, name, mass):
    return (f"            ArticulationBody x = Link(\n                {parent},\n                {name},\n"
            "                new Vector3(0f, 0.2f, 0f),\n                new Vector3(0.3f, 0.6f, 0.2f),\n"
            f"                {mass}f,\n                ArticulationJointType.FixedJoint);\n")


def _limit(joint, limit):
    return (f'                if (body.name.Contains("{joint}"))\n                {{\n                    lower = -1f;\n'
            f"                    upper = 1f;\n                    limit = {limit}f;\n                }}\n")


# A45: the lines that carry the scene's commanded speed to the humanoid (the job's goal, CommandSpeed, the build), the
# humanoid rule, and the car's and the Jackal's use of the same field
SPEED_BUILDER = (
    "            JsonValue collection;\n"
    "            if (spec.root.TryGet(\"actors\", out collection) && collection.Kind == JsonKind.Array)\n            {\n"
    "                int index = 0;\n                foreach (JsonValue actor in collection.Items)\n                {\n"
    "                    string id = StringAt(\n                        actor,\n                        \"actor_id\",\n"
    "                        StringAt(actor, \"actor_kind\", \"actor_\" + index));\n                }\n            }\n"
    "            else if (!spec.root.TryGet(\"actors\", out collection) || collection.Kind != JsonKind.Object)\n"
    "            {\n                spec.root.TryGet(\"robots\", out collection);\n            }\n"
    "            if (collection != null && collection.Kind == JsonKind.Object)\n            {\n"
    "                int index = 0;\n"
    "                foreach (KeyValuePair<string, JsonValue> member in collection.Members)\n                {\n"
    "                    BuildActor(\n                        member.Key,\n                        member.Value);\n"
    "                }\n            }\n"
    "            string prefab = actor.TryGet(\"prefab_id\", out JsonValue p) && p.Kind == JsonKind.String\n"
    "                ? p.AsString\n                : actor.TryGet(\"base\", out p) && p.Kind == JsonKind.String\n"
    "                    ? p.AsString\n"
    "                    : actor.TryGet(\"actor_kind\", out p) && p.Kind == JsonKind.String\n"
    "                        ? p.AsString\n                        : id;\n"
    "                CarControllerV3 controller = CarControllerV3.Build(id, actor, rootSpec);\n"
    "                controller.commandedSpeedMps = CommandSpeed(\n                    goalSpec,\n"
    "                    controller.commandedSpeedMps);\n"
    "            bool humanoidKind = prefab.Contains(\"humanoid\") || actorKind(actor) == \"humanoid\";\n"
    "            bool humanoid = humanoidKind && !scriptedCrossing;\n"
    "                bool protectedPedestrian = scenarioCapability == 8 || scenarioCapability == 9;\n"
    "                PhysHumanoidV3 built = PhysHumanoidBuilderV3.Build(\n                    body,\n"
    "                    id,\n                    IntAt(rootSpec, \"capability\", 3),\n"
    "                    collider.sharedMaterial,\n                    StabiliserBoundNm(rootSpec),\n"
    "                    protectedPedestrian ? 0f : CommandSpeed(goalSpec, 0f));\n"
    "                built.holdStill = protectedPedestrian;\n"
    "            if (IntAt(rootSpec, \"capability\", 0) == 7)\n            {\n"
    "                holder.AddComponent<JackalDriveV3>().Configure(\n"
    "                    CommandSpeed(goalSpec, 1.2f),\n                    routeDistance,\n"
    "        private static string actorKind(JsonValue actor)\n        {\n"
    "            string kind = StringAt(actor, \"actor_kind\", null);\n"
    "            return kind ?? StringAt(actor, \"role\", \"kinematic\");\n        }\n"
    "        private static float CommandSpeed(JsonValue goalSpec, float fallback)\n        {\n"
    "            if (goalSpec != null &&\n                goalSpec.TryGet(\"command\", out JsonValue command) &&\n"
    "                command.Kind == JsonKind.Object &&\n"
    "                command.TryGet(\"speed_m_s\", out JsonValue speed) &&\n"
    "                (speed.Kind == JsonKind.Float || speed.Kind == JsonKind.Integer))\n            {\n"
    "                return (float)speed.AsDouble;\n            }\n            return fallback;\n        }\n"
    "        private static float CommandDistance(JsonValue goalSpec)\n        {\n"
    "            if (goalSpec != null &&\n                goalSpec.TryGet(\"command\", out JsonValue command) &&\n"
    "                command.TryGet(\"distance_m\", out JsonValue distance) &&\n        }\n"
)
BUILD_ENTRY = (
    "public static class BuildEntryV3\n{\n                if (job.TryGet(\"goal\", out JsonValue goalValue) &&\n"
    "                    goalValue != null &&\n                    goalValue.Kind == JsonKind.Object)\n"
    "                SceneBuildResultV3 build = SceneBuilderV3.Construct(spec, null, goal);\n"
    "                        SceneBuilderV3.Construct(controlSpec, null, goal);\n"
    "                        SceneBuilderV3.Construct(forcedSpec, null, goal);\n}\n"
)
CAL_REACH = (
    "public static class CalibrationReachBuilderV3\n{\n"
    "            if (!job.TryGet(\"calibration_reach\", out JsonValue program) ||\n"
    "                program == null ||\n}\n"
)

# A41: the humanoid (16 kg pelvis, 10 + 2 kg body links, per side 1 + 0.5 + 0.25 + 4 + 2 + 0.5 kg, two sides: 44.5 kg)
HUMANOID = (
    "public sealed class PhysHumanoidV3\n{\n        public const int LinkCount = 15;\n"
    "            gait.armsControlledExternally = capability == 4;\n"
    "        public const float MaxWalkSpeedMps = 1.5f;\n        public const float RunSpeedMps = 3f;\n"
    "        public const float WalkSpeedMps = 1.1f;\n"
    "        float AllowedSpeed()\n        {\n            if (capability == 4)\n            {\n"
    "                return 0f;\n            }\n"
    "            if (emergencyStop || holdStill || commandedSpeedMps < 0f)\n            {\n                return 0f;\n"
    "            }\n            float cruise = commandedSpeedMps > 0f\n"
    "                ? commandedSpeedMps\n                : capability == 3 ? RunSpeedMps : WalkSpeedMps;\n"
    "            if (capability != 3)\n            {\n                cruise = Mathf.Min(cruise, MaxWalkSpeedMps);\n"
    "            }\n        }\n"
    "        public const float CeilingTorqueNm = 100f;\n        public const float ProvisionalBoundCapNm = 70f;\n"
    "        void Configure()\n        {\n            stabiliserBoundNm = Mathf.Clamp(boundNm, 0.01f,\n"
    "                Mathf.Min(CeilingTorqueNm, ProvisionalBoundCapNm));\n        }\n"
    '        string m = ",\\"joint_torque_limits_nm\\":{\\"hip\\":250,\\"knee\\":200,\\"ankle\\":150,'
    '\\"shoulder_pitch\\":50,\\"shoulder_abduction\\":40,\\"shoulder_axial\\":40,\\"elbow\\":40,'
    '\\"wrist\\":15}" +\n'
    "            pelvis.mass = 16f;\n            controller.commandedSpeedMps = commandedSpeedMps;\n"
    + _link("pelvis", '"torso"', 10) + _link("torso", '"head"', 2)
    + "            for (int sideIndex = 0; sideIndex < 2; sideIndex++)\n            {\n"
    + _link("torso", '"upper_arm_" + suffix', 1) + _link("upper", '"forearm_" + suffix', 0.5)
    + _link("forearm", '"hand_" + suffix', 0.25) + _link("pelvis", '"thigh_" + suffix', 4)
    + _link("thigh", '"shin_" + suffix', 2) + _link("shin", '"foot_" + suffix', 0.5)
    + "            }\n        void ConfigureJointLimits()\n        {\n                float limit = 50f;\n"
    + _limit("thigh", 250) + _limit("shin", 200) + _limit("foot", 150)
    + "                else if (body.name.Contains(\"hand\"))\n                {\n"
    "                    // a comment line\n                    lower = -9f;\n                    upper = 9f;\n"
    "                    limit = 15f;\n                }\n"
    + _limit("forearm", 40)
    + "                    abduction.forceLimit = 40f;\n                    axial.forceLimit = 40f;\n"
    "                    yaw.forceLimit = 60f;\n        }\n}\n"
)
GAIT = ("public sealed class GaitParamsV3\n{\n        public float yawLimitNm = 80f;\n"
        "        public float hipLimitNm = 250f;\n        public float kneeLimitNm = 200f;\n"
        "        public float ankleLimitNm = 150f;\n        public float armLimitNm = 35f;\n}\n"
        "public sealed class HumanoidGaitV3\n{\n        private static void DriveWrist(ArticulationBody body)\n"
        "        {\n            ArticulationDrive d = body.xDrive;\n            d.forceLimit = 12f;\n        }\n"
        "        private void DriveAxial(ArticulationBody body)\n        {\n            ArticulationDrive d = body.yDrive;\n"
        "            d.forceLimit = 38f;\n        }\n        void Arms()\n        {\n                Drive(\n"
        "                    shoulder[side],\n                    -p.armSwingGain * oppositeLegAhead,\n"
        "                    p.armKp,\n                    p.armKd,\n                    p.armLimitNm,\n"
        "                    ref tau);\n"
        "                    Drive(elbow[side], -0.35f, p.armKp, p.armKd, p.armLimitNm, ref tau);\n"
        "                DriveAxial(shoulder[side]);\n                DriveWrist(hand[side]);\n        }\n"
        "        void Legs()\n        {\n"
        "            DriveYaw(hip[swing], Mathf.Clamp(yawErr, -0.3f, 0.3f), p.swingYawKp, p.swingYawKd, p.yawLimitNm);\n"
        "            Drive(knee[swing], kneeFlex, p.swingKneeKp, p.swingKneeKd, p.kneeLimitNm, ref kneeTorqueNm[swing]);\n"
        "            Drive(ankle[swing], footFlat, p.swingAnkleKp, p.swingAnkleKd, p.ankleLimitNm, ref ankleTorqueNm[swing]);\n"
        "                CapTotal(hip[stance], 1, 0f, stanceYawTau, p.yawLimitNm, out float yawBefore);\n"
        "            kneeTorqueNm[stance] = CapTotal(knee[stance], 0, kneeTorqueNm[stance], -pushRaw, p.kneeLimitNm, "
        "out kneePreClampNm[stance]);\n"
        "            ankleTorqueNm[stance] = CapTotal(ankle[stance], 0, ankleTorqueNm[stance], ankleTauRaw, p.ankleLimitNm, "
        "out anklePreClampNm[stance]);\n        }\n"
        "        private static float CapTotal(ArticulationBody body, int axis, float driveEstimateNm, float jointForceNm)\n"
        "        {\n            ArticulationDrive d = axis == 0 ? body.xDrive : axis == 1 ? body.yDrive : body.zDrive;\n"
        "                body.zDrive = d;\n        }\n}\n")
REACH = ("public sealed class StandingReachV3\n{\n        private const float ForceLimitNm = 30f;\n"
         "        private const float WristForceLimitNm = 10f;\n            roll.forceLimit = WristForceLimitNm;\n"
         "            pitch.forceLimit = ForceLimitNm;\n            abduction.forceLimit = ForceLimitNm;\n"
         "            twist.forceLimit = ForceLimitNm;\n            elbow.forceLimit = ForceLimitNm;\n}\n")
CROSSING = "public sealed class ScriptedCrossingV3\n{\n        public const float WalkSpeedMps = 1.3f;\n}\n"
BUILDER = (
    "public static class SceneBuilderV3\n{\n            Vector3 size = prefab.Contains(\"ball\")\n"
    "                ? Vector3.one * 0.1f\n                : prefab.Contains(\"humanoid\")\n"
    "                        ? new Vector3(0.5f, 1.8f, 0.5f)\n"
    "                        : new Vector3(0.55f, 0.45f, 0.75f);\n"
    "                (scenarioCapability == 8 || scenarioCapability == 9) &&\n"
    "                rigidbody.mass = bodySpec != null\n                        : prefab.Contains(\"car\")\n"
    "                            ? 1350f\n                            : 30f;\n"
    "                        ScriptedCrossingV3.WalkSpeedMps);\n"
    "        // and the axis it lies along. ``scale`` is for Unity's capsule primitive (diameter 1, height\n"
    "        // 2 along its local y); ``turn`` carries that y onto the declared axis.\n"
    "            return new Vector3(size.x, size.y * 0.5f, size.z);\n"
    "            if (!root.TryGet(\"base_scene\", out JsonValue family) ||\n"
    "                StringAt(family, \"family\", \"\") != \"street_yard_v1\" ||\n"
    '            return FloatNested(rootSpec, "stabiliser", "bound_nm", 85f);\n'
    + SPEED_BUILDER + "}\n"
)
FILES = {
    f"{export.SETTINGS}/ProjectVersion.txt": PROJECT_VERSION,
    f"{export.SETTINGS}/TimeManager.asset": TIME_MANAGER,
    f"{export.SETTINGS}/DynamicsManager.asset": DYNAMICS,
    f"{export.RUNTIME_DIR}/Step/ManualStepClock.cs": CLOCK,
    f"{export.RUNTIME_DIR}/Vehicle/CarControllerV3.cs": CAR,
    f"{export.RUNTIME_DIR}/Arm/JackalArm5V3.cs": ARM,
    f"{export.RUNTIME_DIR}/Episode/EpisodeRunnerV3.cs": EPISODE,
    f"{export.RUNTIME_DIR}/Episode/RuntimePhysicsSettingsV3.cs": BODY_SETTINGS,
    export.JACKAL_BODY: JACKAL_BODY,
    export.LOCK_PATH: json.dumps(LOCK),
    export.HUMANOID: HUMANOID,
    export.GAIT: GAIT,
    export.CROSSING: CROSSING,
    export.BUILDER: BUILDER,
    export.REACH: REACH,
    export.BUILD_ENTRY: BUILD_ENTRY,
    export.CAL_REACH: CAL_REACH,
}
CLOCK_PATH = f"{export.RUNTIME_DIR}/Step/ManualStepClock.cs"
CAR_PATH = f"{export.RUNTIME_DIR}/Vehicle/CarControllerV3.cs"


class FakeRepo:
    """The old repository as dicts: ref -> path -> text; blob shas are git's (sha1 of "blob N\\0" + content)."""

    def __init__(self, files=None, commits=None):
        self.files = {sha: copy.deepcopy(files or FILES) for sha in (PRIMARY, SECOND, THIRD)}
        self.commits = commits or {}

    def commit(self, ref):
        return self.commits.get(ref, ref)

    def text(self, ref, path):
        try:
            return self.files[ref][path]
        except KeyError:
            raise ExportError(f"{ref[:8]}:{path}: no such file") from None

    def blob(self, ref, path):
        data = self.text(ref, path).encode("utf-8")
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    def exists(self, ref, path):
        return path in self.files[ref]

    def grep(self, ref, fixed, pathspec):
        prefix = pathspec.split("*")[0]
        return [(path, n, line) for path, text in sorted(self.files[ref].items())
                if path.startswith(prefix) and path.endswith(".cs")
                for n, line in enumerate(text.splitlines(), 1) if fixed in line]


def fake_collect(repo, **kw):
    return collect(repo, check_pins=False, **kw)


def test_real_values_from_the_synthetic_files():
    doc = fake_collect(FakeRepo())
    p = {k: v["value"] for k, v in doc["parameters"].items()}
    assert p["unity_version"] == "6000.3.25f1"
    assert p["physics_solver"] == "PGS"
    assert (p["vehicle_ray_count"], p["vehicle_corridor_half_width_m"], p["vehicle_latency_s"],
            p["vehicle_decel_m_s2"], p["arm_dof"]) == (9, 1.5, 0.05, 6.1, 5)
    assert doc["parameters"]["vehicle_ray_count"]["lines"] == [11]
    assert doc["parameters"]["physics_solver"]["raw"] == 0
    lock = doc["runtime_lock"]["by_ref"][PRIMARY]
    assert lock["template_sha256"] == "ab" * 32
    assert lock["sha256"] == hashlib.sha256(json.dumps(LOCK).encode()).hexdigest()


def test_the_physics_step_is_the_substep_and_the_frame_is_the_timemanager_step():
    doc = fake_collect(FakeRepo())
    p = doc["parameters"]
    assert (p["physics_step_hz"]["value"], p["physics_step_hz"]["unit"], p["physics_step_hz"]["macro"]) == (
        200, "Hz", "PhysicsStepHz")
    assert (p["physics_frame_hz"]["value"], p["physics_frame_hz"]["macro"]) == (50, "PhysicsFrameHz")
    assert p["physics_step_hz"]["derived_from"] == "physics_substep_s" and p["physics_step_hz"]["path"].endswith(
        "ManualStepClock.cs")
    assert p["physics_step_hz"]["lines"] == p["physics_substep_s"]["lines"]
    assert p["physics_step_hz"]["in_force_at"]["path"].endswith("EpisodeRunnerV3.cs")
    assert p["physics_step_hz"]["in_force_at"]["line_text"] == "ManualStepClock.Configure();"
    assert p["physics_frame_hz"]["agrees_with"]["path"].endswith("TimeManager.asset")
    assert p["physics_frame_hz"]["agrees_with"]["value"] == 0.02
    assert (p["physics_solver_iterations"]["value"], p["physics_solver_velocity_iterations"]["value"]) == (8, 2)
    assert (p["physics_solver_iterations"]["macro"], p["physics_solver_velocity_iterations"]["macro"]) == (
        "PhysicsSolverIterations", "PhysicsSolverVelocityIterations")
    assert list(doc["blocked"]) == ["humanoid_torque_limit_hip_yaw_nm"]  # A41's synthetic yaw drive, not the clock
    clock = doc["physics_clock"]
    assert (clock["physics_step_s"], clock["physics_step_hz"], clock["frame_s"], clock["frame_hz"],
            clock["substeps_per_frame"]) == (0.005, 200, 0.02, 50, 4)
    assert clock["configure_sets"]["simulation_mode"]["value"] == "Script"
    assert clock["configure_sets"]["fixed_delta_time"]["value"] == "FrameSeconds"
    assert clock["step_call"]["line_text"] == "Physics.Simulate(PhysicsStepSeconds);"
    assert clock["timemanager_fixed_timestep"]["equals"] == "frame_s" and clock["auto_simulation"]["value"] == 1
    assert clock["timemanager_fixed_timestep"]["value"] == 0.02
    assert "Time.fixedDeltaTime" in clock["why_timemanager_is_not_the_physics_step"]


def test_the_contact_offset_is_the_dynamics_managers_default_and_feeds_its_macro():
    entry = fake_collect(FakeRepo())["parameters"]["contact_offset_m"]
    assert (entry["value"], entry["unit"], entry["macro"]) == (0.01, "m", "ContactOffsetM")
    assert entry["path"] == DYNAMICS_PATH and entry["lines"] == [2]
    assert entry["line_text"] == "m_DefaultContactOffset: 0.01"
    assert [a["ref"] for a in entry["also_at"]] == [SECOND, THIRD]


def test_a_contact_offset_that_differs_between_the_refs_stops_and_names_both_values():
    repo = FakeRepo()
    repo.files[THIRD][DYNAMICS_PATH] = DYNAMICS.replace("m_DefaultContactOffset: 0.01", "m_DefaultContactOffset: 0.02")
    with pytest.raises(ExportError) as error:
        fake_collect(repo)
    message = str(error.value)
    assert "contact_offset_m" in message and "differs between the refs" in message
    assert "0.01" in message and "0.02" in message and PRIMARY[:8] in message and THIRD[:8] in message


def test_a_dynamics_manager_without_a_contact_offset_line_stops():
    repo = FakeRepo()
    repo.files[PRIMARY][DYNAMICS_PATH] = DYNAMICS.replace("  m_DefaultContactOffset: 0.01\n", "")
    with pytest.raises(ExportError, match="contact_offset_m.*matches 0 lines"):
        fake_collect(repo)


def test_the_restore_lines_are_not_taken_for_the_configure_lines():
    p = fake_collect(FakeRepo())["parameters"]
    assert p["physics_solver_iterations"]["lines"] == [10] and p["physics_fixed_delta_time"]["lines"] == [12]
    assert p["physics_simulation_mode"]["lines"] == [9]


def test_hz_is_an_integer_when_it_is_one_and_a_real_otherwise():
    assert export._derived_hz({"s": {"value": 0.005, "ref": "r", "path": "p", "lines": [1], "line_text": "t",
                                      "blob_sha": "b", "also_at": []}}, "s", "M", "w")["value"] == 200
    value = export._derived_hz({"s": {"value": 0.03, "ref": "r", "path": "p", "lines": [1], "line_text": "t",
                                       "blob_sha": "b", "also_at": []}}, "s", "M", "w")["value"]
    assert value == 33.333333 and isinstance(value, float)


def test_a_different_physics_step_at_another_ref_stops_and_names_both():
    repo = FakeRepo()
    repo.files[SECOND][CLOCK_PATH] = CLOCK.replace("PhysicsStepSeconds = 0.005f", "PhysicsStepSeconds = 0.01f")
    with pytest.raises(ExportError) as error:
        fake_collect(repo)
    assert "physics_substep_s" in str(error.value) and "0.005" in str(error.value) and "0.01" in str(error.value)


def test_a_different_solver_iteration_count_at_another_ref_stops():
    repo = FakeRepo()
    repo.files[THIRD][CLOCK_PATH] = CLOCK.replace("defaultSolverIterations = 8;", "defaultSolverIterations = 6;")
    with pytest.raises(ExportError, match="physics_solver_iterations .* differs between the refs"):
        fake_collect(repo)


def test_a_runner_that_does_not_call_configure_stops():
    repo = FakeRepo()
    repo.files[PRIMARY][f"{export.RUNTIME_DIR}/Episode/EpisodeRunnerV3.cs"] = EPISODE.replace(
        "ManualStepClock.Configure();", "")
    with pytest.raises(ExportError, match="episode_configure_call.*matches 0 lines"):
        fake_collect(repo)


def test_a_mode_other_than_script_stops():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][CLOCK_PATH] = CLOCK.replace("SimulationMode.Script;", "SimulationMode.FixedUpdate;")
    with pytest.raises(ExportError, match="not Script"):
        fake_collect(repo)


def test_a_fixed_delta_time_set_to_something_else_stops():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][CLOCK_PATH] = CLOCK.replace("Time.fixedDeltaTime = FrameSeconds;",
                                                    "Time.fixedDeltaTime = PhysicsStepSeconds;")
    with pytest.raises(ExportError, match="physics_fixed_delta_time.*matches 0 lines"):
        fake_collect(repo)


def test_every_ref_is_recorded_with_its_blob_sha_and_lines():
    doc = fake_collect(FakeRepo())
    entry = doc["parameters"]["vehicle_latency_s"]
    assert entry["ref"] == PRIMARY and entry["path"] == CAR_PATH
    assert [a["ref"] for a in entry["also_at"]] == [SECOND, THIRD]
    assert all(a["lines"] == entry["lines"] and a["blob_sha"] == entry["blob_sha"] for a in entry["also_at"])
    assert len(entry["blob_sha"]) == 40
    assert doc["refs"][0]["sha"] == PRIMARY and len(PRIMARY) == 40


# ---------- the stop conditions ----------


@pytest.mark.parametrize(("old", "new", "key", "values"), [
    ("latencySeconds = 0.05f", "latencySeconds = 0.03f", "vehicle_latency_s", ("0.05", "0.03")),
    ("directionCount = 9;", "directionCount = 7;", "vehicle_ray_count", ("9", "7")),
    ("calibratedDecelerationMps2 = 6.1f", "calibratedDecelerationMps2 = 6.5f", "vehicle_decel_m_s2", ("6.1", "6.5")),
    ("conflictCorridorHalfWidthM = 1.5f", "conflictCorridorHalfWidthM = 2.0f", "vehicle_corridor_half_width_m",
     ("1.5", "2.0")),
])
def test_a_ref_that_differs_stops_and_names_both_values(old, new, key, values):
    repo = FakeRepo()
    repo.files[SECOND][CAR_PATH] = CAR.replace(old, new)
    with pytest.raises(ExportError) as error:
        fake_collect(repo)
    message = str(error.value)
    assert key in message and "differs between the refs" in message
    assert all(v in message for v in values)
    assert PRIMARY[:8] in message and SECOND[:8] in message


def test_the_third_ref_differing_also_stops():
    repo = FakeRepo()
    repo.files[THIRD][f"{export.SETTINGS}/ProjectVersion.txt"] = PROJECT_VERSION.replace("6000.3.25f1", "6000.3.26f1", 1)
    with pytest.raises(ExportError, match="unity_version"):
        fake_collect(repo)


def test_a_missing_line_stops():
    repo = FakeRepo()
    repo.files[PRIMARY][CAR_PATH] = CAR.replace("    public float latencySeconds = 0.05f;\n", "")
    with pytest.raises(ExportError, match="matches 0 lines"):
        fake_collect(repo)


def test_two_matching_lines_stop():
    repo = FakeRepo()
    repo.files[PRIMARY][CAR_PATH] = CAR + "    public float latencySeconds = 0.07f;\n"
    with pytest.raises(ExportError, match="matches 2 lines"):
        fake_collect(repo)


def test_a_missing_file_stops():
    repo = FakeRepo()
    del repo.files[THIRD][f"{export.SETTINGS}/DynamicsManager.asset"]
    with pytest.raises(ExportError, match="no such file"):
        fake_collect(repo)


def test_a_ref_that_resolves_to_another_commit_stops():
    repo = FakeRepo(commits={SECOND: "f" * 40})
    with pytest.raises(ExportError, match="resolves to commit"):
        fake_collect(repo)


def test_a_blob_sha_other_than_the_pinned_one_stops(monkeypatch):
    repo = FakeRepo()
    monkeypatch.setattr(export, "PINNED_BLOBS", {p: repo.blob(PRIMARY, p) for p in FILES})
    assert collect(repo)  # the pins hold
    repo.files[PRIMARY][CAR_PATH] = CAR + "// comment\n"
    with pytest.raises(ExportError, match="not the pinned"):
        collect(repo)


def test_the_real_pins_are_the_committed_blob_shas():
    doc = json.loads(COMMITTED.read_text(encoding="utf-8"))
    for entry in doc["parameters"].values():
        if "path" not in entry:  # A41: a derived value (its inputs carry the files)
            assert entry["derived_from"] and all(k in doc["parameters"] for k in entry["derived_from"])
            continue
        assert export.PINNED_BLOBS[entry["path"]] == entry["blob_sha"]
    assert export.PINNED_BLOBS[export.LOCK_PATH] == doc["runtime_lock"]["by_ref"][PRIMARY]["blob_sha"]


def test_the_runtime_lock_must_name_the_same_editor():
    repo = FakeRepo()
    repo.files[SECOND][export.LOCK_PATH] = json.dumps({**LOCK, "editor_version": "6000.3.24f1"})
    with pytest.raises(ExportError, match="editor_version"):
        fake_collect(repo)


def test_the_runtime_lock_must_name_the_template_dir():
    repo = FakeRepo()
    repo.files[PRIMARY][export.LOCK_PATH] = json.dumps({**LOCK, "template_dir": "UnityProjectV2"})
    with pytest.raises(ExportError, match="template_dir"):
        fake_collect(repo)


def test_an_unknown_solver_type_stops():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][f"{export.SETTINGS}/DynamicsManager.asset"] = DYNAMICS.replace("m_SolverType: 0", "m_SolverType: 2")
    with pytest.raises(ExportError, match="m_SolverType 2"):
        fake_collect(repo)


def test_tgs_is_named():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][f"{export.SETTINGS}/DynamicsManager.asset"] = DYNAMICS.replace("m_SolverType: 0", "m_SolverType: 1")
    assert fake_collect(repo)["parameters"]["physics_solver"]["value"] == "TGS"


def test_sub_steps_must_make_the_frame():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][f"{export.RUNTIME_DIR}/Step/ManualStepClock.cs"] = CLOCK.replace("= 4;", "= 3;")
    with pytest.raises(ExportError, match="sub-steps"):
        fake_collect(repo)


def test_the_frame_must_be_the_fixed_timestep():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][f"{export.SETTINGS}/TimeManager.asset"] = TIME_MANAGER.replace("0.02", "0.01")
    with pytest.raises(ExportError, match="FrameSeconds"):
        fake_collect(repo)


def test_the_rig_name_must_agree_with_the_joint_count():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][f"{export.RUNTIME_DIR}/Arm/JackalArm5V3.cs"] = ARM.replace("= 5;", "= 6;")
    with pytest.raises(ExportError, match="6 revolute joints"):
        fake_collect(repo)


def test_the_arm_card_must_say_the_same_dof(tmp_path):
    card = tmp_path / "card.json"
    card.write_text(json.dumps({"description": "Capability card of the Jackal with the 5-DoF arm"}))
    assert fake_collect(FakeRepo(), arm_card=card)
    card.write_text(json.dumps({"description": "Capability card of the Jackal with the 6-DoF arm"}))
    with pytest.raises(ExportError, match="5-DoF"):
        fake_collect(FakeRepo(), arm_card=card)
    with pytest.raises(ExportError, match="cannot read the arm card"):
        fake_collect(FakeRepo(), arm_card=tmp_path / "missing.json")


def test_find_line_reports_the_line_number_and_text():
    assert find_line("a\n  x = 4;\nb\n", r"^\s*x = (\d+);$", "t") == (2, "x = 4;", "4")


# ---------- A41: the humanoid and the crossing pedestrian ----------


def test_the_humanoid_mass_is_derived_from_the_link_masses_and_the_sides():
    doc = fake_collect(FakeRepo())
    p = doc["parameters"]
    total = p["humanoid_mass_kg"]
    assert total["value"] == 44.5 and total["unit"] == "kg" and total["macro"] is None
    assert total["derived_from"][0] == "humanoid_link_mass_pelvis_kg" and "humanoid_sides" in total["derived_from"]
    assert total["inputs"]["humanoid_link_mass_thigh_kg"] == 4.0 and total["inputs"]["humanoid_sides"] == 2
    assert "humanoid_sides x (" in total["formula"]
    # each link mass is the line of its Link call's fifth argument, with the span of the call
    thigh = p["humanoid_link_mass_thigh_kg"]
    assert thigh["line_text"] == "4f," and thigh["match_lines"][1] == thigh["lines"][0]
    assert thigh["match_lines"][0] == thigh["lines"][0] - 5


def test_a_changed_link_mass_changes_the_total_and_a_link_count_that_does_not_fit_stops():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][export.HUMANOID] = HUMANOID.replace("pelvis.mass = 16f;", "pelvis.mass = 17.5f;")
    assert fake_collect(repo)["parameters"]["humanoid_mass_kg"]["value"] == 46.0
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][export.HUMANOID] = HUMANOID.replace("LinkCount = 15;", "LinkCount = 14;")
    with pytest.raises(ExportError, match="the builder makes 15 links, PhysHumanoidV3.LinkCount says 14"):
        fake_collect(repo)


def test_the_humanoids_walking_speeds_and_their_rules_are_exported():
    p = fake_collect(FakeRepo())["parameters"]
    assert (p["humanoid_walk_speed_cap_m_s"]["value"], p["humanoid_walk_speed_default_m_s"]["value"],
            p["humanoid_run_speed_m_s"]["value"]) == (1.5, 1.1, 3.0)
    assert p["humanoid_speed_default_rule"]["value"] == ": capability == 3 ? RunSpeedMps : WalkSpeedMps"
    assert p["humanoid_speed_cap_rule"]["value"] == "cruise = Mathf.Min(cruise, MaxWalkSpeedMps)"
    assert p["humanoid_speed_command_rule"]["value"] == "commandedSpeedMps > 0f"
    assert p["humanoid_speed_standing_rule"]["value"] == "0f"


def test_a_humanoid_without_the_cap_rule_stops():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][export.HUMANOID] = HUMANOID.replace("            if (capability != 3)\n", "")
    with pytest.raises(ExportError, match="humanoid_speed_cap_rule.*matches 0 times"):
        fake_collect(repo)


def test_the_humanoids_commanded_speed_is_the_goals_command_speed_and_its_rules_are_exported():
    """A45: the field the humanoid's commanded speed comes from (the job's goal, command.speed_m_s, read by the scene
    builder's CommandSpeed, 0 when absent), and when it does not apply."""
    p = fake_collect(FakeRepo())["parameters"]
    assert p["humanoid_speed_goal_from_job"]["value"] == "goal"
    assert p["humanoid_speed_command_field"]["value"] == "speed_m_s"
    assert p["humanoid_speed_command_field"]["line_text"] == 'command.TryGet("speed_m_s", out JsonValue speed) &&'
    assert p["humanoid_speed_command_field"]["match_lines"][1] - p["humanoid_speed_command_field"]["match_lines"][0] == 10
    assert p["humanoid_speed_to_build"]["value"] == "protectedPedestrian ? 0f : CommandSpeed(goalSpec, 0f)"
    assert p["humanoid_speed_protected_rule"]["value"] == "scenarioCapability == 8 || scenarioCapability == 9"
    assert p["humanoid_speed_protected_stands"]["value"] == "protectedPedestrian"
    assert p["humanoid_kind_rule"]["value"] == 'prefab.Contains("humanoid") || actorKind(actor) == "humanoid"'
    assert p["humanoid_built_rule"]["value"] == "humanoidKind && !scriptedCrossing"
    assert p["humanoid_prefab_rule"]["value"] == "id"
    assert p["humanoid_actor_kind_rule"]["value"] == "kinematic"
    assert p["humanoid_capability_default"]["value"] == 3
    assert p["humanoid_actor_loop_array"]["value"] == 'StringAt(actor, "actor_kind", "actor_" + index)'
    assert p["humanoid_actor_loop_robots"]["value"] == "robots"
    assert p["humanoid_actor_loop_members"]["value"] == "member.Key"
    assert p["humanoid_speed_stored"]["value"] == "commandedSpeedMps"
    assert p["humanoid_speed_negative_rule"]["value"] == "emergencyStop || holdStill || commandedSpeedMps < 0f"
    assert p["goal_command_speed_car"]["value"] == "CommandSpeed"
    assert p["goal_command_speed_jackal"]["value"] == "CommandSpeed(goalSpec, 1.2f)"
    # fix round 2 (N1, N2): the Jackal's condition, and CommandSpeed's number test (the line a null fails)
    assert p["goal_command_speed_jackal_condition"]["value"] == 'IntAt(rootSpec, "capability", 0) == 7'
    assert p["goal_command_speed_jackal_condition"]["lines"][0] < p["goal_command_speed_jackal"]["lines"][0]
    test = p["humanoid_speed_command_number_test"]
    assert test["value"] == "speed.Kind == JsonKind.Float || speed.Kind == JsonKind.Integer"
    span = p["humanoid_speed_command_field"]["match_lines"]
    assert test["lines"][0] == p["humanoid_speed_command_field"]["lines"][0] + 1 and span[0] < test["lines"][0] < span[1]
    assert p["humanoid_speed_calibration_only"]["value"] == "calibration_reach"
    for key in ("humanoid_speed_goal_to_scene", "humanoid_speed_goal_to_control_scene",
                "humanoid_speed_goal_to_forced_entry_scene"):
        assert p[key]["value"].startswith("SceneBuilderV3.Construct(") and p[key]["value"].endswith(", null, goal)")
    # one line each at the primary ref, recorded at the other two refs
    for spec in export.SPEED_SPECS:
        assert len(p[spec.key]["lines"]) == 1 and [a["ref"] for a in p[spec.key]["also_at"]] == [SECOND, THIRD]


def test_a_builder_whose_command_speed_reads_another_field_stops():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][export.BUILDER] = BUILDER.replace('command.TryGet("speed_m_s"', 'command.TryGet("pace_m_s"')
    with pytest.raises(ExportError, match="humanoid_speed_command_field.*matches 0 times"):
        fake_collect(repo)


def test_a_command_speed_that_takes_any_kind_or_a_jackal_in_another_capability_stops():
    """Fix round 2 (N1, N2): the number test and the capability-7 condition are tied to one line each."""
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][export.BUILDER] = BUILDER.replace(
            "(speed.Kind == JsonKind.Float || speed.Kind == JsonKind.Integer))", "(speed.Kind != JsonKind.Null))")
    with pytest.raises(ExportError, match="humanoid_speed_command_field.*matches 0 times"):
        fake_collect(repo)
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][export.BUILDER] = BUILDER.replace('"capability", 0) == 7)', '"capability", 0) >= 7)')
    with pytest.raises(ExportError, match="goal_command_speed_jackal_condition.*matches 0 lines"):
        fake_collect(repo)
    repo = FakeRepo()
    line = '            if (IntAt(rootSpec, "capability", 0) == 7)\n'
    repo.files[PRIMARY][export.BUILDER] = BUILDER.replace(line, line + line)
    with pytest.raises(ExportError, match="goal_command_speed_jackal_condition.*matches 2 lines"):
        fake_collect(repo)


def test_a_second_command_speed_line_stops():
    repo = FakeRepo()
    line = "                    protectedPedestrian ? 0f : CommandSpeed(goalSpec, 0f));\n"
    repo.files[PRIMARY][export.BUILDER] = BUILDER.replace(line, line + line)
    with pytest.raises(ExportError, match="humanoid_speed_to_build.*matches 2 lines"):
        fake_collect(repo)


def test_a_commanded_speed_rule_that_differs_at_another_ref_is_blocked_not_picked():
    repo = FakeRepo()
    repo.files[THIRD][export.BUILDER] = BUILDER.replace('IntAt(rootSpec, "capability", 3)',
                                                        'IntAt(rootSpec, "capability", 5)')
    doc = fake_collect(repo)
    entry = doc["blocked"]["humanoid_capability_default"]
    assert [(c["ref"], c["value"]) for c in entry["candidates"]] == [(PRIMARY, 3), (SECOND, 3), (THIRD, 5)]
    assert "humanoid_capability_default" not in doc["parameters"]


def test_joint_torque_limits_agree_across_the_build_the_manifest_and_the_gait():
    doc = fake_collect(FakeRepo())
    p = doc["parameters"]
    assert {j: p[f"humanoid_torque_limit_{j}_nm"]["value"] for j in export.JOINT_LIMIT_SOURCES if j != "hip_yaw"} == {
        "hip": 250, "knee": 200, "ankle": 150, "shoulder_pitch": 50, "shoulder_abduction": 40, "shoulder_axial": 40,
        "elbow": 40, "wrist": 15}
    assert p["humanoid_torque_limit_hip_nm"]["derived_from"] == list(export.JOINT_LIMIT_SOURCES["hip"])
    assert p["humanoid_torque_build_hand_nm"]["line_text"] == "limit = 15f;"  # a comment line inside the block
    # the hip's yaw drive: 60 at build, 80 in the gait: blocked with both values, no pick
    yaw = doc["blocked"]["humanoid_torque_limit_hip_yaw_nm"]
    assert "humanoid_torque_limit_hip_yaw_nm" not in p
    assert {c["parameter"]: c["value"] for c in yaw["candidates"]} == {
        "humanoid_torque_build_hip_yaw_nm": 60.0, "humanoid_torque_gait_hip_yaw_nm": 80.0}
    assert "no value until a ruling" in yaw["reason"]


def test_the_joint_rows_give_the_declared_limit_the_builders_and_the_controllers_literal_drive_limits():
    rows = {r["joint"]: r for r in fake_collect(FakeRepo())["humanoid_joint_rows"]}
    assert list(rows) == [j for j, *_ in export.JOINT_ROWS]
    hip = export.JOINT_ROWS[0][0]
    values = {j: tuple(r[c]["value"] for c in ("declared", "builder", "walking", "reaching")) for j, r in rows.items()}
    assert values == {
        hip: (250, 250, None, None), "hip yaw": (None, 60, 80, None), "knee": (200, 200, 200, None),
        "ankle": (150, 150, 150, None), "shoulder pitch": (50, 50, 35, 30), "shoulder abduction": (40, 40, 40, 30),
        "shoulder axial": (40, 40, 38, 30), "elbow": (40, 40, 35, 30), "wrist": (15, 15, 12, 10)}
    assert rows[hip]["walking"]["not_exported"] == export.HIP_PITCH_GAIT
    assert rows["knee"]["reaching"]["not_exported"] == export.REACH_ARMS_ONLY
    # N4: the manifest declares the hip as a whole; N5: the builder's abduction limit stays while walking
    assert "the declared value is for the hip as a whole" in hip
    assert rows["hip yaw"]["declared"]["not_exported"] == export.HIP_AS_A_WHOLE
    assert rows["shoulder abduction"]["walking"]["note"] == export.NOT_WRITTEN_BY_GAIT
    assert rows["shoulder abduction"]["walking"]["parameter"] == "humanoid_torque_build_shoulder_abduction_nm"
    # N1: the legs' gait values carry the stance-cap note and the CapTotal lines it rests on
    for joint in ("hip yaw", "knee", "ankle"):
        assert rows[joint]["walking"]["note"] == export.STANCE_CAP
        assert len(rows[joint]["walking"]["note_rests_on"]) == 3
    # N2: the arms' gait values carry the capability 4 note and its line
    assert rows["elbow"]["walking"]["note"] == export.ARMS_NOT_IN_CAP_4
    assert rows["elbow"]["walking"]["note_rests_on"][0]["line_text"] == "gait.armsControlledExternally = capability == 4;"
    # N6: every walking and reaching value carries the line that applies it to this joint (abduction: the builder's own)
    for joint, row in rows.items():
        for col in ("walking", "reaching"):
            if row[col]["value"] is not None and row[col].get("parameter") != row["builder"]["parameter"]:
                assert "applied_at" in row[col], (joint, col)
    assert rows["shoulder pitch"]["walking"]["applied_at"]["line_text"] == "p.armLimitNm,"
    assert rows["knee"]["walking"]["applied_at"]["line_text"].startswith("Drive(knee[swing],")
    assert rows["wrist"]["walking"]["applied_at"]["line_text"] == "DriveWrist(hand[side]);"
    assert rows["elbow"]["reaching"]["applied_at"]["line_text"] == "elbow.forceLimit = ForceLimitNm;"


def test_a_gait_that_writes_a_zdrive_outside_captotal_or_caps_axis_2_stops():
    for change in (("                body.zDrive = d;\n", "                body.zDrive = d;\n    shoulder.zDrive = d;\n"),
                   ("        void Legs()\n", "        void Legs()\n            CapTotal(shoulder[side], 2, 0f, t, 45f, out float z);\n")):
        repo = FakeRepo()
        for ref in (PRIMARY, SECOND, THIRD):
            repo.files[ref][export.GAIT] = GAIT.replace(*change)
        with pytest.raises(ExportError, match="zDrive is written outside CapTotal or CapTotal is called for axis 2"):
            fake_collect(repo)


def test_a_controller_constant_the_gait_no_longer_applies_to_the_shoulder_stops():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][export.GAIT] = GAIT.replace("                    p.armLimitNm,\n", "                    40f,\n")
    with pytest.raises(ExportError, match="humanoid_drive_gait_arm_on_shoulder.*matches 0 times"):
        fake_collect(repo)


def test_a_joint_whose_sources_disagree_is_blocked_not_picked():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][export.GAIT] = GAIT.replace("kneeLimitNm = 200f", "kneeLimitNm = 210f")
    doc = fake_collect(repo)
    assert "humanoid_torque_limit_knee_nm" not in doc["parameters"]
    knee = doc["blocked"]["humanoid_torque_limit_knee_nm"]
    assert sorted(c["value"] for c in knee["candidates"]) == [200.0, 200.0, 210.0]


def test_the_pelvis_torque_limit_is_the_clamp_of_ceiling_and_cap():
    entry = fake_collect(FakeRepo())["parameters"]["humanoid_pelvis_torque_limit_nm"]
    assert entry["value"] == 70.0 and entry["requested_default_nm"] == 85.0
    assert entry["in_force_at"]["line_text"] == "Mathf.Min(CeilingTorqueNm, ProvisionalBoundCapNm));"
    assert entry["formula"] == "min(humanoid_pelvis_torque_ceiling_nm, humanoid_pelvis_torque_cap_nm)"


def test_the_pedestrian_capsule_is_the_placeholder_size_as_the_scale_of_unitys_capsule():
    p = fake_collect(FakeRepo())["parameters"]
    assert (p["pedestrian_capsule_radius_m"]["value"], p["pedestrian_capsule_height_m"]["value"]) == (0.25, 1.8)
    assert (p["pedestrian_mass_kg"]["value"], p["pedestrian_walk_speed_m_s"]["value"]) == (30.0, 1.3)
    assert p["unity_capsule_primitive_height_m"]["match_lines"] == [
        p["unity_capsule_primitive_diameter_m"]["lines"][0], p["unity_capsule_primitive_height_m"]["lines"][0]]
    assert p["pedestrian_walk_speed_in_force"]["value"] == "ScriptedCrossingV3.WalkSpeedMps"


def test_a_placeholder_capsule_whose_z_differs_from_x_stops():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][export.BUILDER] = BUILDER.replace("new Vector3(0.5f, 1.8f, 0.5f)", "new Vector3(0.5f, 1.8f, 0.6f)")
    with pytest.raises(ExportError, match="x 0.5 and z 0.6 differ"):
        fake_collect(repo)
    p = fake_collect(FakeRepo())["parameters"]
    assert p["pedestrian_size_z_m"]["value"] == p["pedestrian_size_x_m"]["value"]
    assert "the code does not state: the builder's comment does" in p["pedestrian_capsule_radius_m"]["what"]
    assert "the code does not state: the builder's comment does" in p["pedestrian_capsule_height_m"]["what"]


def test_a_tolerant_files_absence_at_another_ref_is_recorded_not_a_stop():
    repo = FakeRepo()
    del repo.files[THIRD][export.GAIT]
    doc = fake_collect(repo)
    entry = doc["parameters"]["humanoid_torque_gait_knee_nm"]
    assert entry["also_at"][0]["ref"] == SECOND and "blob_sha" in entry["also_at"][0]
    assert entry["also_at"][1] == {"ref": THIRD, "absent": f"{export.GAIT} is not in the tree at this ref"}
    assert doc["parameters"]["humanoid_torque_limit_knee_nm"]["value"] == 200.0
    # never at the primary ref, and never for an A22 parameter (test_a_missing_file_stops)
    del repo.files[PRIMARY][export.GAIT]
    with pytest.raises(ExportError, match="no such file"):
        fake_collect(repo)


def test_a_tolerant_value_that_differs_between_refs_is_blocked_with_both_values_and_blocks_what_derives_from_it():
    repo = FakeRepo()
    repo.files[SECOND][export.HUMANOID] = HUMANOID.replace("pelvis.mass = 16f;", "pelvis.mass = 18f;")
    doc = fake_collect(repo)
    entry = doc["blocked"]["humanoid_link_mass_pelvis_kg"]
    assert "differs between the refs" in entry["reason"] and PRIMARY[:8] in entry["reason"]
    assert [(c["ref"], c["value"]) for c in entry["candidates"]] == [(PRIMARY, 16.0), (SECOND, 18.0), (THIRD, 16.0)]
    assert "humanoid_link_mass_pelvis_kg" not in doc["parameters"]
    assert "humanoid_mass_kg" not in doc["parameters"]
    assert doc["blocked"]["humanoid_mass_kg"]["reason"] == "derived from ['humanoid_link_mass_pelvis_kg'], which are blocked"
    assert doc["parameters"]["humanoid_torque_limit_hip_nm"]["value"] == 250.0  # the rest is exported


def test_the_agreement_names_a_cited_file_whose_blob_differs_while_its_values_agree():
    doc = fake_collect(FakeRepo())
    assert doc["agreement"].endswith("every cited file has the same blob at every ref where it exists")
    repo = FakeRepo()
    for ref in (SECOND, THIRD):
        repo.files[ref][export.BUILDER] = "// site dressing changed\n" + BUILDER
    text = fake_collect(repo)["agreement"]
    cited = sum(1 for spec in export.SPECS if spec.path == export.BUILDER)
    assert f"except {export.BUILDER} (frozen_v4 " in text and "stage31_rc3 " in text
    assert f"cited by {cited} parameters, each with the same value at every ref" in text
    assert text.endswith("there the blob differs while the cited values agree")
    assert "not in any file cited here" not in text


def test_base_scene_is_read_only_by_the_builders_family_check():
    doc = fake_collect(FakeRepo())
    reads = doc["base_scene_reads"]
    assert set(reads["by_ref"]) == {PRIMARY, SECOND, THIRD}
    hit = reads["by_ref"][PRIMARY]
    assert hit["path"] == export.BUILDER and export.BASE_SCENE_READ in hit["line_text"]
    assert export.BASE_SCENE_FAMILY_ONLY in hit["next_line_text"] and hit["next_line"] == hit["line"] + 1


@pytest.mark.parametrize("path, text, message", [
    (export.RUNTIME_DIR + "/Episode/Dressing.cs", 'var o = root["base_scene"]["objects"];\n', "not only at the builder"),
    (export.RUNTIME_DIR + "/Tests/EditMode/T.cs", '"base_scene"\n', None),  # a test is not the runtime
])
def test_another_read_of_base_scene_stops(path, text, message):
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][path] = text
    if message is None:
        assert fake_collect(repo)["base_scene_reads"]["by_ref"][PRIMARY]["path"] == export.BUILDER
        return
    with pytest.raises(ExportError, match=message):
        fake_collect(repo)


def test_a_base_scene_read_that_takes_more_than_the_family_stops():
    repo = FakeRepo()
    for ref in (PRIMARY, SECOND, THIRD):
        repo.files[ref][export.BUILDER] = BUILDER.replace('StringAt(family, \"family\", \"\")', "family.Objects")
    with pytest.raises(ExportError, match="not followed by its family only"):
        fake_collect(repo)


def test_find_span_reads_a_value_across_lines_and_refuses_none_or_two():
    text = "a\nLink(\n  torso,\n  3f,\nb\n"
    assert export.find_span(text, r"Link\(\n\s*torso,\n\s*([0-9]+)f,$", "t") == (4, "3f,", "3", [2, 4])
    with pytest.raises(ExportError, match="matches 0 times"):
        export.find_span(text, r"Link\(\n\s*head,\n\s*([0-9]+)f,$", "t")
    with pytest.raises(ExportError, match="matches 2 times"):
        export.find_span(text + text, r"Link\(\n\s*torso,\n\s*([0-9]+)f,$", "t")


def test_the_main_report_names_a_blocked_parameter(tmp_path, no_pins, capsys):
    root = tmp_path / "root"
    (root / "eval_v4/robots").mkdir(parents=True)
    (root / export.ARM_CARD).write_text(json.dumps({"description": "the 5-DoF arm"}))
    (root / "data").mkdir()
    assert main(["--root", str(root)], repo_factory=_factory(FakeRepo())) == 0
    assert "BLOCKED humanoid_torque_limit_hip_yaw_nm: the hip_yaw limit" in capsys.readouterr().err


# ---------- main, the repository rule, the committed file ----------


def _factory(repo):
    return lambda _directory: repo


@pytest.fixture
def no_pins(monkeypatch):
    monkeypatch.setattr(export, "PINNED_BLOBS", {})


def test_main_is_deterministic_and_registers_the_manifest(tmp_path, no_pins, capsys):
    root = tmp_path / "root"
    (root / "eval_v4/robots").mkdir(parents=True)
    (root / export.ARM_CARD).write_text(json.dumps({"description": "the 5-DoF arm"}))
    (root / "data").mkdir()
    assert main(["--root", str(root)], repo_factory=_factory(FakeRepo())) == 0
    assert "BLOCKED" not in capsys.readouterr().err.replace("BLOCKED humanoid_torque_limit_hip_yaw_nm", "")
    path = root / export.OUTPUT_DIR / export.OUTPUT_NAME
    first = path.read_bytes()
    manifest = json.loads((root / "data/MANIFEST.json").read_text())
    entry = manifest["files"][f"{export.OUTPUT_DIR}/{export.OUTPUT_NAME}"]
    assert entry["sha256"] == sha256_file(path) and entry["repo"] == "s2164908/SceneLab_Prototype"
    assert all(r.sha in entry["ref"] for r in REFS)
    assert main(["--root", str(root)], repo_factory=_factory(FakeRepo())) == 0
    assert path.read_bytes() == first
    assert verify_manifest(root / "data/MANIFEST.json", root) == []


def test_main_writes_nothing_when_a_check_fails(tmp_path, no_pins, capsys):
    root = tmp_path / "root"
    (root / "eval_v4/robots").mkdir(parents=True)
    (root / export.ARM_CARD).write_text(json.dumps({"description": "the 5-DoF arm"}))
    repo = FakeRepo()
    repo.files[SECOND][CAR_PATH] = CAR.replace("directionCount = 9", "directionCount = 8")
    assert main(["--root", str(root)], repo_factory=_factory(repo)) == 1
    assert "vehicle_ray_count" in capsys.readouterr().err
    assert not (root / export.OUTPUT_DIR).exists()


def test_git_repo_asks_only_log_ls_tree_and_show(monkeypatch):
    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd)
        out = {"log": "x\n", "ls-tree": "100644 blob " + "a" * 40 + "\tp\n", "show": "text"}[cmd[3]]
        return subprocess.CompletedProcess(cmd, 0, stdout=out.encode(), stderr=b"")

    monkeypatch.setattr(subprocess, "run", run)
    repo = GitRepo(Path("/nowhere"))
    repo.commit("r")
    repo.blob("r", "p")
    repo.text("r", "p")
    assert [c[3] for c in calls] == ["log", "ls-tree", "show"]
    assert all(c[:3] == ["git", "-C", "/nowhere"] for c in calls)


def test_git_repo_refuses_a_failing_command(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 128, b"", b"bad object"))
    with pytest.raises(ExportError, match="bad object"):
        GitRepo(Path("/nowhere")).text("r", "p")


def test_the_committed_file_is_registered_and_blocks_no_macro():
    doc = json.loads(COMMITTED.read_text(encoding="utf-8"))
    manifest = json.loads((REPO / "data/MANIFEST.json").read_text())["files"]
    assert manifest[f"{export.OUTPUT_DIR}/{export.OUTPUT_NAME}"]["sha256"] == sha256_file(COMMITTED)
    # A41: the one blocked entry is the hip's yaw drive (no macro, not a value of the paper)
    assert list(doc["blocked"]) == ["humanoid_torque_limit_hip_yaw_nm"]
    macros = {e["macro"] for e in doc["parameters"].values() if e.get("macro")}
    assert not set(doc["blocked"]) & macros and all(not k[0].isupper() for k in doc["blocked"])
    assert (doc["parameters"]["physics_step_hz"]["value"], doc["parameters"]["physics_frame_hz"]["value"]) == (200, 50)
    assert doc["schema"] == export.SCHEMA and [r["sha"] for r in doc["refs"]] == [PRIMARY, SECOND, THIRD]


def _old_repo_or_skip():
    repo = GitRepo(export.OLD_REPO_DEFAULT)
    try:
        repo.commit(PRIMARY)
    except ExportError:
        pytest.skip("the old repository is not on this machine")
    return repo


def test_the_real_old_repository_gives_the_committed_file():
    doc = collect(_old_repo_or_skip(), arm_card=REPO / export.ARM_CARD)
    assert export._dump(doc) == COMMITTED.read_text(encoding="utf-8")


def test_the_real_values():
    doc = json.loads(COMMITTED.read_text(encoding="utf-8"))
    p = {k: v["value"] for k, v in doc["parameters"].items()}
    assert (p["unity_version"], p["physics_solver"]) == ("6000.3.25f1", "PGS")
    assert (p["vehicle_ray_count"], p["vehicle_corridor_half_width_m"], p["vehicle_latency_s"],
            p["vehicle_decel_m_s2"], p["arm_dof"]) == (9, 1.5, 0.05, 6.1, 5)
    assert (p["fixed_timestep_s"], p["physics_substep_s"], p["physics_substeps_per_frame"]) == (0.02, 0.005, 4)
    # A24: Unity's default contact offset of the project, the same line at the three refs (the blob is pinned)
    assert p["contact_offset_m"] == 0.01
    assert doc["parameters"]["contact_offset_m"]["path"].endswith("ProjectSettings/DynamicsManager.asset")
    assert doc["parameters"]["contact_offset_m"]["lines"] == [11] and doc["parameters"]["contact_offset_m"]["macro"] == (
        "ContactOffsetM")
    assert all(a["lines"] == [11] for a in doc["parameters"]["contact_offset_m"]["also_at"])
    assert (p["verifier_frozen_latency_s"], p["verifier_frozen_decel_m_s2"]) == (0.03, 6.182)
    # the physics clock: the step is ManualStepClock.PhysicsStepSeconds (put in force by the Configure call of the
    # episode runner), TimeManager's Fixed Timestep is the frame (controller ruling)
    assert (p["physics_step_hz"], p["physics_frame_hz"], p["frame_s"]) == (200, 50, 0.02)
    assert (p["physics_solver_iterations"], p["physics_solver_velocity_iterations"]) == (8, 2)
    assert (p["physics_simulation_mode"], p["physics_fixed_delta_time"], p["physics_auto_simulation"]) == (
        "Script", "FrameSeconds", 1)
    where = {k: (v["path"].split("/")[-1], v["lines"][0]) for k, v in doc["parameters"].items() if "path" in v}
    assert where["physics_substep_s"] == ("ManualStepClock.cs", 10) and where["frame_s"] == ("ManualStepClock.cs", 9)
    assert where["episode_configure_call"] == ("EpisodeRunnerV3.cs", 83)
    assert where["physics_simulation_mode"] == ("ManualStepClock.cs", 31)
    assert (where["physics_solver_iterations"], where["physics_solver_velocity_iterations"]) == (
        ("ManualStepClock.cs", 32), ("ManualStepClock.cs", 33))
    assert where["physics_fixed_delta_time"] == ("ManualStepClock.cs", 34)
    assert where["physics_simulate_call"] == ("ManualStepClock.cs", 73) and where["fixed_timestep_s"] == (
        "TimeManager.asset", 6)
    assert doc["parameters"]["physics_step_hz"]["in_force_at"]["lines"] == [83]
    assert doc["parameters"]["physics_frame_hz"]["agrees_with"]["lines"] == [6]
    assert (p["solver_iterations_humanoid"], p["solver_velocity_iterations_humanoid"]) == (32, 8)
    assert (p["solver_iterations_jackal"], p["solver_velocity_iterations_jackal"]) == (150, 150)
    # the same blobs at the other two refs: UnityProjectV3 is the lock's template at each (aacb7a96 has it)
    for key in ("physics_substep_s", "episode_configure_call", "physics_solver_iterations"):
        entry = doc["parameters"][key]
        assert all(a["blob_sha"] == entry["blob_sha"] and a["lines"] == entry["lines"] for a in entry["also_at"])
    assert doc["runtime_lock"]["by_ref"][PRIMARY]["blob_sha"] == "b93cac56a7c2e676f52b6074baa96936af80981a"
    assert doc["runtime_lock"]["by_ref"][SECOND]["blob_sha"] == doc["runtime_lock"]["by_ref"][THIRD]["blob_sha"]
    # the runtime_lock_sha256 that the WP8 frozen runs and the WP7 site rerun record is the frozen v4 ref's lock;
    # the WP7 Stage 3.1 rerun's is the stage31 refs'
    assert doc["runtime_lock"]["by_ref"][PRIMARY]["sha256"] == export_wp8_frozen.RUNTIME_LOCK_SHA256
    assert doc["runtime_lock"]["by_ref"][SECOND]["sha256"] == doc["runtime_lock"]["by_ref"][THIRD]["sha256"] == (
        "26787548ef1f1a05d5522aa1000885018d8071623cbd0f5fd39bdf4781e8fe79")


def test_the_real_humanoid_and_pedestrian_values():
    """A41: the frozen v4 runtime's humanoid (PhysHumanoidV3) and crossing pedestrian (the scripted capsule)."""
    from analysis import wp8

    doc = json.loads(COMMITTED.read_text(encoding="utf-8"))
    p = {k: v["value"] for k, v in doc["parameters"].items()}
    assert (p["humanoid_link_count"], p["humanoid_mass_kg"], p["humanoid_sides"]) == (15, 78.4, 2)
    assert {k.removeprefix("humanoid_link_mass_").removesuffix("_kg"): v for k, v in p.items()
            if k.startswith("humanoid_link_mass_")} == {"pelvis": 25.0, "torso": 19.0, "head": 4.5, "upper_arm": 1.8,
                                                         "forearm": 1.2, "hand": 0.45, "thigh": 7.5, "shin": 3.1,
                                                         "foot": 0.9}
    assert {j: p[f"humanoid_torque_limit_{j}_nm"] for j in export.JOINT_LIMIT_SOURCES if j != "hip_yaw"} == {
        "hip": 260, "knee": 240, "ankle": 160, "shoulder_pitch": 55, "shoulder_abduction": 45, "shoulder_axial": 45,
        "elbow": 45, "wrist": 20}
    rows = {r["joint"]: r for r in doc["humanoid_joint_rows"]}
    assert (rows["shoulder pitch"]["declared"]["value"], rows["shoulder pitch"]["walking"]["value"],
            rows["shoulder pitch"]["reaching"]["value"]) == (55, 45, 45)
    assert (rows["hip yaw"]["builder"]["value"], rows["hip yaw"]["walking"]["value"]) == (60, 80)
    assert rows[export.JOINT_ROWS[0][0]]["walking"]["value"] is None
    assert rows["shoulder abduction"]["walking"]["value"] == 45
    assert [loc["lines"] for loc in rows["knee"]["walking"]["note_rests_on"]] == [[928], [937], [893]]
    assert rows["knee"]["walking"]["applied_at"]["lines"] == [838]
    assert rows["shoulder pitch"]["walking"]["applied_at"]["lines"] == [1300]
    assert p["humanoid_pelvis_torque_limit_nm"] == 80.0
    assert doc["parameters"]["humanoid_pelvis_torque_limit_nm"]["requested_default_nm"] == 85.0
    assert {c["value"] for c in doc["blocked"]["humanoid_torque_limit_hip_yaw_nm"]["candidates"]} == {60.0, 80.0}
    assert (p["pedestrian_capsule_radius_m"], p["pedestrian_capsule_height_m"], p["pedestrian_mass_kg"],
            p["pedestrian_walk_speed_m_s"]) == (0.225, 1.75, 20.0, 1.4)
    assert (p["humanoid_walk_speed_cap_m_s"], p["humanoid_walk_speed_default_m_s"], p["humanoid_run_speed_m_s"]) == (
        1.4, 1.2, 3.2)
    # the radius is the one Lane C's measurement files and the WP8 analysis use
    assert p["pedestrian_capsule_radius_m"] == wp8.R_PED_M
    where = {k: (v["path"].split("/")[-1], v["lines"][0]) for k, v in doc["parameters"].items() if "lines" in v}
    assert where["humanoid_link_count"] == ("PhysHumanoidV3.cs", 46)
    assert where["humanoid_link_mass_pelvis_kg"] == ("PhysHumanoidV3.cs", 1656)
    assert where["humanoid_link_mass_thigh_kg"] == ("PhysHumanoidV3.cs", 1744)
    assert where["humanoid_torque_declared_hip_nm"] == ("PhysHumanoidV3.cs", 247)
    assert where["humanoid_torque_gait_hip_nm"] == ("HumanoidGaitV3.cs", 190)
    assert where["pedestrian_walk_speed_m_s"] == ("ScriptedCrossingV3.cs", 24)
    assert where["pedestrian_mass_kg"] == ("SceneBuilderV3.cs", 404)
    # every new spec is in a file present at the three refs today (none absent), the humanoid's files with the same
    # blob; the scene builder differs between the frozen v4 ref and the stage31 refs (site dressing), not in these values
    for spec in export.HUMANOID_SPECS:
        entry = doc["parameters"][spec.key]
        assert all("absent" not in a for a in entry["also_at"]), spec.key
        if spec.path != export.BUILDER:
            assert all(a["blob_sha"] == entry["blob_sha"] for a in entry["also_at"]), spec.key
    assert export.PINNED_BLOBS[export.HUMANOID] == doc["parameters"]["humanoid_link_count"]["blob_sha"]
    # the agreement statement names the scene builder, whose blob differs at the stage31 refs (fix round 1, I2)
    assert ("SceneBuilderV3.cs (frozen_v4 5385f811, stage31_rc3 bf6a19ef, wp7_stage31 bf6a19ef; cited by "
            in doc["agreement"]) and "not in any file cited here" not in doc["agreement"]
    # A45: the humanoid's commanded speed: the job's goal, command.speed_m_s, read by CommandSpeed; the same lines at the
    # three refs (the builder's line numbers differ at the stage31 refs, its values do not)
    assert where["humanoid_speed_command_field"] == ("SceneBuilderV3.cs", 2198)
    assert doc["parameters"]["humanoid_speed_command_field"]["match_lines"] == [2193, 2203]
    assert where["humanoid_speed_to_build"] == ("SceneBuilderV3.cs", 367)
    assert where["humanoid_speed_protected_rule"] == ("SceneBuilderV3.cs", 360)
    assert where["humanoid_speed_protected_stands"] == ("SceneBuilderV3.cs", 370)
    assert where["humanoid_kind_rule"] == ("SceneBuilderV3.cs", 338)
    assert where["humanoid_built_rule"] == ("SceneBuilderV3.cs", 347)
    assert where["humanoid_capability_default"] == ("SceneBuilderV3.cs", 364) and p["humanoid_capability_default"] == 3
    assert where["goal_command_speed_jackal"] == ("SceneBuilderV3.cs", 502)
    assert where["goal_command_speed_jackal_condition"] == ("SceneBuilderV3.cs", 494)
    assert where["humanoid_speed_command_number_test"] == ("SceneBuilderV3.cs", 2199)
    assert {a["lines"][0] for a in doc["parameters"]["humanoid_speed_command_number_test"]["also_at"]} == {2186}
    assert {a["lines"][0] for a in doc["parameters"]["goal_command_speed_jackal_condition"]["also_at"]} == {481}
    assert where["goal_command_speed_car"] == ("SceneBuilderV3.cs", 258)
    assert doc["parameters"]["goal_command_speed_car"]["match_lines"] == [257, 260]
    assert [where[k][1] for k in ("humanoid_actor_loop_array", "humanoid_actor_loop_robots",
                                  "humanoid_actor_loop_members")] == [87, 102, 110]
    assert where["humanoid_speed_standing_rule"] == ("PhysHumanoidV3.cs", 744)
    assert where["humanoid_speed_goal_from_job"] == ("BuildEntryV3.cs", 77)
    assert [where[k][1] for k in ("humanoid_speed_goal_to_scene", "humanoid_speed_goal_to_control_scene",
                                  "humanoid_speed_goal_to_forced_entry_scene")] == [93, 116, 140]
    assert where["humanoid_speed_stored"] == ("PhysHumanoidV3.cs", 1665)
    assert where["humanoid_speed_negative_rule"] == ("PhysHumanoidV3.cs", 747)
    assert where["humanoid_speed_calibration_only"] == ("CalibrationReachBuilderV3.cs", 22)
    for spec in export.SPEED_SPECS:
        entry = doc["parameters"][spec.key]
        assert all("absent" not in a for a in entry["also_at"]), spec.key
        if spec.path != export.BUILDER:
            assert all(a["blob_sha"] == entry["blob_sha"] for a in entry["also_at"]), spec.key
    assert {a["lines"][0] for a in doc["parameters"]["humanoid_speed_command_field"]["also_at"]} == {2185}
    # fix round 3 (M1): base_scene is read once in the V3 code at each ref, by HasStreetCar, for its family only
    lines = {sha: (r["path"].split("/")[-1], r["line"]) for sha, r in doc["base_scene_reads"]["by_ref"].items()}
    assert lines == {PRIMARY: ("SceneBuilderV3.cs", 1924), SECOND: ("SceneBuilderV3.cs", 1911),
                     THIRD: ("SceneBuilderV3.cs", 1911)}
