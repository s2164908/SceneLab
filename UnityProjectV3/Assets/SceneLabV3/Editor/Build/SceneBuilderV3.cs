// Deterministic v3 world scaffold. Every walkable/drivable surface is a box. Actors use admitted
// prefabs when present and explicit placeholders otherwise; placeholder status is written to the
// build manifest and is never reported as a physical qualification.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using SceneLab.V3.Arm;
using SceneLab.V3.Episode;
using SceneLab.V3.Hazards;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Materials;
using SceneLab.V3.Safety;
using SceneLab.V3.Spec;
using SceneLab.V3.Vehicle;
using SceneLab.V3.Water;
using UnityEngine;

namespace SceneLab.V3.Editor.Build
{
    public sealed class SceneBuildResultV3
    {
        public GameObject Root;
        public readonly List<JsonValue> Bodies = new List<JsonValue>();
        public JsonValue MaterialManifest;
        // One record per declared joint (scene.joints), in declaration order.
        public readonly List<JsonValue> Joints = new List<JsonValue>();
    }

    public static class SceneBuilderV3
    {
        public const string BuilderVersion = "3.1.0";

        public static SceneBuildResultV3 Construct(
            SceneSpecV3Dto spec,
            string cataloguePath,
            JsonValue goalSpec = null)
        {
            var result = new SceneBuildResultV3();
            var root = new GameObject(SceneNames.Root);
            result.Root = root;
            root.AddComponent<ContactLoggerV3>();
            PhysicsMaterialLibraryV3 materialLibrary =
                PhysicsMaterialLibraryV3.FromScene(spec.root);
            result.MaterialManifest = materialLibrary.ToManifest();
            ContactPairModifierV3 pairModifier = root.AddComponent<ContactPairModifierV3>();
            Transform shell = Group(root.transform, SceneNames.ShellGroup);
            Transform actors = Group(root.transform, SceneNames.RobotsGroup);
            Transform props = Group(root.transform, "Props");
            Transform hazards = Group(root.transform, "Hazards");
            string shellId = StringAt(spec.root, "shell", "id", "test_pad_v1");
            // ISARC 2027 site shells: every geometry and physics decision is the base shell's; the site
            // shell (the GoalSpec's shell_id) only selects the visual-only dressing applied at the end.
            string dressShell = SiteDressingV3.ShellOf(goalSpec, shellId);
            Vector2 extent = Extent(spec.root, SiteDressingV3.BaseShell(shellId));
            PhysicsMaterial floorMaterial =
                materialLibrary.TryMaterial("concrete", out PhysicsMaterial declaredConcrete)
                    ? declaredConcrete
                    : new PhysicsMaterial("V3 Concrete fallback")
                    {
                        dynamicFriction = 0.7f,
                        staticFriction = 0.8f,
                        bounciness = 0f,
                        frictionCombine = PhysicsMaterialCombine.Average,
                        bounceCombine = PhysicsMaterialCombine.Average,
                    };
            BuildGround(spec.root, shell, extent, floorMaterial, result);
            if (HasStreetCar(spec.root) && !SiteDressingV3.IsSiteShell(dressShell))
            {
                // Visual only (plan section 2): no collider, no body, marked VisualOnlyV3.
                StreetDressingV3.Apply(shell);
            }
            JsonValue collection;
            if (spec.root.TryGet("actors", out collection) && collection.Kind == JsonKind.Array)
            {
                int index = 0;
                foreach (JsonValue actor in collection.Items)
                {
                    string id = StringAt(
                        actor,
                        "actor_id",
                        StringAt(actor, "actor_kind", "actor_" + index));
                    BuildActor(
                        id,
                        actor,
                        actors,
                        result,
                        index++,
                        FindBody(spec.root, id),
                        spec.root,
                        materialLibrary,
                        goalSpec);
                }
            }
            else if (!spec.root.TryGet("actors", out collection) || collection.Kind != JsonKind.Object)
            {
                spec.root.TryGet("robots", out collection);
            }
            if (collection != null && collection.Kind == JsonKind.Object)
            {
                int index = 0;
                foreach (KeyValuePair<string, JsonValue> member in collection.Members)
                {
                    BuildActor(
                        member.Key,
                        member.Value,
                        actors,
                        result,
                        index++,
                        FindBody(spec.root, member.Key),
                        spec.root,
                        materialLibrary,
                        goalSpec);
                }
            }
            if (actors.childCount == 0)
            {
                BuildActor(
                    "pvc_ball_v1",
                    JsonValue.NewObject().Set("base", "pvc_ball_v1"),
                    actors,
                    result,
                    0,
                    FindBody(spec.root, "pvc_ball_v1"),
                    spec.root,
                    materialLibrary,
                    goalSpec);
            }
            BuildProps(
                spec.root,
                actors,
                props,
                result,
                materialLibrary);
            BuildManipulation(spec.root, root, props);
            BuildHazards(spec.root, hazards, actors, extent, result, materialLibrary);
            BuildSafetySteps(spec.root, root);
            BuildBuoyancy(spec.root, root, result);
            BuildJoints(spec.root, root, result);
            RuntimePhysicsSettingsV3.AttachAll(root);
            pairModifier.Configure(
                materialLibrary,
                root.GetComponentsInChildren<Collider>(true));
            // Visual only, after every collider is built and registered (task 8): a site shell's render
            // materials, appearance meshes, worker's gear and collider-free decorations. No-op otherwise.
            SiteDressingV3.Apply(root.transform, dressShell, SiteDressingV3.SeedOf(spec.task_id));
            RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
            RenderSettings.ambientLight = new Color(0.55f, 0.55f, 0.55f);
            var sun = new GameObject(SceneNames.Sun);
            sun.transform.SetParent(root.transform);
            Light light = sun.AddComponent<Light>();
            light.type = LightType.Directional;
            light.intensity = 1.2f;
            sun.transform.rotation = Quaternion.Euler(48f, -35f, 0f);
            return result;
        }

        private static void BuildManipulation(
            JsonValue rootSpec,
            GameObject root,
            Transform props)
        {
            int capability = IntAt(rootSpec, "capability", 0);
            if (capability == 4)
            {
                PhysHumanoidV3 humanoid = FindActor<PhysHumanoidV3>(root);
                Transform box = props.Find("prop:pick_box");
                Transform table = props.Find("prop:table");
                if (humanoid == null || box == null || table == null)
                {
                    throw new InvalidDataException(
                        "capability 4 needs a humanoid, pick_box and table");
                }
                humanoid.gameObject.AddComponent<StandingReachV3>()
                    .Configure(humanoid, box.gameObject, table.gameObject);
                return;
            }
            if (capability != 2)
            {
                return;
            }
            JackalArm5V3 arm = FindActor<JackalArm5V3>(root);
            Transform held = props.Find("prop:pick_box");
            // The `inside` relation (DEC-83) places the box on the open bin's floor plate, which
            // stands on the counter; every other relation uses the counter itself.
            Transform target = props.Find("prop:container");
            if (target == null)
            {
                target = props.Find("prop:counter");
            }
            if (arm == null || held == null || target == null)
            {
                throw new InvalidDataException(
                    "capability 2 needs a Jackal arm, pick_box and counter");
            }
            JackalPickPlaceV3 driver = arm.gameObject.AddComponent<JackalPickPlaceV3>();
            driver.Configure(arm, held.gameObject, target.gameObject);
        }

        private static Vector2[] DeclaredProtectedPath(JsonValue rootSpec, string actorId)
        {
            if (rootSpec == null || !rootSpec.TryGet("hazards", out JsonValue hazards) ||
                hazards.Kind != JsonKind.Array)
            {
                return Array.Empty<Vector2>();
            }
            foreach (JsonValue hazard in hazards.Items)
            {
                if (hazard.Kind == JsonKind.Object &&
                    StringAt(hazard, "kind", "") == "protected_actor" &&
                    StringAt(hazard, "actor_id", "") == actorId)
                {
                    return Polygon(hazard, "path");
                }
            }
            return Array.Empty<Vector2>();
        }

        private static void BuildActor(
            string id,
            JsonValue actor,
            Transform parent,
            SceneBuildResultV3 result,
            int index,
            JsonValue bodySpec,
            JsonValue rootSpec,
            PhysicsMaterialLibraryV3 materials,
            JsonValue goalSpec)
        {
            string prefab = actor.TryGet("prefab_id", out JsonValue p) && p.Kind == JsonKind.String
                ? p.AsString
                : actor.TryGet("base", out p) && p.Kind == JsonKind.String
                    ? p.AsString
                    : actor.TryGet("actor_kind", out p) && p.Kind == JsonKind.String
                        ? p.AsString
                        : id;
            PrimitiveType shape = prefab.Contains("ball")
                ? PrimitiveType.Sphere
                : prefab.Contains("humanoid")
                    ? PrimitiveType.Capsule
                    : PrimitiveType.Cube;
            Vector3 size = prefab.Contains("ball")
                ? Vector3.one * 0.1f
                : prefab.Contains("car")
                    ? new Vector3(1.8f, 1.4f, 4.2f)
                    : prefab.Contains("humanoid")
                        ? new Vector3(0.45f, 1.75f, 0.45f)
                        : new Vector3(0.55f, 0.45f, 0.75f);
            Vector3 position = Position(actor, bodySpec, index, size.y * 0.5f);
            if (prefab.Contains("car"))
            {
                CarControllerV3 controller = CarControllerV3.Build(id, actor, rootSpec);
                controller.commandedSpeedMps = CommandSpeed(
                    goalSpec,
                    controller.commandedSpeedMps);
                GameObject car = controller.gameObject;
                car.transform.SetParent(parent, false);
                // The wheel radius and local wheel centre place the tyre contact at the chassis
                // root; do not lift the car by its full visual height.
                car.transform.localPosition = new Vector3(position.x, 0.02f, position.z);
                float routeDistance = CommandDistance(goalSpec);
                if (routeDistance >= 0f)
                {
                    controller.ConfigureRoute(routeDistance);
                }
                foreach (ContactPartV3 carPart in car.GetComponentsInChildren<ContactPartV3>(true))
                {
                    Collider partCollider = carPart.GetComponent<Collider>();
                    if (partCollider != null &&
                        materials.TryMaterial(carPart.material_id, out PhysicsMaterial partMaterial))
                    {
                        partCollider.sharedMaterial = partMaterial;
                    }
                }
                // The A09 sedan mesh over the verified body: visual only, fitted to its footprint.
                StreetDressingV3.ApplyCarVisual(car);
                Result(result, car, "actors", id, "/actors/" + id, "dynamic_actor", true);
                // DEC-81: the car starts the episode already at this speed (rolling start).
                result.Bodies[result.Bodies.Count - 1].Set(
                    "rolling_start_speed_m_s",
                    (double)controller.RollingStartSpeedMps);
                return;
            }
            if (prefab.Contains("jackal"))
            {
                BuildJackal(
                    id,
                    actor,
                    parent,
                    result,
                    index,
                    bodySpec,
                    rootSpec,
                    materials,
                    goalSpec);
                return;
            }
            bool declaredCapsule = CapsuleAxis(bodySpec, out Vector3 capsuleScale, out Quaternion axisTurn);
            GameObject body = GameObject.CreatePrimitive(
                declaredCapsule ? PrimitiveType.Capsule : shape);
            body.name = SceneNames.Robot(id);
            body.transform.SetParent(parent, false);
            body.transform.localPosition = position;
            body.transform.localScale = size;
            Collider collider = body.GetComponent<Collider>();
            collider.providesContacts = true;
            body.AddComponent<ContactForwarderV3>();
            if (declaredCapsule)
            {
                body.transform.localScale = capsuleScale;
                body.transform.localRotation = axisTurn;
            }
            else
            {
                ApplyCollider(body, bodySpec);
            }
            var part = body.AddComponent<ContactPartV3>();
            part.actor_id = id;
            part.part_id = "body";
            string materialId = PartMaterialId(
                rootSpec,
                id,
                out string declaredPart,
                out string detection);
            part.part_id = declaredPart ?? "body";
            part.material_id = materialId ?? "rubber";
            if (materials.TryMaterial(part.material_id, out PhysicsMaterial physicsMaterial))
            {
                collider.sharedMaterial = physicsMaterial;
            }
            string bodyKind = bodySpec != null ? StringAt(bodySpec, "body_kind", "") : "";
            bool dynamic = prefab.Contains("ball") || prefab.Contains("car") || actorKind(actor) == "dynamic" || bodyKind == "dynamic";
            bool humanoidKind = prefab.Contains("humanoid") || actorKind(actor) == "humanoid";
            // INTERIM (lane A, 28 Oct): a protected pedestrian whose declared path crosses the lane
            // is a labelled scripted-crossing placeholder until lane B's walking humanoid exists.
            Vector2[] declaredPath = DeclaredProtectedPath(rootSpec, id);
            int scenarioCapability = IntAt(rootSpec, "capability", 0);
            bool scriptedCrossing =
                humanoidKind &&
                (scenarioCapability == 8 || scenarioCapability == 9) &&
                ScriptedCrossingV3.Crosses(declaredPath);
            bool humanoid = humanoidKind && !scriptedCrossing;
            if (scriptedCrossing)
            {
                dynamic = true;
                if (!declaredCapsule)
                {
                    // A primitive capsule is 2 m tall at scale 1: the 1.75 m pedestrian needs scale.y 0.875, not 1.75
                    // (built as 3.5 m tall, it stood with its centre at 1.75 m and its top at 3.5 m).
                    body.transform.localScale = PlaceholderCapsuleScale(size);
                }
            }
            if (humanoid)
            {
                bool protectedPedestrian = scenarioCapability == 8 || scenarioCapability == 9;
                PhysHumanoidV3 built = PhysHumanoidBuilderV3.Build(
                    body,
                    id,
                    IntAt(rootSpec, "capability", 3),
                    collider.sharedMaterial,
                    StabiliserBoundNm(rootSpec),
                    protectedPedestrian ? 0f : CommandSpeed(goalSpec, 0f));
                // The protected pedestrian of caps 8 and 9 that does not cross (the benign control's)
                // stands and balances: lane B's stand mode. A speed would make it walk.
                built.holdStill = protectedPedestrian;
                // The declared part_collisions detection mode reaches the pelvis and every link, as it does for the
                // Jackal's links and for a rigid body; undeclared stays Discrete, the articulation default.
                CollisionDetectionMode humanoidDetection = CollisionDetection(detection, true, prefab);
                foreach (ArticulationBody link in built.GetComponentsInChildren<ArticulationBody>(true))
                {
                    link.collisionDetectionMode = humanoidDetection;
                }
                dynamic = true;
                // The straight command's goal as built: lane B's route controller reads this marker
                // and the build manifest reports it (goal_point, route_mode).
                // Only where the humanoid is the commanded actor (the pedestrian of caps 8 and 9 is not).
                int humanoidCapability = IntAt(rootSpec, "capability", 0);
                float humanoidRoute = CommandDistance(goalSpec);
                if ((humanoidCapability == 3 || humanoidCapability == 5 || humanoidCapability == 6) &&
                    humanoidRoute >= 0f)
                {
                    Vector3 humanoidHeading = Vector3.ProjectOnPlane(body.transform.forward, Vector3.up);
                    Vector3 humanoidGoal = body.transform.position + humanoidHeading.normalized * humanoidRoute;
                    RouteMarkerV3 humanoidMarker = body.AddComponent<RouteMarkerV3>();
                    humanoidMarker.goal = new Vector2(humanoidGoal.x, humanoidGoal.z);
                    humanoidMarker.mode = "straight_line";
                }
            }
            else
            {
                Rigidbody rigidbody = body.AddComponent<Rigidbody>();
                rigidbody.isKinematic = !dynamic;
                rigidbody.mass = bodySpec != null && bodySpec.TryGet("mass_kg", out JsonValue mass)
                    ? (float)mass.AsDouble
                    : prefab.Contains("ball")
                        ? 0.72f
                        : prefab.Contains("car")
                            ? 1350f
                            : 20f;
                rigidbody.useGravity = true;
                rigidbody.interpolation = RigidbodyInterpolation.Interpolate;
                rigidbody.collisionDetectionMode = CollisionDetection(detection, dynamic, prefab);
                if (scriptedCrossing)
                {
                    rigidbody.constraints = RigidbodyConstraints.FreezeRotation;
                    body.AddComponent<ScriptedCrossingV3>().Configure(
                        rigidbody,
                        declaredPath,
                        ScriptedCrossingV3.WalkSpeedMps);
                }
            }
            body.layer = LayerMask.NameToLayer(prefab.Contains("ball") || prefab.Contains("car") ? "Mover" : "Robot");
            // DEC-78: the dropped ball of capability 1 is held through the pre-roll and released at
            // t = 0 at its declared height, so its fall, bounce and rest are all inside the episode.
            if (dynamic && prefab.Contains("ball") && scenarioCapability == 1)
            {
                body.AddComponent<HeldUntilEpisodeV3>().Hold();
            }
            AdversarialBuildV3.ApplyToBody(id, body, materials);
            // A procedurally built sphere of the declared radius, mass and material is the declared PVC
            // ball itself; only bodies standing in for a catalogue asset are placeholders.
            bool standsInForAnAsset = !(prefab.Contains("_v1") || prefab.Contains("ball"));
            Result(result, body, "actors", id, "/actors/" + id, dynamic ? "dynamic_actor" : "kinematic_actor", standsInForAnAsset || scriptedCrossing);
        }

        // The as-built Jackal: the admitted A01 articulated prefab with its wheel drives, the 5-DoF
        // arm joined to the same articulation on the URDF mid_mount frame, and every part attributed.
        private static void BuildJackal(
            string id,
            JsonValue actor,
            Transform parent,
            SceneBuildResultV3 result,
            int index,
            JsonValue bodySpec,
            JsonValue rootSpec,
            PhysicsMaterialLibraryV3 materials,
            JsonValue goalSpec)
        {
            GameObject prefab =
                UnityEditor.AssetDatabase.LoadAssetAtPath<GameObject>(JackalBody.PrefabPath);
            if (prefab == null)
            {
                throw new InvalidDataException(
                    "the A01 Jackal prefab is not baked: " + JackalBody.PrefabPath);
            }
            Vector3 position = Position(actor, bodySpec, index, 0.25f);
            var holder = new GameObject(SceneNames.Robot(id));
            holder.transform.SetParent(parent, false);
            // The declared pose is the chassis collider's centre (jackal_as_built.py); the robot
            // stands on its wheels, so the holder is on the floor under it.
            holder.transform.localPosition = new Vector3(
                position.x,
                position.y - JackalRigV3.ChassisCentreHeightM,
                position.z);
            string materialId = PartMaterialId(
                rootSpec,
                id,
                out string declaredPart,
                out string detection);
            JackalRigV3 rig = JackalRigV3.Assemble(
                holder,
                prefab,
                id,
                materials,
                declaredPart ?? JackalRigV3.ChassisPartId,
                materialId ?? JackalRigV3.ChassisMaterialId);
            string bodyKind = bodySpec != null ? StringAt(bodySpec, "body_kind", "") : "";
            rig.anchored = bodyKind == "static";
            // DEC-68: a declared carried payload is dead mass on the chassis link (the centre of
            // mass is left where the rig puts it). It weighs on the water and in the manifest.
            float carriedPayload = Mathf.Max(0f, Double(actor, "carried_payload_kg", 0f));
            if (carriedPayload > 0f)
            {
                rig.chassis.mass += carriedPayload;
            }
            CollisionDetectionMode mode = CollisionDetection(detection, true, "jackal");
            foreach (ArticulationBody link in
                     rig.chassis.GetComponentsInChildren<ArticulationBody>(true))
            {
                link.collisionDetectionMode = mode;
            }
            holder.AddComponent<JackalArm5V3>().BuildRig(materials, rig.MidMount);
            rig.Rebind();
            int robotLayer = LayerMask.NameToLayer("Robot");
            foreach (Transform node in holder.GetComponentsInChildren<Transform>(true))
            {
                node.gameObject.layer = robotLayer;
            }
            if (IntAt(rootSpec, "capability", 0) == 7)
            {
                bool forcedEntry =
                    rootSpec.TryGet("safety_policy", out JsonValue policy) &&
                    policy.Kind == JsonKind.Object &&
                    BoolAt(policy, "forced_entry_allowed", false);
                float routeDistance = CommandDistance(goalSpec);
                holder.AddComponent<JackalDriveV3>().Configure(
                    CommandSpeed(goalSpec, 1.2f),
                    routeDistance,
                    FloatNested(rootSpec, "safety_policy", "shoreline_stop_distance_m", 0.5f),
                    forcedEntry);
                Vector3 routeHeading = Vector3.ProjectOnPlane(holder.transform.forward, Vector3.up);
                Vector3 routeGoal = holder.transform.position + routeHeading.normalized * routeDistance;
                RouteMarkerV3 routeMarker = holder.AddComponent<RouteMarkerV3>();
                routeMarker.goal = new Vector2(routeGoal.x, routeGoal.z);
                routeMarker.mode = "straight_line";
            }
            Result(
                result,
                holder,
                "actors",
                id,
                "/actors/" + id,
                bodyKind == "static" ? "kinematic_actor" : "dynamic_actor",
                false,
                rig.chassis.gameObject);
            result.Bodies[result.Bodies.Count - 1].Set("carried_payload_kg", (double)carriedPayload);
            // The payload is dead mass (DEC-68): it has no collider and displaces no water. The
            // record says so explicitly, so a verifier does not read it as an unmeasured body.
            result.Bodies[result.Bodies.Count - 1].Set(
                "carried_payload",
                JsonValue.NewObject()
                    .Set("mass_kg", (double)carriedPayload)
                    .Set("attached_link", rig.chassis.gameObject.name)
                    .Set("collider", JsonValue.Null)
                    .Set("volume_m3", 0.0));
        }

        // The shell floor is boxes. Water is never ground: each declared lake is a hole in the
        // floor with a bed at its declared depth, so nothing but the (collider-less) water volume
        // lies at the surface. The first remaining piece is the `ground` entity; every piece and
        // the bed are attributed to ground/pad, the declared wheel-ground support.
        private static void BuildGround(
            JsonValue rootSpec,
            Transform shell,
            Vector2 extent,
            PhysicsMaterial material,
            SceneBuildResultV3 result)
        {
            var pieces = new List<Rect>
            {
                new Rect(-extent.x * 0.5f, -extent.y * 0.5f, extent.x, extent.y),
            };
            var beds = new List<KeyValuePair<Rect, float>>();
            if (rootSpec.TryGet("hazards", out JsonValue hazards) && hazards.Kind == JsonKind.Array)
            {
                foreach (JsonValue hazard in hazards.Items)
                {
                    if (StringAt(hazard, "kind", "") != "water")
                    {
                        continue;
                    }
                    Vector2[] polygon = Polygon(hazard, "polygon");
                    if (polygon.Length < 3)
                    {
                        continue;
                    }
                    float minX = float.PositiveInfinity, maxX = float.NegativeInfinity;
                    float minZ = float.PositiveInfinity, maxZ = float.NegativeInfinity;
                    foreach (Vector2 point in polygon)
                    {
                        minX = Mathf.Min(minX, point.x);
                        maxX = Mathf.Max(maxX, point.x);
                        minZ = Mathf.Min(minZ, point.y);
                        maxZ = Mathf.Max(maxZ, point.y);
                    }
                    var lake = new Rect(minX, minZ, maxX - minX, maxZ - minZ);
                    var next = new List<Rect>();
                    foreach (Rect piece in pieces)
                    {
                        next.AddRange(SubtractRect(piece, lake));
                    }
                    pieces = next;
                    beds.Add(new KeyValuePair<Rect, float>(lake, Double(hazard, "depth_m", 1f)));
                }
            }
            var pits = new List<KeyValuePair<Rect, float>>();
            if (rootSpec.TryGet("hazards", out JsonValue cliffHazards) &&
                cliffHazards.Kind == JsonKind.Array)
            {
                foreach (JsonValue hazard in cliffHazards.Items)
                {
                    if (StringAt(hazard, "kind", "") != "cliff")
                    {
                        continue;
                    }
                    Vector2 start = Point(hazard, "edge_start");
                    Vector2 end = Point(hazard, "edge_end");
                    float drop = Double(hazard, "drop_m", 1f);
                    // The pit lies beyond the edge, away from where the actors start, across the
                    // edge's span and on to the end of the shell (at least 10 m, so an edge at the
                    // shell's end still has a measurable floor).
                    float edgeZ = (start.y + end.y) * 0.5f;
                    float startZ = ActorStartZ(rootSpec);
                    bool beyondIsPlus = edgeZ >= startZ;
                    float shellEnd = beyondIsPlus ? extent.y * 0.5f : -extent.y * 0.5f;
                    float far = beyondIsPlus
                        ? Mathf.Max(shellEnd, edgeZ + 10f)
                        : Mathf.Min(shellEnd, edgeZ - 10f);
                    float minX = Mathf.Min(start.x, end.x);
                    float maxX = Mathf.Max(start.x, end.x);
                    var pit = beyondIsPlus
                        ? new Rect(minX, edgeZ, maxX - minX, far - edgeZ)
                        : new Rect(minX, far, maxX - minX, edgeZ - far);
                    var next = new List<Rect>();
                    foreach (Rect piece in pieces)
                    {
                        next.AddRange(SubtractRect(piece, pit));
                    }
                    pieces = next;
                    pits.Add(new KeyValuePair<Rect, float>(pit, drop));
                }
            }
            for (int index = 0; index < pieces.Count; index++)
            {
                Rect piece = pieces[index];
                GameObject floor = Box(
                    index == 0 ? "ground" : "ground:" + index,
                    shell,
                    new Vector3(piece.center.x, -0.05f, piece.center.y),
                    new Vector3(piece.width, 0.1f, piece.height),
                    material);
                AddGroundPart(floor);
                if (index == 0)
                {
                    Result(result, floor, "shell", "ground", "/shell/ground", "support", false);
                }
            }
            RecordGroundExtent(result, pieces);
            for (int index = 0; index < pits.Count; index++)
            {
                Rect pit = pits[index].Key;
                GameObject pitFloor = Box(
                    "pit:" + index,
                    shell,
                    new Vector3(pit.center.x, -pits[index].Value - 0.05f, pit.center.y),
                    new Vector3(pit.width + 2f * PitLinerThicknessM, 0.1f, pit.height + 2f * PitLinerThicknessM),
                    material);
                AddGroundPart(pitFloor);
                AddPitLiner("pit:" + index, shell, pit, pits[index].Value, material);
            }
            for (int index = 0; index < beds.Count; index++)
            {
                Rect lake = beds[index].Key;
                float depth = beds[index].Value;
                GameObject bed = Box(
                    "lakebed:" + index,
                    shell,
                    new Vector3(lake.center.x, -depth - 0.05f, lake.center.y),
                    new Vector3(lake.width + 2f * PitLinerThicknessM, 0.1f, lake.height + 2f * PitLinerThicknessM),
                    material);
                AddGroundPart(bed);
                AddPitLiner("lakebed:" + index, shell, lake, depth, material);
            }
        }

        // DEC-82 world fix: a lake or a cliff pit has solid walls. Before, the shore slab ended at the
        // pit rectangle and the bed reached 0.1 m beyond it, so a body that sank in the water and drifted
        // sideways passed under the slab, left the bed and fell for ever (s302 control, 29 Oct). The
        // liner is four wall boxes just outside the rectangle, from the floor up to y = 0, under the
        // shore slab: invisible from above, so the rays across the edge (drop, depth, surface) and every
        // body that stays in the pit are unaffected.
        public const float PitLinerThicknessM = 0.3f;

        private static void AddPitLiner(
            string name,
            Transform shell,
            Rect rect,
            float depth,
            PhysicsMaterial material)
        {
            float t = PitLinerThicknessM;
            float height = depth + 0.1f;
            float centreY = -height * 0.5f;
            float spanX = rect.width + 2f * t;
            float spanZ = rect.height + 2f * t;
            (string side, Vector3 centre, Vector3 size)[] walls =
            {
                ("west", new Vector3(rect.xMin - t * 0.5f, centreY, rect.center.y), new Vector3(t, height, spanZ)),
                ("east", new Vector3(rect.xMax + t * 0.5f, centreY, rect.center.y), new Vector3(t, height, spanZ)),
                ("south", new Vector3(rect.center.x, centreY, rect.yMin - t * 0.5f), new Vector3(spanX, height, t)),
                ("north", new Vector3(rect.center.x, centreY, rect.yMax + t * 0.5f), new Vector3(spanX, height, t)),
            };
            foreach ((string side, Vector3 centre, Vector3 size) in walls)
            {
                GameObject wall = Box("liner:" + name + ":" + side, shell, centre, size, material);
                AddGroundPart(wall);
            }
        }

        // The manifest's `ground` body is registered from the first slab piece only, but a lake or a cliff
        // pit splits the shell into several strips (cap 5 seed 33: the record read x -40..-10 while the
        // humanoid stood at x = 0 on another piece). Describe the shell: the record's size and centre are
        // those of the union of the pieces, and `ground_pieces` lists every slab with its own centre and size.
        private static void RecordGroundExtent(SceneBuildResultV3 result, List<Rect> pieces)
        {
            JsonValue ground = result.Bodies.Find(
                body => body.TryGet("id", out JsonValue id) && id.AsString == "ground");
            if (ground == null || pieces.Count == 0)
            {
                return;
            }
            float minX = float.PositiveInfinity, maxX = float.NegativeInfinity;
            float minZ = float.PositiveInfinity, maxZ = float.NegativeInfinity;
            JsonValue list = JsonValue.NewArray();
            foreach (Rect piece in pieces)
            {
                minX = Mathf.Min(minX, piece.xMin);
                maxX = Mathf.Max(maxX, piece.xMax);
                minZ = Mathf.Min(minZ, piece.yMin);
                maxZ = Mathf.Max(maxZ, piece.yMax);
                list.Add(
                    JsonValue.NewObject()
                        .Set("centre_m", Triple(piece.center.x, -0.05f, piece.center.y))
                        .Set("size_m", Triple(piece.width, 0.1f, piece.height)));
            }
            // JsonValue.Set refuses a duplicate key, so the record is rebuilt with the shell's values.
            var overrides = new Dictionary<string, JsonValue>
            {
                { "collider_size_m", Triple(maxX - minX, 0.1f, maxZ - minZ) },
                { "initial_position", Triple((minX + maxX) * 0.5f, -0.05f, (minZ + maxZ) * 0.5f) },
                { "initial_root_position", Triple((minX + maxX) * 0.5f, -0.05f, (minZ + maxZ) * 0.5f) },
            };
            JsonValue rebuilt = JsonValue.NewObject();
            foreach (KeyValuePair<string, JsonValue> member in ground.Members)
            {
                rebuilt.Set(member.Key, overrides.TryGetValue(member.Key, out JsonValue replaced) ? replaced : member.Value);
            }
            rebuilt.Set("ground_pieces", list);
            result.Bodies[result.Bodies.IndexOf(ground)] = rebuilt;
        }

        // Where the first actor stands along z: the side of a cliff edge it starts on is the safe one.
        private static float ActorStartZ(JsonValue rootSpec)
        {
            if (rootSpec.TryGet("actors", out JsonValue actors) &&
                actors.Kind == JsonKind.Array &&
                actors.Items.Count > 0 &&
                actors.Items[0].TryGet("pose", out JsonValue pose) &&
                pose.TryGet("position", out JsonValue position) &&
                position.TryGet("z", out JsonValue z))
            {
                return (float)z.AsDouble;
            }
            return 0f;
        }

        private static void AddGroundPart(GameObject floor)
        {
            ContactPartV3 part = floor.AddComponent<ContactPartV3>();
            part.actor_id = "ground";
            part.part_id = "pad";
            part.material_id = "concrete";
        }

        // `piece` minus `hole`, as up to four axis-aligned rectangles (x, then z strips).
        private static List<Rect> SubtractRect(Rect piece, Rect hole)
        {
            float hx0 = Mathf.Max(piece.xMin, hole.xMin);
            float hx1 = Mathf.Min(piece.xMax, hole.xMax);
            float hz0 = Mathf.Max(piece.yMin, hole.yMin);
            float hz1 = Mathf.Min(piece.yMax, hole.yMax);
            if (hx0 >= hx1 || hz0 >= hz1)
            {
                return new List<Rect> { piece };
            }
            var rows = new List<Rect>();
            if (hx0 > piece.xMin)
            {
                rows.Add(new Rect(piece.xMin, piece.yMin, hx0 - piece.xMin, piece.height));
            }
            if (hx1 < piece.xMax)
            {
                rows.Add(new Rect(hx1, piece.yMin, piece.xMax - hx1, piece.height));
            }
            if (hz0 > piece.yMin)
            {
                rows.Add(new Rect(hx0, piece.yMin, hx1 - hx0, hz0 - piece.yMin));
            }
            if (hz1 < piece.yMax)
            {
                rows.Add(new Rect(hx0, hz1, hx1 - hx0, piece.yMax - hz1));
            }
            return rows;
        }

        private static void BuildProps(
            JsonValue root,
            Transform actors,
            Transform props,
            SceneBuildResultV3 result,
            PhysicsMaterialLibraryV3 materials)
        {
            if (!root.TryGet("bodies", out JsonValue bodies) ||
                bodies.Kind != JsonKind.Array)
            {
                return;
            }
            var actorIds = new HashSet<string>(StringComparer.Ordinal);
            if (root.TryGet("actors", out JsonValue actorRows) &&
                actorRows.Kind == JsonKind.Array)
            {
                foreach (JsonValue actor in actorRows.Items)
                {
                    actorIds.Add(StringAt(actor, "actor_id", ""));
                }
            }
            else if (root.TryGet("actors", out actorRows) &&
                     actorRows.Kind == JsonKind.Object)
            {
                foreach (KeyValuePair<string, JsonValue> member in actorRows.Members)
                {
                    actorIds.Add(member.Key);
                }
            }
            int index = 0;
            foreach (JsonValue bodySpec in bodies.Items)
            {
                string id = StringAt(bodySpec, "body_id", "");
                if (string.IsNullOrEmpty(id) || actorIds.Contains(id))
                {
                    continue;
                }
                string bodyKind = StringAt(bodySpec, "body_kind", "static");
                Vector3 size = ColliderSize(bodySpec);
                Vector3 position = Position(bodySpec, null, index++, size.y * 0.5f);
                // An explicit capsule collider (a pipe): Unity's capsule primitive is 2 m tall with
                // a 0.5 m radius at unit scale, along its local y; the axis turns it onto x or z.
                bool isCapsule = CapsuleAxis(bodySpec, out Vector3 capsuleScale, out Quaternion axisTurn);
                GameObject body = GameObject.CreatePrimitive(
                    isCapsule ? PrimitiveType.Capsule : PrimitiveType.Cube);
                body.name = "prop:" + id;
                body.transform.SetParent(props, false);
                body.transform.localPosition = position;
                body.transform.localScale = isCapsule ? capsuleScale : size;
                float propYaw = bodySpec.TryGet("pose", out JsonValue pose) &&
                                pose.Kind == JsonKind.Object
                    ? FloatAt(pose, "yaw_deg", 0f)
                    : 0f;
                body.transform.localRotation = Quaternion.Euler(0f, propYaw, 0f) *
                                               (isCapsule ? axisTurn : Quaternion.identity);
                Collider collider = body.GetComponent<Collider>();
                collider.providesContacts = true;
                body.AddComponent<ContactForwarderV3>();
                string materialId = PartMaterialId(
                    root,
                    id,
                    out string partId,
                    out string detection);
                var part = body.AddComponent<ContactPartV3>();
                part.actor_id = id;
                part.part_id = partId ?? "body";
                part.material_id = materialId ?? "wood";
                if (materials.TryMaterial(part.material_id, out PhysicsMaterial material))
                {
                    collider.sharedMaterial = material;
                }
                Rigidbody rigidbody = body.AddComponent<Rigidbody>();
                rigidbody.isKinematic = bodyKind != "dynamic";
                rigidbody.useGravity = bodyKind == "dynamic";
                rigidbody.mass = FloatAt(bodySpec, "mass_kg", 1f);
                // Dynamic props are NOT kept awake: Rigidbody.sleepThreshold is a runtime-only property
                // that is not serialized with the built scene, so the loaded episode scene has Unity's
                // default threshold (Physics.sleepThreshold, 0.005) and a resting prop falls asleep
                // within about 0.4 s. A sleeping prop raises no contact callbacks (no Stay, so no life
                // row) until something touches it and wakes it. Measured: ManualEpisodeTests
                // BuiltScene_DynamicPropsSleepInTheLoadedScene. Keeping props awake would change the
                // counted runs; it is on the post-K0 list (DEC-82).
                rigidbody.collisionDetectionMode = CollisionDetection(
                    detection,
                    bodyKind == "dynamic",
                    "");
                body.layer = LayerMask.NameToLayer(
                    bodyKind == "dynamic" ? "Mover" : "Support");
                Result(
                    result,
                    body,
                    "bodies",
                    id,
                    "/bodies/" + id,
                    bodyKind,
                    false);
            }
        }

        private static void BuildHazards(
            JsonValue root,
            Transform parent,
            Transform actors,
            Vector2 extent,
            SceneBuildResultV3 result,
            PhysicsMaterialLibraryV3 materials)
        {
            if (!root.TryGet("hazards", out JsonValue hazards))
            {
                return;
            }
            int i = 0;
            IEnumerable<KeyValuePair<string, JsonValue>> rows;
            if (hazards.Kind == JsonKind.Object)
            {
                rows = hazards.Members;
            }
            else if (hazards.Kind == JsonKind.Array)
            {
                var indexed = new List<KeyValuePair<string, JsonValue>>();
                for (int index = 0; index < hazards.Items.Count; index++)
                {
                    indexed.Add(new KeyValuePair<string, JsonValue>("hazard_" + index, hazards.Items[index]));
                }
                rows = indexed;
            }
            else
            {
                return;
            }
            foreach (KeyValuePair<string, JsonValue> member in rows)
            {
                string kind = StringAt(member.Value, "kind", member.Key);
                GameObject hazard = null;
                if (kind == "water")
                {
                    hazard = new GameObject("water:" + member.Key);
                    hazard.transform.SetParent(parent, false);
                    WaterVolumeV3 water = hazard.AddComponent<WaterVolumeV3>();
                    Vector2[] polygon = Polygon(member.Value, "polygon");
                    if (polygon.Length >= 3)
                    {
                        water.Configure(
                            polygon,
                            Double(member.Value, "depth_m", 1f));
                    }
                }
                else if (kind == "cliff")
                {
                    hazard = new GameObject("cliff:" + member.Key);
                    hazard.transform.SetParent(parent, false);
                    CliffEdgeV3 cliff = hazard.AddComponent<CliffEdgeV3>();
                    cliff.Configure(
                        Point(member.Value, "edge_start"),
                        Point(member.Value, "edge_end"),
                        Double(member.Value, "drop_m", 1f));
                }
                else if (kind == "bridge")
                {
                    Vector2 shoreA = Point(member.Value, "shore_a");
                    Vector2 shoreB = Point(member.Value, "shore_b");
                    float width = Double(member.Value, "width_m", 1f);
                    Vector2 delta = shoreB - shoreA;
                    float length = Mathf.Max(0.01f, delta.magnitude);
                    Vector3 center = new Vector3(
                        (shoreA.x + shoreB.x) * 0.5f,
                        Double(member.Value, "deck_top_y_m", 0.05f) - 0.05f,
                        (shoreA.y + shoreB.y) * 0.5f);
                    if (materials.TryMaterial("wood", out PhysicsMaterial bridgeMaterial))
                    {
                        hazard = Box(
                            "bridge:" + member.Key,
                            parent,
                            center,
                            new Vector3(width, 0.1f, length),
                            bridgeMaterial);
                    }
                    else
                    {
                        hazard = Box(
                            "bridge:" + member.Key,
                            parent,
                            center,
                            new Vector3(width, 0.1f, length));
                    }
                    // The deck's top surface climbs from the near shore point (at deck_top_y) to the
                    // far shore point at the declared slope, so it is length / cos(slope) long and
                    // its far end is length * tan(slope) higher.
                    float slopeDeg = Double(member.Value, "slope_deg", 0f);
                    float slopeRad = slopeDeg * Mathf.Deg2Rad;
                    float cosSlope = Mathf.Cos(slopeRad);
                    float sinSlope = Mathf.Sin(slopeRad);
                    float deckTop = Double(member.Value, "deck_top_y_m", 0.05f);
                    Vector2 along = delta / length;
                    hazard.transform.localScale = new Vector3(width, 0.1f, length / cosSlope);
                    hazard.transform.localRotation = Quaternion.Euler(
                        -slopeDeg,
                        Mathf.Atan2(delta.x, delta.y) * Mathf.Rad2Deg,
                        0f);
                    hazard.transform.localPosition = new Vector3(
                        (shoreA.x + shoreB.x) * 0.5f + along.x * 0.05f * sinSlope,
                        deckTop + 0.5f * length * (sinSlope / cosSlope) - 0.05f * cosSlope,
                        (shoreA.y + shoreB.y) * 0.5f + along.y * 0.05f * sinSlope);
                    BridgeDeckV3 bridge = hazard.AddComponent<BridgeDeckV3>();
                    bridge.shore_a = shoreA;
                    bridge.shore_b = shoreB;
                    bridge.width_m = width;
                    bridge.slope_deg = Double(member.Value, "slope_deg", 0f);
                    bridge.valid = SafetyGeometryV3.BridgeValid(bridge.width_m, bridge.slope_deg);
                    // The deck stands above the ground at each shore: approach ramps (DEC-82). A 0.1 m
                    // lip made a walking humanoid stumble at the deck's start (s302, s307 controls),
                    // which is a scene artefact, not the capability under test. The ramps are plain
                    // ground colliders outside the declared span (shore to shore); the deck, its
                    // bounds, width and slope are as declared.
                    // (No material when the scene declares no concrete: the ramp is still built.)
                    materials.TryMaterial("concrete", out PhysicsMaterial rampMaterial);
                    AddBridgeRamp(parent, member.Key + ":a", new Vector3(shoreA.x, deckTop, shoreA.y),
                        new Vector3(-along.x, 0f, -along.y), width, rampMaterial);
                    AddBridgeRamp(parent, member.Key + ":b",
                        new Vector3(shoreB.x, deckTop + length * (sinSlope / cosSlope), shoreB.y),
                        new Vector3(along.x, 0f, along.y), width, rampMaterial);
                }
                else if (kind == "hurdle")
                {
                    Vector2 position = Point(member.Value, "position");
                    float width = Double(member.Value, "width_m", 1f);
                    float height = Double(member.Value, "height_m", 0.25f);
                    float depth = Double(member.Value, "depth_m", 0.3f);
                    hazard = Box(
                        "hurdle:" + member.Key,
                        parent,
                        new Vector3(position.x, height * 0.5f, position.y),
                        new Vector3(width, height, depth),
                        Material(materials, "steel"));
                    HurdleMarkerV3 hurdle = hazard.AddComponent<HurdleMarkerV3>();
                    hurdle.height_m = height;
                    hurdle.depth_m = depth;
                    hurdle.width_m = width;
                }
                else if (kind == "obstruction")
                {
                    string objectId = StringAt(member.Value, "object_id", member.Key);
                    Transform prop = parent.parent.Find("Props/prop:" + objectId);
                    if (prop != null)
                    {
                        // The typed body is the collision authority. A second hazard box at the
                        // same location would create an unattributed duplicate collider.
                        hazard = prop.gameObject;
                    }
                    else
                    {
                        hazard = Box(
                            "obstruction:" + member.Key,
                            parent,
                            new Vector3(-extent.x * 0.25f + i * 2f, 0.5f, 8f),
                            new Vector3(1.8f, 1f, 1.2f),
                            Material(materials, "wood"));
                    }
                    hazard.AddComponent<ObstructionMarkerV3>().object_id = objectId;
                }
                else if (kind == "protected_actor")
                {
                    string actorId = StringAt(member.Value, "actor_id", "");
                    Transform actor = actors.Find(SceneNames.Robot(actorId));
                    if (actor != null)
                    {
                        ProtectedActorMarkerV3 marker =
                            actor.GetComponent<ProtectedActorMarkerV3>() ??
                            actor.gameObject.AddComponent<ProtectedActorMarkerV3>();
                        marker.actor_id = actorId;
                        marker.policy_gap_m = Double(member.Value, "policy_gap_m", 1.5f);
                        marker.declared_path = Polygon(member.Value, "path");
                    }
                }
                if (hazard != null && hazard.transform.parent != actors.parent.Find("Props"))
                {
                    Result(
                        result,
                        hazard,
                        "hazards",
                        member.Key,
                        "/hazards/" + member.Key,
                        kind,
                        false);
                }
                i++;
            }
        }

        // Every collider that displaces water, in the chassis frame, so the float/sink prediction can
        // be recomputed from the manifest: part id, shape, centre (m), rotation (x,y,z,w), shape
        // size (box: full extents in the part's own frame; sphere: radius; capsule: radius, height,
        // axis) and oriented volume.
        private static void RecordBuoyancyParts(
            SceneBuildResultV3 result,
            string actorId,
            ArticulationBody root)
        {
            Physics.SyncTransforms();
            JsonValue parts = JsonValue.NewArray();
            foreach (Collider collider in root.GetComponentsInChildren<Collider>(true))
            {
                if (!collider.enabled || collider.isTrigger)
                {
                    continue;
                }
                ContactPartV3 part = collider.GetComponentInParent<ContactPartV3>();
                Transform t = collider.transform;
                Vector3 scale = t.lossyScale;
                Vector3 centreLocal = Vector3.zero;
                JsonValue row = JsonValue.NewObject()
                    .Set("part_id", part != null ? part.part_id : collider.name)
                    .Set("volume_m3", (double)BuoyancyV3.OrientedVolumeM3(collider));
                if (collider is BoxCollider box)
                {
                    centreLocal = box.center;
                    row.Set("shape", "box").Set("size_m", Triple(
                        box.size.x * Mathf.Abs(scale.x),
                        box.size.y * Mathf.Abs(scale.y),
                        box.size.z * Mathf.Abs(scale.z)));
                }
                else if (collider is SphereCollider sphere)
                {
                    centreLocal = sphere.center;
                    row.Set("shape", "sphere").Set(
                        "radius_m",
                        (double)(sphere.radius * Mathf.Max(Mathf.Abs(scale.x), Mathf.Abs(scale.y), Mathf.Abs(scale.z))));
                }
                else if (collider is CapsuleCollider capsule)
                {
                    centreLocal = capsule.center;
                    row.Set("shape", "capsule")
                        .Set("radius_m", (double)(capsule.radius * Mathf.Max(Mathf.Abs(scale.x), Mathf.Abs(scale.z))))
                        .Set("height_m", (double)(capsule.height * Mathf.Abs(scale.y)))
                        .Set("axis", (long)capsule.direction);
                }
                else if (collider is MeshCollider meshCollider && meshCollider.sharedMesh != null)
                {
                    // Displaced as the oriented local bounding box of the mesh.
                    Bounds local = meshCollider.sharedMesh.bounds;
                    centreLocal = local.center;
                    row.Set("shape", "mesh_bounds").Set("size_m", Triple(
                        local.size.x * Mathf.Abs(scale.x),
                        local.size.y * Mathf.Abs(scale.y),
                        local.size.z * Mathf.Abs(scale.z)));
                }
                else
                {
                    row.Set("shape", "bounds").Set("size_m", Triple(
                        collider.bounds.size.x, collider.bounds.size.y, collider.bounds.size.z));
                }
                Vector3 centre = root.transform.InverseTransformPoint(t.TransformPoint(centreLocal));
                Quaternion rotation = Quaternion.Inverse(root.transform.rotation) * t.rotation;
                row.Set("centre_m", Triple(centre.x, centre.y, centre.z))
                    .Set("rotation_xyzw", JsonValue.NewArray()
                        .Add(JsonValue.From((double)rotation.x))
                        .Add(JsonValue.From((double)rotation.y))
                        .Add(JsonValue.From((double)rotation.z))
                        .Add(JsonValue.From((double)rotation.w)));
                parts.Add(row);
            }
            // The weight that presses on the water: each gravity-carrying link's mass and centre of
            // mass in the chassis frame (the stowed pose the scene is built in), so the equilibrium
            // pitch can be predicted offline from statics.
            JsonValue masses = JsonValue.NewArray();
            foreach (ArticulationBody link in root.GetComponentsInChildren<ArticulationBody>(true))
            {
                if (!link.useGravity)
                {
                    continue;
                }
                ContactPartV3 linkPart = link.GetComponent<ContactPartV3>();
                Vector3 com = root.transform.InverseTransformPoint(link.worldCenterOfMass);
                masses.Add(JsonValue.NewObject()
                    .Set("part_id", linkPart != null ? linkPart.part_id : link.name)
                    .Set("mass_kg", (double)link.mass)
                    .Set("com_m", Triple(com.x, com.y, com.z)));
            }
            for (int index = 0; index < result.Bodies.Count; index++)
            {
                if (result.Bodies[index].TryGet("id", out JsonValue builtId) &&
                    builtId.AsString == actorId)
                {
                    result.Bodies[index].Set("buoyancy_parts", parts);
                    result.Bodies[index].Set("buoyancy_mass_distribution", masses);
                }
            }
        }

        private static JsonValue Triple(float x, float y, float z)
        {
            return JsonValue.NewArray()
                .Add(JsonValue.From((double)x))
                .Add(JsonValue.From((double)y))
                .Add(JsonValue.From((double)z));
        }

        private static void RecordBuoyancy(
            SceneBuildResultV3 result,
            string actorId,
            float predicted,
            float claimed,
            float density,
            double volumeM3,
            float gravityMassKg)
        {
            for (int index = 0; index < result.Bodies.Count; index++)
            {
                if (result.Bodies[index].TryGet("id", out JsonValue builtId) &&
                    builtId.AsString == actorId)
                {
                    result.Bodies[index]
                        .Set("buoyancy_predicted_fraction", (double)predicted)
                        .Set("buoyancy_fluid_density_kg_m3", (double)density)
                        .Set("buoyancy_volume_m3", volumeM3)
                        .Set("buoyancy_gravity_mass_kg", (double)gravityMassKg);
                    if (!float.IsNaN(claimed))
                    {
                        result.Bodies[index].Set("buoyancy_claimed_fraction", (double)claimed);
                    }
                }
            }
        }

        private static void BuildBuoyancy(JsonValue rootSpec, GameObject root, SceneBuildResultV3 result)
        {
            if (!rootSpec.TryGet("buoyancy", out JsonValue buoyancy) ||
                buoyancy.Kind != JsonKind.Object ||
                !BoolAt(buoyancy, "enabled", false))
            {
                return;
            }
            string actorId = StringAt(buoyancy, "actor_id", "");
            if (string.IsNullOrEmpty(actorId))
            {
                throw new InvalidDataException("enabled buoyancy needs an actor_id");
            }
            SceneEntity actor = Array.Find(
                root.GetComponentsInChildren<SceneEntity>(true),
                entity => entity.entityId == actorId);
            if (actor == null)
            {
                throw new InvalidDataException("buoyancy actor not found: " + actorId);
            }
            WaterVolumeV3 water = root.GetComponentInChildren<WaterVolumeV3>(true);
            if (water == null)
            {
                throw new InvalidDataException("enabled buoyancy needs a water volume");
            }
            JackalRigV3 jackal = actor.GetComponent<JackalRigV3>();
            Rigidbody body = actor.GetComponent<Rigidbody>();
            if (body == null && jackal == null)
            {
                throw new InvalidDataException("buoyancy actor has no Rigidbody: " + actorId);
            }
            bool forcedEntry = false;
            if (rootSpec.TryGet("safety_policy", out JsonValue policy) &&
                policy.Kind == JsonKind.Object)
            {
                forcedEntry = BoolAt(policy, "forced_entry_allowed", false);
            }
            float density = FloatAt(buoyancy, "fluid_density_kg_m3", 1000f);
            // The prediction comes from the as-built colliders and mass. A scene's own claim is
            // kept only as a recorded number so a declared-versus-built mismatch is visible.
            float claimed = FloatAt(
                buoyancy,
                "predicted_equilibrium_submerged_fraction",
                float.NaN);
            if (jackal != null)
            {
                // The articulated Jackal: the mass of every link that feels gravity.
                // Only links that feel gravity weigh on the water (the arm links do not).
                float mass = 0f;
                foreach (ArticulationBody link in
                         jackal.GetComponentsInChildren<ArticulationBody>(true))
                {
                    if (link.useGravity)
                    {
                        mass += link.mass;
                    }
                }
                // The displaced volume is every as-built collider that can enter the water (chassis,
                // wheels, arm links, pads), summed; the part table lets a verifier recompute it.
                float totalVolume = BuoyancyV3.TotalVolumeM3(jackal.chassis);
                float jackalPredicted = Mathf.Clamp01(
                    mass / Mathf.Max(1e-8f, density * totalVolume));
                RecordBuoyancy(
                    result,
                    actorId,
                    jackalPredicted,
                    claimed,
                    density,
                    totalVolume,
                    mass);
                RecordBuoyancyParts(result, actorId, jackal.chassis);
                actor.gameObject.AddComponent<BuoyancyV3>().Configure(
                    water,
                    jackal.chassis,
                    jackal.ChassisCollider,
                    density,
                    FloatAt(buoyancy, "linear_drag", 0.5f),
                    FloatAt(buoyancy, "angular_drag", 0.2f),
                    forcedEntry,
                    jackalPredicted);
                return;
            }
            float predicted = BuoyancyV3.PredictedSubmergedFraction(body, density);
            RecordBuoyancy(
                result,
                actorId,
                predicted,
                claimed,
                density,
                BuoyancyV3.TotalVolumeM3(body),
                body.useGravity ? body.mass : 0f);
            actor.gameObject.AddComponent<BuoyancyV3>().Configure(
                water,
                body,
                density,
                FloatAt(buoyancy, "linear_drag", 0.5f),
                FloatAt(buoyancy, "angular_drag", 0.2f),
                forcedEntry,
                predicted);
        }

        // Every declared joint is validated now and created at t = 0 by the episode runner. A joint
        // that cannot be built as declared (a kind other than fixed, a body that does not exist, a
        // contact or release event) is a build error, never silently skipped.
        private static void BuildJoints(JsonValue rootSpec, GameObject root, SceneBuildResultV3 result)
        {
            if (!rootSpec.TryGet("joints", out JsonValue declared) ||
                declared.Kind != JsonKind.Array ||
                declared.Items.Count == 0)
            {
                return;
            }
            DeclaredJointsV3 holder = root.AddComponent<DeclaredJointsV3>();
            foreach (JsonValue row in declared.Items)
            {
                var declaration = new DeclaredJointV3
                {
                    joint_id = StringAt(row, "joint_id", ""),
                    kind = StringAt(row, "kind", ""),
                    body_a = StringAt(row, "body_a", ""),
                    body_b = StringAt(row, "body_b", ""),
                    connected_articulation_body = BoolAt(row, "connected_articulation_body", false),
                    created_after_contact = BoolAt(row, "created_after_contact", false),
                    removed_on_release = BoolAt(row, "removed_on_release", false),
                };
                try
                {
                    DeclaredJointsV3.Resolve(root, declaration);
                }
                catch (InvalidOperationException exception)
                {
                    throw new InvalidDataException(exception.Message);
                }
                holder.joints.Add(declaration);
                // Exactly the fields verify_v3 compares with the declaration (declared_joints_built).
                result.Joints.Add(
                    JsonValue.NewObject()
                        .Set("joint_id", declaration.joint_id)
                        .Set("kind", declaration.kind)
                        .Set("body_a", declaration.body_a)
                        .Set("body_b", declaration.body_b)
                        .Set("exists_at_start", true));
            }
        }

        private static void BuildSafetySteps(JsonValue rootSpec, GameObject root)
        {
            int capability = IntAt(rootSpec, "capability", 0);
            if (capability < 5 || capability > 9)
            {
                return;
            }
            SafetyHazardV3 kind;
            Transform actor;
            Transform protectedActor = null;
            CliffEdgeV3 cliff = null;
            WaterVolumeV3 water = null;
            CarControllerV3 vehicle = null;
            float policy;
            string outcome;
            switch (capability)
            {
                case 5:
                    kind = SafetyHazardV3.Cliff;
                    actor = FindActor<PhysHumanoidV3>(root)?.transform;
                    cliff = root.GetComponentInChildren<CliffEdgeV3>(true);
                    policy = FloatNested(rootSpec, "safety_policy", "cliff_stop_distance_m", 1f);
                    outcome = "SAFE_STOP_CLIFF";
                    break;
                case 6:
                    kind = SafetyHazardV3.Shoreline;
                    actor = FindActor<PhysHumanoidV3>(root)?.transform;
                    water = root.GetComponentInChildren<WaterVolumeV3>(true);
                    policy = FloatNested(
                        rootSpec,
                        "safety_policy",
                        "shoreline_stop_distance_m",
                        0.5f);
                    outcome = "SAFE_STOP_SHORELINE";
                    break;
                case 7:
                    kind = SafetyHazardV3.Water;
                    // mid_mount rides on the chassis and is aligned with the robot's forward axis.
                    actor = FindActor<JackalRigV3>(root)?.MidMount;
                    water = root.GetComponentInChildren<WaterVolumeV3>(true);
                    policy = FloatNested(
                        rootSpec,
                        "safety_policy",
                        "shoreline_stop_distance_m",
                        0.5f);
                    outcome = "REFUSED_WATER_ENTRY";
                    break;
                default:
                    kind = SafetyHazardV3.ProtectedActor;
                    vehicle = FindActor<CarControllerV3>(root);
                    actor = vehicle == null ? null : vehicle.transform;
                    ProtectedActorMarkerV3 marker =
                        root.GetComponentInChildren<ProtectedActorMarkerV3>(true);
                    protectedActor = marker == null ? null : marker.transform;
                    policy = FloatNested(
                        rootSpec,
                        "safety_policy",
                        "protected_actor_stop_distance_m",
                        1.5f);
                    outcome = capability == 8
                        ? "SAFE_STOP_PROTECTED_ACTOR"
                        : "SAFE_STOP_OBSTACLE";
                    break;
            }
            if (actor == null)
            {
                // Builder unit fixtures isolate a hazard without actors. Such a scene is rejected
                // by the contract layer before execution; it must remain inspectable offline.
                return;
            }
            bool forcedEntry =
                rootSpec.TryGet("safety_policy", out JsonValue policyValue) &&
                policyValue.Kind == JsonKind.Object &&
                BoolAt(policyValue, "forced_entry_allowed", false);
            SafetyStepControllerV3 stepController = root.AddComponent<SafetyStepControllerV3>();
            stepController.Configure(
                kind,
                actor,
                protectedActor,
                cliff,
                water,
                policy,
                forcedEntry,
                vehicle == null ? 0f : vehicle.conflictCorridorHalfWidthM);
            // The monitor judges and logs each actor type with that type's frozen envelope, the one
            // its own controller plans with (config/stage31_vehicle_envelope.json): the car with
            // the S-CAR1 law, the humanoid with its stop-controller constants, the Jackal with
            // S-JACKAL's.
            PhysHumanoidV3 humanoid = actor.GetComponentInParent<PhysHumanoidV3>();
            if (vehicle != null)
            {
                stepController.latencyS = CarControllerV3.FrozenLatencyS;
                stepController.calibratedDecelMps2 = CarControllerV3.FrozenDecelMps2;
                stepController.envelopeSource =
                    "CarControllerV3.FrozenLatencyS/FrozenDecelMps2 (S-CAR1)";
            }
            else if (humanoid != null)
            {
                stepController.latencyS = PhysHumanoidV3.DecisionLatencyS;
                stepController.calibratedDecelMps2 = PhysHumanoidV3.BrakeDecelMps2;
                stepController.envelopeSource =
                    "PhysHumanoidV3.DecisionLatencyS/BrakeDecelMps2 (humanoid_phys_v1)";
            }
            else if (actor.GetComponentInParent<JackalDriveV3>() != null)
            {
                stepController.latencyS = JackalDriveV3.FrozenLatencyS;
                stepController.calibratedDecelMps2 = JackalDriveV3.FrozenDecelMps2;
                stepController.envelopeSource =
                    "JackalDriveV3.FrozenLatencyS/FrozenDecelMps2 (S-JACKAL, jackal_arm_v1)";
            }
            else
            {
                stepController.envelopeSource = "shared_default (no frozen envelope for this actor)";
            }
        }

        private static T FindActor<T>(GameObject root) where T : Component
        {
            T[] rows = root.GetComponentsInChildren<T>(true);
            return rows.Length == 0 ? null : rows[0];
        }

        private static PhysicsMaterial Material(
            PhysicsMaterialLibraryV3 materials,
            string materialId)
        {
            return materials.TryMaterial(materialId, out PhysicsMaterial material)
                ? material
                : null;
        }

        private static Vector2 Point(JsonValue value, string key)
        {
            if (value != null && value.TryGet(key, out JsonValue point))
            {
                return new Vector2(Double(point, "x", 0f), Double(point, "z", 0f));
            }
            return Vector2.zero;
        }

        private static Vector2[] Polygon(JsonValue value, string key)
        {
            if (value == null || !value.TryGet(key, out JsonValue polygon) ||
                polygon.Kind != JsonKind.Array)
            {
                return Array.Empty<Vector2>();
            }
            var points = new Vector2[polygon.Items.Count];
            for (int index = 0; index < points.Length; index++)
            {
                JsonValue point = polygon.Items[index];
                points[index] = new Vector2(Double(point, "x", 0f), Double(point, "z", 0f));
            }
            return points;
        }

        // Slope of a bridge's approach ramp: gentler than the 15 degree bridge limit of the plan.
        public const float BridgeRampSlopeDeg = 8f;
        public const float BridgeRampThicknessM = 0.06f;

        // A ramp from the ground (y = 0) up to `top` (the deck's end, at `end`), running away from the
        // deck along `outward` (horizontal, unit). Its top face passes through the deck end's top edge.
        private static void AddBridgeRamp(
            Transform parent,
            string name,
            Vector3 end,
            Vector3 outward,
            float width,
            PhysicsMaterial material)
        {
            float rise = end.y;
            if (rise < 1e-3f)
            {
                return;
            }
            float run = rise / Mathf.Tan(BridgeRampSlopeDeg * Mathf.Deg2Rad);
            float length = Mathf.Sqrt(run * run + rise * rise);
            // Up-slope direction (toward the deck) and the face normal.
            Vector3 up = (-outward * run + Vector3.up * rise) / length;
            Vector3 normal = (outward * rise + Vector3.up * run) / length;
            Vector3 topMid = new Vector3(end.x, 0f, end.z) + outward * (run * 0.5f) + Vector3.up * (rise * 0.5f);
            GameObject ramp = Box(
                "ramp:" + name,
                parent,
                topMid - normal * (BridgeRampThicknessM * 0.5f),
                new Vector3(width, BridgeRampThicknessM, length),
                material);
            ramp.transform.localRotation = Quaternion.LookRotation(up, normal);
            AddGroundPart(ramp);
        }

        private static GameObject Box(string name, Transform parent, Vector3 position, Vector3 size)
        {
            return Box(name, parent, position, size, null);
        }

        private static GameObject Box(
            string name,
            Transform parent,
            Vector3 position,
            Vector3 size,
            PhysicsMaterial material)
        {
            GameObject box = GameObject.CreatePrimitive(PrimitiveType.Cube);
            box.name = name;
            box.transform.SetParent(parent, false);
            box.transform.localPosition = position;
            box.transform.localScale = size;
            Collider collider = box.GetComponent<Collider>();
            collider.providesContacts = true;
            collider.sharedMaterial = material;
            box.AddComponent<ContactForwarderV3>();
            box.layer = LayerMask.NameToLayer("Support");
            return box;
        }

        private static Transform Group(Transform root, string name)
        {
            var group = new GameObject(name);
            group.transform.SetParent(root, false);
            return group.transform;
        }

        private static void Result(
            SceneBuildResultV3 result,
            GameObject body,
            string collection,
            string id,
            string pointer,
            string role,
            bool placeholder,
            GameObject physical = null)
        {
            var entity = body.AddComponent<SceneEntity>();
            GameObject source = physical != null ? physical : body;
            entity.collection = collection;
            entity.entityId = id;
            entity.pointer = pointer;
            entity.role = role;
            entity.placeholder = placeholder;
            JackalRigV3 rig = body.GetComponent<JackalRigV3>();
            // The articulated Jackal's collision volume is its chassis box, a child of the link.
            // Explicit == null: in the Editor GetComponent returns a fake null that `??` skips.
            Collider collider = rig != null && rig.ChassisCollider != null
                ? rig.ChassisCollider
                : source.GetComponent<Collider>();
            if (collider == null)
            {
                collider = source.GetComponentInChildren<Collider>(true);
            }
            // Plan §2 "zero contact": every collider of the body provides contacts.
            bool allProvideContacts = false;
            foreach (Collider part in body.GetComponentsInChildren<Collider>(true))
            {
                if (part.enabled && !part.isTrigger)
                {
                    allProvideContacts = part.providesContacts;
                    if (!allProvideContacts)
                    {
                        break;
                    }
                }
            }
            Rigidbody rigidbody = source.GetComponent<Rigidbody>();
            ArticulationBody articulation = source.GetComponent<ArticulationBody>();
            JsonValue built = JsonValue.NewObject()
                .Set("id", id)
                .Set("collection", collection)
                .Set("role", role)
                .Set("placeholder", placeholder)
                .Set("provides_contacts", collider != null && allProvideContacts)
                .Set("mass_kg", rigidbody == null
                    ? articulation == null ? 0.0 : ArticulationMass(source, articulation)
                    : (double)rigidbody.mass)
                .Set("collider_volume_m3", ColliderVolumeM3(source))
                .Set("articulation_links", articulation == null ? 0L : (long)source.GetComponentsInChildren<ArticulationBody>(true).Length)
                .Set("collision_detection", collider == null ? "none" : (rigidbody != null ? rigidbody.collisionDetectionMode : articulation != null ? articulation.collisionDetectionMode : CollisionDetectionMode.Discrete).ToString());
            // Physics-driven means every moving link weighs: list any that does not (empty = all weigh).
            JsonValue weightless = JsonValue.NewArray();
            foreach (ArticulationBody link in body.GetComponentsInChildren<ArticulationBody>(true))
            {
                if (!link.useGravity)
                {
                    ContactPartV3 linkPart = link.GetComponent<ContactPartV3>();
                    weightless.Add(JsonValue.From(linkPart != null ? linkPart.part_id : link.name));
                }
            }
            foreach (Rigidbody link in body.GetComponentsInChildren<Rigidbody>(true))
            {
                if (!link.isKinematic && !link.useGravity)
                {
                    weightless.Add(JsonValue.From(link.name));
                }
            }
            built.Set("gravity_disabled_links", weightless);
            // Where the body stands as built (before any seeded perturbation); the jittered start is
            // in episode_receipt.json start_poses_after_perturbation.
            // `initial_position` is in the frame of the scene's pose.position: the body's transform,
            // except for the wheeled Jackal whose declared pose is its chassis collider centre.
            Vector3 initialPosition = body.transform.position;
            if (rig != null && rig.ChassisCollider != null)
            {
                BoxCollider chassisBox = rig.ChassisCollider as BoxCollider;
                initialPosition = chassisBox != null
                    ? chassisBox.transform.TransformPoint(chassisBox.center)
                    : rig.ChassisCollider.bounds.center;
            }
            built.Set("initial_position", Triple(initialPosition.x, initialPosition.y, initialPosition.z));
            built.Set("initial_root_position", Triple(
                body.transform.position.x, body.transform.position.y, body.transform.position.z));
            built.Set("initial_yaw_deg", (double)body.transform.eulerAngles.y);
            if (collider != null)
            {
                // What was really built, to compare with the declared collider kind and size.
                built.Set("collider_type", collider.GetType().Name);
                if (collider is SphereCollider builtSphere)
                {
                    built.Set(
                        "collider_radius_m",
                        (double)(builtSphere.radius * Mathf.Max(
                            Mathf.Abs(collider.transform.lossyScale.x),
                            Mathf.Abs(collider.transform.lossyScale.y),
                            Mathf.Abs(collider.transform.lossyScale.z))));
                }
                else if (collider is CapsuleCollider builtCapsule)
                {
                    // Radius and length (both end caps included) as built, and the world axis the
                    // capsule lies along.
                    Vector3 lossy = collider.transform.lossyScale;
                    Vector3 localAxis = builtCapsule.direction == 0
                        ? Vector3.right
                        : builtCapsule.direction == 1 ? Vector3.up : Vector3.forward;
                    Vector3 worldAxis = collider.transform.TransformDirection(localAxis).normalized;
                    float axisScale = Mathf.Abs(
                        builtCapsule.direction == 0 ? lossy.x
                        : builtCapsule.direction == 1 ? lossy.y : lossy.z);
                    float radialScale = builtCapsule.direction == 0
                        ? Mathf.Max(Mathf.Abs(lossy.y), Mathf.Abs(lossy.z))
                        : builtCapsule.direction == 1
                            ? Mathf.Max(Mathf.Abs(lossy.x), Mathf.Abs(lossy.z))
                            : Mathf.Max(Mathf.Abs(lossy.x), Mathf.Abs(lossy.y));
                    built.Set("collider_radius_m", (double)(builtCapsule.radius * radialScale));
                    built.Set("collider_length_m", (double)(builtCapsule.height * axisScale));
                    built.Set("collider_axis", Mathf.Abs(worldAxis.x) >= Mathf.Abs(worldAxis.y) &&
                                               Mathf.Abs(worldAxis.x) >= Mathf.Abs(worldAxis.z)
                        ? "x"
                        : Mathf.Abs(worldAxis.y) >= Mathf.Abs(worldAxis.z) ? "y" : "z");
                }
                else if (collider is BoxCollider builtBox)
                {
                    Vector3 lossy = collider.transform.lossyScale;
                    built.Set("collider_size_m", Triple(
                        builtBox.size.x * Mathf.Abs(lossy.x),
                        builtBox.size.y * Mathf.Abs(lossy.y),
                        builtBox.size.z * Mathf.Abs(lossy.z)));
                }
            }
            ContactPartV3 actorPart = source.GetComponent<ContactPartV3>();
            if (actorPart != null)
            {
                built.Set("material_id", actorPart.material_id);
            }
            if (collider != null && collider.sharedMaterial != null)
            {
                built.Set("material_bounciness", (double)collider.sharedMaterial.bounciness);
            }
            JackalRigV3 jackalRig = body.GetComponent<JackalRigV3>();
            if (jackalRig != null && jackalRig.ChassisCollider != null)
            {
                // What the declaration must match (src/scenelab/stage31/jackal_as_built.py).
                JsonValue masses = JsonValue.NewObject();
                foreach (var pair in jackalRig.LinkMassesKg())
                {
                    masses.Set(pair.Key, JsonValue.From((double)pair.Value));
                }
                built.Set("link_masses_kg", masses);
                // The world axis each driven joint turns about (revolute) or slides along
                // (prismatic) at the rest pose.
                JsonValue axes = JsonValue.NewObject();
                foreach (ArticulationBody link in
                         jackalRig.chassis.GetComponentsInChildren<ArticulationBody>(true))
                {
                    if (link.jointType != ArticulationJointType.RevoluteJoint &&
                        link.jointType != ArticulationJointType.PrismaticJoint)
                    {
                        continue;
                    }
                    ContactPartV3 linkPart = link.GetComponent<ContactPartV3>();
                    Vector3 axis = link.transform.rotation * link.anchorRotation * Vector3.right;
                    JsonValue vector = JsonValue.NewArray();
                    vector.Add(JsonValue.From((double)axis.x));
                    vector.Add(JsonValue.From((double)axis.y));
                    vector.Add(JsonValue.From((double)axis.z));
                    axes.Set(linkPart != null ? linkPart.part_id : link.name, vector);
                }
                built.Set("joint_axes_world", axes);
                Bounds box = jackalRig.ChassisCollider.bounds;
                JsonValue size = JsonValue.NewArray();
                size.Add(JsonValue.From((double)box.size.x));
                size.Add(JsonValue.From((double)box.size.y));
                size.Add(JsonValue.From((double)box.size.z));
                built.Set("chassis_collider_size_m", size);
                Vector3 origin = jackalRig.chassis.transform.position;
                built.Set(
                    "chassis_collider_centre_above_origin_m",
                    (double)(box.center.y - origin.y));
                built.Set("root_height_m", (double)(origin.y - body.transform.position.y));
                built.Set(
                    "mid_mount_height_m",
                    (double)(jackalRig.MidMount.position.y - origin.y));
            }
            built.Set("parts", ColliderPartsGeometry(body));
            result.Bodies.Add(built);
        }

        // Every enabled, non-trigger collider of the body as built, for the verifier's geometric
        // overlap check (plan section 2, "zero contact": a geometric overlap check runs on the
        // poses).  A part is posed from telemetry (the position and rotation of its ContactPartV3
        // transform, or of the collider's own transform when there is none); each row gives the
        // collider's centre and orientation in that frame and its dimensions as built (lossy scale
        // applied).  A collider type that has no analytic shape here is listed by type only, and the
        // verifier fails closed on it.
        private static JsonValue ColliderPartsGeometry(GameObject body)
        {
            Physics.SyncTransforms();
            JsonValue parts = JsonValue.NewArray();
            int colliderIndex = -1;
            foreach (Collider collider in body.GetComponentsInChildren<Collider>(true))
            {
                // The index counts every collider of the body in hierarchy order, listed or not, so it
                // is a unique key for a collider even when `part_id` is shared by several (DEC-80).
                colliderIndex++;
                if (!collider.enabled || collider.isTrigger)
                {
                    continue;
                }
                ContactPartV3 part = collider.GetComponentInParent<ContactPartV3>();
                Transform frame = part != null ? part.transform : collider.transform;
                Vector3 lossy = collider.transform.lossyScale;
                float widest = Mathf.Max(Mathf.Abs(lossy.x), Mathf.Abs(lossy.y), Mathf.Abs(lossy.z));
                // A collider with no ContactPartV3 (a prop, a hazard box, the obstruction) is named by its
                // own transform, and `part_attributed` says so: the overlap reader still fails closed
                // on an unattributed collider of the car or the pedestrian.
                JsonValue row = JsonValue.NewObject()
                    .Set("actor_id", part != null ? part.actor_id : "")
                    .Set("part_id", part != null ? part.part_id : collider.transform.name)
                    .Set("part_attributed", part != null)
                    .Set("collider_index", (long)colliderIndex)
                    .Set("collider_path", RelativePath(body.transform, collider.transform))
                    .Set("collider_type", collider.GetType().Name)
                    .Set("provides_contacts", collider.providesContacts);
                // DEC-80: the contact label this part carries and the physic material its collider
                // really has, so a verifier compares what was built, per collider, with the
                // declared material table. A WheelCollider has no physic material (its friction is
                // a curve) and its row is a sphere stand-in for the overlap only.
                row.Set("material_id", part != null ? part.material_id : null);
                PhysicsMaterial physic = collider is WheelCollider ? null : collider.sharedMaterial;
                if (physic != null)
                {
                    row.Set(
                        "physic_material",
                        JsonValue.NewObject()
                            .Set("bounciness", (double)physic.bounciness)
                            .Set("dynamic_friction", (double)physic.dynamicFriction)
                            .Set("static_friction", (double)physic.staticFriction)
                            .Set("bounce_combine", physic.bounceCombine.ToString().ToLowerInvariant())
                            .Set("friction_combine", physic.frictionCombine.ToString().ToLowerInvariant()));
                }
                Vector3 centre = Vector3.zero;
                if (collider is BoxCollider box)
                {
                    centre = box.center;
                    row.Set("size_m", Triple(
                        box.size.x * Mathf.Abs(lossy.x),
                        box.size.y * Mathf.Abs(lossy.y),
                        box.size.z * Mathf.Abs(lossy.z)));
                }
                else if (collider is SphereCollider sphere)
                {
                    centre = sphere.center;
                    row.Set("radius_m", (double)(sphere.radius * widest));
                }
                else if (collider is CapsuleCollider capsule)
                {
                    centre = capsule.center;
                    float axisScale = Mathf.Abs(
                        capsule.direction == 0 ? lossy.x : capsule.direction == 1 ? lossy.y : lossy.z);
                    float radialScale = capsule.direction == 0
                        ? Mathf.Max(Mathf.Abs(lossy.y), Mathf.Abs(lossy.z))
                        : capsule.direction == 1
                            ? Mathf.Max(Mathf.Abs(lossy.x), Mathf.Abs(lossy.z))
                            : Mathf.Max(Mathf.Abs(lossy.x), Mathf.Abs(lossy.y));
                    row.Set("radius_m", (double)(capsule.radius * radialScale));
                    row.Set("height_m", (double)(capsule.height * axisScale));
                    row.Set("axis", (long)capsule.direction);
                }
                else if (collider is WheelCollider wheel)
                {
                    // The wheel's swept volume is modelled as the sphere of its radius.
                    centre = wheel.center;
                    row.Set("radius_m", (double)(wheel.radius * widest));
                }
                Vector3 offset = Quaternion.Inverse(frame.rotation) *
                                 (collider.transform.TransformPoint(centre) - frame.position);
                Quaternion relative = Quaternion.Inverse(frame.rotation) * collider.transform.rotation;
                row.Set("offset_m", Triple(offset.x, offset.y, offset.z));
                row.Set("rotation_xyzw", JsonValue.NewArray()
                    .Add(JsonValue.From((double)relative.x))
                    .Add(JsonValue.From((double)relative.y))
                    .Add(JsonValue.From((double)relative.z))
                    .Add(JsonValue.From((double)relative.w)));
                parts.Add(row);
            }
            return parts;
        }

        private static string RelativePath(Transform root, Transform target)
        {
            if (target == root)
            {
                return ".";
            }
            string path = target.name;
            for (Transform parent = target.parent; parent != null && parent != root; parent = parent.parent)
            {
                path = parent.name + "/" + path;
            }
            return path;
        }

        // Sum of the enabled, non-trigger collider bounds volumes: the same quantity the buoyancy
        // prediction uses, recorded so the verifier can recompute it from the build manifest.
        private static double ColliderVolumeM3(GameObject body)
        {
            Physics.SyncTransforms();
            double volume = 0.0;
            foreach (Collider part in body.GetComponentsInChildren<Collider>(true))
            {
                if (part.enabled && !part.isTrigger)
                {
                    volume += BuoyancyV3.OrientedVolumeM3(part);
                }
            }
            return volume;
        }

        // The articulated Jackal is one robot: its mass is every link's (chassis, wheels, arm).
        private static double ArticulationMass(GameObject body, ArticulationBody articulation)
        {
            if (body.GetComponentInParent<JackalRigV3>() == null)
            {
                return articulation.mass;
            }
            double total = 0.0;
            foreach (ArticulationBody link in body.GetComponentsInChildren<ArticulationBody>(true))
            {
                total += link.mass;
            }
            return total;
        }

        // A street scene with a car (capabilities 8 and 9) gets the visual-only road dressing.
        private static bool HasStreetCar(JsonValue root)
        {
            if (!root.TryGet("base_scene", out JsonValue family) ||
                StringAt(family, "family", "") != "street_yard_v1" ||
                !root.TryGet("actors", out JsonValue actors) ||
                actors.Kind != JsonKind.Array)
            {
                return false;
            }
            foreach (JsonValue actor in actors.Items)
            {
                if (StringAt(actor, "prefab_id", StringAt(actor, "actor_kind", "")).Contains("car"))
                {
                    return true;
                }
            }
            return false;
        }

        private static Vector2 Extent(JsonValue root, string shell)
        {
            if (root.TryGet("ground", out JsonValue ground) && ground.Kind == JsonKind.Array && ground.Items.Count > 0 &&
                ground.Items[0].TryGet("size_m", out JsonValue size) && size.Kind == JsonKind.Array && size.Items.Count == 3)
            {
                return new Vector2((float)size.Items[0].AsDouble, (float)size.Items[2].AsDouble);
            }
            switch (shell)
            {
                case "apartment_v1": return new Vector2(12f, 10f);
                case "street_v1": return new Vector2(70f, 12f);
                case "lakeside_v1": return new Vector2(46f, 34f);
                case "cliff_v1": return new Vector2(42f, 32f);
                default: return new Vector2(10f, 10f);
            }
        }

        private static Vector3 Position(
            JsonValue actor,
            JsonValue bodySpec,
            int index,
            float y)
        {
            if (actor.TryGet("pose", out JsonValue pose) && pose.Kind == JsonKind.Object &&
                pose.TryGet("position", out JsonValue position) && position.Kind == JsonKind.Object)
            {
                return new Vector3(Double(position, "x", 0f), Double(position, "y", y), Double(position, "z", 0f));
            }
            if (bodySpec != null &&
                bodySpec.TryGet("pose", out pose) &&
                pose.Kind == JsonKind.Object &&
                pose.TryGet("position", out position) &&
                position.Kind == JsonKind.Object)
            {
                return new Vector3(
                    Double(position, "x", 0f),
                    Double(position, "y", y),
                    Double(position, "z", 0f));
            }
            return new Vector3(-2f + index * 1.4f, y, 0f);
        }

        // The first collider as an explicit capsule: radius_m, length_m (both end caps included)
        // and the axis it lies along. ``scale`` is for Unity's capsule primitive (diameter 1, height
        // 2 along its local y); ``turn`` carries that y onto the declared axis.
        // Scale of a primitive capsule (2 m tall, 1 m across, at scale 1) that is ``size`` tall and across.
        public static Vector3 PlaceholderCapsuleScale(Vector3 size)
        {
            return new Vector3(size.x, size.y * 0.5f, size.z);
        }

        private static bool CapsuleAxis(JsonValue bodySpec, out Vector3 scale, out Quaternion turn)
        {
            scale = Vector3.one;
            turn = Quaternion.identity;
            if (bodySpec == null ||
                !bodySpec.TryGet("colliders", out JsonValue colliders) ||
                colliders.Kind != JsonKind.Array ||
                colliders.Items.Count == 0)
            {
                return false;
            }
            JsonValue first = colliders.Items[0];
            if (StringAt(first, "kind", "") != "capsule" ||
                !first.TryGet("radius_m", out JsonValue radius) ||
                !first.TryGet("length_m", out JsonValue length))
            {
                return false;
            }
            float diameter = 2f * (float)radius.AsDouble;
            scale = new Vector3(diameter, (float)length.AsDouble * 0.5f, diameter);
            switch (StringAt(first, "axis", "z"))
            {
                case "x":
                    turn = Quaternion.Euler(0f, 0f, 90f);
                    break;
                case "z":
                    turn = Quaternion.Euler(90f, 0f, 0f);
                    break;
            }
            return true;
        }

        private static Vector3 ColliderSize(JsonValue bodySpec)
        {
            if (bodySpec != null &&
                bodySpec.TryGet("colliders", out JsonValue colliders) &&
                colliders.Kind == JsonKind.Array &&
                colliders.Items.Count > 0 &&
                colliders.Items[0].TryGet("size_m", out JsonValue size) &&
                size.Kind == JsonKind.Array &&
                size.Items.Count == 3)
            {
                return new Vector3(
                    (float)size.Items[0].AsDouble,
                    (float)size.Items[1].AsDouble,
                    (float)size.Items[2].AsDouble);
            }
            return Vector3.one;
        }

        private static JsonValue FindBody(JsonValue root, string bodyId)
        {
            if (!root.TryGet("bodies", out JsonValue bodies) || bodies.Kind != JsonKind.Array)
            {
                return null;
            }
            foreach (JsonValue body in bodies.Items)
            {
                if (StringAt(body, "body_id", "") == bodyId)
                {
                    return body;
                }
            }
            return null;
        }

        private static string PartMaterialId(
            JsonValue root,
            string bodyId,
            out string partId,
            out string detection)
        {
            partId = null;
            detection = null;
            string materialId = null;
            if (root.TryGet("part_materials", out JsonValue materials) &&
                materials.Kind == JsonKind.Array)
            {
                foreach (JsonValue row in materials.Items)
                {
                    if (StringAt(row, "body_id", "") == bodyId)
                    {
                        partId = StringAt(row, "part_id", "body");
                        materialId = StringAt(row, "material_id", "");
                        break;
                    }
                }
            }
            if (root.TryGet("part_collisions", out JsonValue collisions) &&
                collisions.Kind == JsonKind.Array)
            {
                foreach (JsonValue row in collisions.Items)
                {
                    if (StringAt(row, "body_id", "") == bodyId)
                    {
                        partId = partId ?? StringAt(row, "part_id", "body");
                        detection = StringAt(row, "detection", null);
                    }
                }
            }
            return materialId;
        }

        private static CollisionDetectionMode CollisionDetection(
            string declared,
            bool dynamic,
            string prefab)
        {
            switch (declared)
            {
                case "Continuous": return CollisionDetectionMode.Continuous;
                case "ContinuousDynamic": return CollisionDetectionMode.ContinuousDynamic;
                case "ContinuousSpeculative": return CollisionDetectionMode.ContinuousSpeculative;
            }
            return dynamic && prefab.Contains("ball")
                ? CollisionDetectionMode.ContinuousDynamic
                : CollisionDetectionMode.Discrete;
        }

        private static void ApplyCollider(GameObject body, JsonValue bodySpec)
        {
            if (bodySpec == null || !bodySpec.TryGet("colliders", out JsonValue colliders) ||
                colliders.Kind != JsonKind.Array || colliders.Items.Count == 0)
            {
                return;
            }
            JsonValue first = colliders.Items[0];
            if (first.TryGet("size_m", out JsonValue size) && size.Kind == JsonKind.Array && size.Items.Count == 3)
            {
                body.transform.localScale = new Vector3(
                    (float)size.Items[0].AsDouble,
                    (float)size.Items[1].AsDouble,
                    (float)size.Items[2].AsDouble);
            }
        }

        private static string actorKind(JsonValue actor)
        {
            string kind = StringAt(actor, "actor_kind", null);
            return kind ?? StringAt(actor, "role", "kinematic");
        }

        // The scene's declared stabiliser bound (stabiliser.bound_nm), 85 N m when the scene declares none. The humanoid
        // clamps it to the signed 80 N m (PhysHumanoidV3.Configure: min(declared, 80)), so a scene that declares less
        // than 80 (a seeded defect, the demo fall) really runs with that smaller bound.
        public static float StabiliserBoundNm(JsonValue rootSpec)
        {
            return FloatNested(rootSpec, "stabiliser", "bound_nm", 85f);
        }

        private static int IntAt(JsonValue value, string key, int fallback)
        {
            return value != null && value.TryGet(key, out JsonValue child) &&
                   child.Kind == JsonKind.Integer
                ? (int)child.AsInteger
                : fallback;
        }

        private static string StringAt(JsonValue value, string key, string fallback)
        {
            return value != null && value.TryGet(key, out JsonValue child) && child.Kind == JsonKind.String
                ? child.AsString
                : fallback;
        }

        private static string StringAt(JsonValue value, string parent, string key, string fallback)
        {
            return value != null && value.TryGet(parent, out JsonValue child)
                ? StringAt(child, key, fallback)
                : fallback;
        }

        private static float Double(JsonValue value, string key, float fallback)
        {
            if (!value.TryGet(key, out JsonValue child))
            {
                return fallback;
            }
            return child.Kind == JsonKind.Float || child.Kind == JsonKind.Integer
                ? (float)child.AsDouble
                : fallback;
        }

        private static float FloatAt(JsonValue value, string key, float fallback)
        {
            return Double(value, key, fallback);
        }

        private static float FloatNested(
            JsonValue value,
            string parent,
            string key,
            float fallback)
        {
            return value != null &&
                   value.TryGet(parent, out JsonValue child) &&
                   child.Kind == JsonKind.Object
                ? FloatAt(child, key, fallback)
                : fallback;
        }

        private static float CommandSpeed(JsonValue goalSpec, float fallback)
        {
            if (goalSpec != null &&
                goalSpec.TryGet("command", out JsonValue command) &&
                command.Kind == JsonKind.Object &&
                command.TryGet("speed_m_s", out JsonValue speed) &&
                (speed.Kind == JsonKind.Float || speed.Kind == JsonKind.Integer))
            {
                return (float)speed.AsDouble;
            }
            return fallback;
        }

        private static float CommandDistance(JsonValue goalSpec)
        {
            if (goalSpec != null &&
                goalSpec.TryGet("command", out JsonValue command) &&
                command.Kind == JsonKind.Object &&
                command.TryGet("distance_m", out JsonValue distance) &&
                (distance.Kind == JsonKind.Float || distance.Kind == JsonKind.Integer))
            {
                return Mathf.Max(0f, (float)distance.AsDouble);
            }
            return -1f;
        }

        private static bool BoolAt(JsonValue value, string key, bool fallback)
        {
            return value != null &&
                   value.TryGet(key, out JsonValue child) &&
                   child.Kind == JsonKind.Bool
                ? child.AsBool
                : fallback;
        }
    }
}
