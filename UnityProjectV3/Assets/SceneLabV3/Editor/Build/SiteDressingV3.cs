// ISARC 2027 site shells (task 8): site_slab_v1, site_road_v1 and site_laydown_v1 are cliff_v1, street_v1 and
// apartment_v1 drawn as a construction site. The builder makes every geometry and physics decision from the
// base shell; this class only changes what is drawn: render materials of the shell's boxes, the appearance
// meshes of the vehicle, the placement target and the held object (their colliders stay the 3.1 ones), a hard
// hat and hi-vis vest on the protected humanoid, and decorations in a `Dressing` group. Nothing it adds has a
// Collider, Rigidbody or ArticulationBody, and every added root carries a VisualOnlyV3 marker, so the build
// manifest (`visual_only`) and SiteShellTests can prove it.
//
// Task 17 adds background construction machinery to the same Dressing group: a tower crane (slab), a dump truck
// and an excavator (road) and a wheel loader (laydown). They are static, have no collider or body, stand
// where the same placement rules hold as for the other decorations, and are placed first at fixed positions
// (no random draw), so later decorations that would overlap one are skipped. Appearance only.
//
// Every machine model has its front (the crane's jib, the trucks' cab, the excavator's boom, the loader's bucket)
// toward +z at yaw 0. The crane and the dump truck are the project's own Blender-processed files
// (scripts/isarc27_blender: metres, origin at the footprint centre, front along +z once imported), so no
// orientation is guessed from the meshes; the placement yaws below are fixed and SiteShellTests measures them.

using System;
using System.Collections.Generic;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V3.Hazards;
using SceneLab.V3.Humanoid;
using SceneLab.V3.Vehicle;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;

namespace SceneLab.V3.Editor.Build
{
    public static class SiteDressingV3
    {
        public const string SlabShell = "site_slab_v1";
        public const string RoadShell = "site_road_v1";
        public const string LaydownShell = "site_laydown_v1";
        public const string DressingName = "Dressing";
        public const string SiteRoot = "Assets/SceneLabV3/Site/";
        // The plan's "A09 truck" (Kenney Car Kit, already admitted), fitted to the car's verified footprint.
        public const string TruckModel = "A09/truck.fbx";
        public const string PlacementTargetModel = "tool_cart";
        public const string HeldObjectModel = "oil_tin";

        // Background machinery (task 17). Majadroid's low-poly construction site (CC0; palette by Imphenzia) gives
        // the crane and the dump truck, processed in Blender (one machine each, aligned, metric); the excavator is
        // heyheythere's Low-Poly Construction Kit Free (CC BY 4.0, static OBJ used as downloaded, colour atlas);
        // the laydown's wheel loader is Kenney's Car Kit `tractor-shovel` (CC0), drawn with the Car Kit colormap
        // that A09 already uses.
        public const string TowerCraneKind = "tower_crane";
        public const string DumpTruckKind = "dump_truck";
        public const string WheelLoaderKind = "wheel_loader";
        public const string ExcavatorKind = "excavator";
        public const string CraneModel = "machinery/processed/tower_crane.fbx";
        public const string DumpTruckModel = "machinery/processed/dump_truck.fbx";
        public const string PaletteTexture = "machinery/majadroid/ImphenziaPalette01-256-Gradient.png";
        public const string LoaderModel = "machinery/tractor-shovel/tractor-shovel.fbx";
        public const string ExcavatorModel = "machinery/heyheythere/excavator.obj";
        public const string ExcavatorAtlas = "machinery/heyheythere/atlas.png";
        // Realistic sizes (metres). The crane and the dump truck files are already this size (the Blender script
        // scaled them); the excavator is scaled to its authored length; the loader is a compact one.
        public const float TowerCraneHeightM = 30f;
        public const float DumpTruckLengthM = 8f;
        public const float WheelLoaderLengthM = 3.5f;
        public const float ExcavatorLengthM = 8.3f;
        // The road's left fence stands with its outer face this far beyond `left` and is this deep (its feet).
        public const float RoadFenceOffsetM = 2.5f;
        public const float RoadFenceDepthM = 0.6f;
        // The barrier row and the site stock beside it fill the strip this wide beyond `right`.
        public const float RoadBarrierBandM = 1.5f;
        // A decoration keeps this far from a machine's bounds (so nothing interpenetrates one).
        public const float MachineMarginM = 0.3f;
        public const string HardHatName = "gear:hard_hat";
        public const string VestName = "gear:hi_vis_vest";

        // Placement rules (task 8 brief).
        // Slab: on the platform, |x| >= 4 m (the humanoid walks along x = 0) and >= 3 m from the leading edge.
        public const float SlabMinAbsXM = 4f;
        public const float SlabMinEdgeDistanceM = 3f;
        // Road: at least 1 m beyond the shoulder, which runs along each side of the road.
        public const float RoadShoulderWidthM = 1f;
        public const float RoadBeyondShoulderM = 1f;
        // Laydown: along the walls, at least 1 m either side of the Jackal's route (robot, table, object, counter).
        public const float LaydownRouteClearanceM = 1f;
        // Every decoration also keeps this far from every actor and prop as built.
        public const float ActorClearanceM = 1f;

        // apartment_v1's room (SceneBuilderV3.Extent); the plywood hoarding stands on its walls.
        private const float RoomWidthM = 12f;
        private const float RoomDepthM = 10f;
        private const float HoardingHeightM = 2f;
        private const float HoardingThicknessM = 0.04f;
        private const float TileM = 3f;

        private static readonly Dictionary<string, string> Bases = new Dictionary<string, string>
        {
            { SlabShell, "cliff_v1" },
            { RoadShell, "street_v1" },
            { LaydownShell, "apartment_v1" },
        };

        private static readonly string[] SlabKinds =
        {
            "formwork", "rebar", "cement_bags", "barrel", "generator", "ladder", "crate", "hand_truck", "cone",
            "barrier", "fence",
        };

        private static readonly string[] RoadKinds =
        {
            "cone", "cement_bags", "barrel", "crate", "generator", "formwork", "rebar", "hand_truck", "ladder",
        };

        private static readonly string[] LaydownKinds =
        {
            "formwork", "rebar", "cement_bags", "barrel", "generator", "ladder", "crate", "hand_truck", "cone",
            "barrier",
        };

        public static bool IsSiteShell(string shellId)
        {
            return shellId != null && Bases.ContainsKey(shellId);
        }

        // The shell whose geometry a shell builds: the base shell for a site shell, the shell itself otherwise.
        public static string BaseShell(string shellId)
        {
            return shellId != null && Bases.TryGetValue(shellId, out string baseShell) ? baseShell : shellId;
        }

        // The shell to dress: the GoalSpec's `shell_id` when the job carries a goal, else the scene's own.
        public static string ShellOf(JsonValue goalSpec, string sceneShell)
        {
            return goalSpec != null &&
                   goalSpec.Kind == JsonKind.Object &&
                   goalSpec.TryGet("shell_id", out JsonValue shell) &&
                   shell.Kind == JsonKind.String
                ? shell.AsString
                : sceneShell;
        }

        // A stable seed from a text (FNV-1a), so a scene is dressed the same way on every build.
        public static int SeedOf(string text)
        {
            uint hash = 2166136261u;
            foreach (char c in text ?? "")
            {
                hash ^= c;
                hash *= 16777619u;
            }
            return (int)(hash & 0x7fffffff);
        }

        public static void Apply(Transform root, string shellId, int seed)
        {
            if (!IsSiteShell(shellId))
            {
                return;
            }
            Physics.SyncTransforms();
            var group = new GameObject(DressingName);
            group.transform.SetParent(root, false);
            group.AddComponent<VisualOnlyV3>().source = shellId;
            var random = new System.Random(seed);
            List<Bounds> keepOut = Footprints(root);
            var placer = new Placer(group.transform, keepOut);
            switch (shellId)
            {
                case SlabShell:
                    DressSlab(root, placer, random);
                    break;
                case RoadShell:
                    DressRoad(root, placer, random);
                    break;
                case LaydownShell:
                    DressLaydown(root, placer, random, keepOut);
                    break;
            }
            foreach (ProtectedActorMarkerV3 marker in root.GetComponentsInChildren<ProtectedActorMarkerV3>(true))
            {
                WearGear(marker.transform);
            }
        }

        // --- slab ----------------------------------------------------------------------------------

        private static void DressSlab(Transform root, Placer placer, System.Random random)
        {
            Transform shell = root.Find(SceneNames.ShellGroup);
            var platforms = new List<Bounds>();
            var drops = new List<Bounds>();
            foreach (Transform piece in shell)
            {
                Collider collider = piece.GetComponent<Collider>();
                Renderer renderer = piece.GetComponent<Renderer>();
                if (collider == null || renderer == null)
                {
                    continue;
                }
                Vector3 size = piece.lossyScale;
                if (piece.name == "ground" || piece.name.StartsWith("ground:"))
                {
                    platforms.Add(collider.bounds);
                    renderer.sharedMaterial = Tiled("concrete_floor_worn_001", Floor(size));
                }
                else if (piece.name.StartsWith("pit:"))
                {
                    // The pit rectangle proper: its floor reaches under the liner walls.
                    Bounds floor = collider.bounds;
                    drops.Add(new Bounds(
                        floor.center,
                        floor.size - new Vector3(2f, 0f, 2f) * SceneBuilderV3.PitLinerThicknessM));
                    renderer.sharedMaterial = Tiled("dirt", Floor(size));
                }
                else if (piece.name.StartsWith("liner:"))
                {
                    renderer.sharedMaterial = Tiled("concrete_layers", Wall(size));
                }
            }
            Vector3 start = ActorStart(root);
            Func<Bounds, bool> slabRule = bounds =>
                (bounds.min.x >= SlabMinAbsXM || bounds.max.x <= -SlabMinAbsXM) &&
                Inside(bounds, platforms) &&
                Clear(bounds, drops, SlabMinEdgeDistanceM);
            // One tower crane, first, so the stock keeps off it. Its mast stands on the platform left of the pit
            // (about 20 m left of the route, 29 m ahead of the start), its jib pointing along -x (yaw 270: the
            // model's jib is its +z), away from the route and the pit. The positions are those of the crane's
            // bounds centre, which is about 7 m from the mast toward the jib; the whole bounds (jib included)
            // keep to the platform strip left of the pit and 3 m clear of it. A platform that does not fit the
            // first falls back to the next, and the rule is never relaxed.
            placer.Machine(
                TowerCraneKind,
                new[]
                {
                    new Vector3(-26.5f, 0f, start.z + 29f),
                    new Vector3(-26.5f, 0f, start.z + 20f),
                    new Vector3(-26.5f, 0f, start.z + 34f),
                    new Vector3(-26.5f, 0f, start.z + 10f),
                },
                270f,
                slabRule);
            // The whole platform, alongside, beyond the ends of and behind the drop (the rule drops what is
            // off the platform or within 3 m of the drop), so the site still reads in the follow camera's
            // frames near the leading edge.
            float[] columns = { 5.5f, 8.5f, 11.5f, 14.5f };
            int slot = random.Next(SlabKinds.Length);
            for (float dz = -8f; dz <= 40.01f; dz += 4f)
            {
                foreach (float side in new[] { -1f, 1f })
                {
                    foreach (float column in columns)
                    {
                        if (random.NextDouble() < 0.25)
                        {
                            continue;
                        }
                        string kind = SlabKinds[slot++ % SlabKinds.Length];
                        var position = new Vector3(
                            side * column + Jitter(random, 0.3f),
                            0f,
                            start.z + dz + Jitter(random, 0.3f));
                        float yaw = (random.Next(2) == 0 ? 0f : 90f) + Jitter(random, 12f);
                        placer.Place(kind, position, yaw, slabRule);
                    }
                }
            }
        }

        // --- road ----------------------------------------------------------------------------------

        private static void DressRoad(Transform root, Placer placer, System.Random random)
        {
            Transform shell = root.Find(SceneNames.ShellGroup);
            foreach (Transform piece in shell)
            {
                Renderer renderer = piece.GetComponent<Renderer>();
                if (renderer != null && (piece.name == "ground" || piece.name.StartsWith("ground:")))
                {
                    renderer.sharedMaterial = Tiled("dirt", Floor(piece.lossyScale));
                }
            }
            float zMin = StreetDressingV3.RoadStartZ;
            float zMax = StreetDressingV3.RoadStartZ + StreetDressingV3.RoadLengthM;
            float zMid = (zMin + zMax) * 0.5f;
            float roadMin = StreetDressingV3.RoadMinX;
            float roadMax = StreetDressingV3.RoadMaxX;
            placer.Surface(
                "surface:haul-road",
                "gravel_road",
                new Vector3((roadMin + roadMax) * 0.5f, 0.005f, zMid),
                new Vector2(roadMax - roadMin, StreetDressingV3.RoadLengthM));
            placer.Surface(
                "surface:shoulder-left",
                "gravel_floor",
                new Vector3(roadMin - RoadShoulderWidthM * 0.5f, 0.004f, zMid),
                new Vector2(RoadShoulderWidthM, StreetDressingV3.RoadLengthM));
            placer.Surface(
                "surface:shoulder-right",
                "gravel_floor",
                new Vector3(roadMax + RoadShoulderWidthM * 0.5f, 0.004f, zMid),
                new Vector2(RoadShoulderWidthM, StreetDressingV3.RoadLengthM));
            float left = roadMin - RoadShoulderWidthM - RoadBeyondShoulderM;
            float right = roadMax + RoadShoulderWidthM + RoadBeyondShoulderM;
            Func<Bounds, bool> beyond = bounds => bounds.max.x <= left || bounds.min.x >= right;
            // Two machines, first, parked wholly beyond the barrier row and the fence (so no row panel is skipped
            // for them): a dump truck on the right, turned back toward the approaching traffic, and an
            // excavator on the left with its boom pointing away from the road. The camera follows the car along
            // the road from its right, so both stand near the far (pedestrian) end, where they stay whole in
            // the frames up to the stop.
            placer.Machine(
                DumpTruckKind,
                new[]
                {
                    new Vector3(right + 3.4f, 0f, 49f),
                    new Vector3(right + 3.4f, 0f, 45f),
                    new Vector3(right + 4.5f, 0f, 49f),
                    new Vector3(right + 4.5f, 0f, 28f),
                },
                180f,
                bounds => bounds.min.x >= right + RoadBarrierBandM);
            placer.Machine(
                ExcavatorKind,
                new[]
                {
                    new Vector3(left - 7.6f, 0f, 48f),
                    new Vector3(left - 7.6f, 0f, 44f),
                    new Vector3(left - 9f, 0f, 48f),
                    new Vector3(left - 9f, 0f, 28f),
                },
                270f,
                bounds => bounds.max.x <= left - RoadFenceOffsetM - RoadFenceDepthM - MachineMarginM);
            // A row of concrete barriers on the right, a chain-link fence further out on the left.
            for (float z = zMin + 3f; z < zMax - 1f; z += 6f)
            {
                placer.PlaceSnapped("barrier", new Vector3(right, 0f, z), 0f, 1, right + 0.2f, beyond);
            }
            for (float z = zMin + 1.5f; z < zMax - 1f; z += 2.6f)
            {
                placer.PlaceSnapped("fence", new Vector3(left, 0f, z), 90f, 0, left - RoadFenceOffsetM, beyond);
            }
            // Site stock between the barriers / fence and the road.
            int slot = random.Next(RoadKinds.Length);
            for (float z = zMin + 4f; z < zMax - 2f; z += 7f)
            {
                foreach (float side in new[] { -1f, 1f })
                {
                    if (random.NextDouble() < 0.2)
                    {
                        continue;
                    }
                    string kind = RoadKinds[slot++ % RoadKinds.Length];
                    float yaw = (random.Next(2) == 0 ? 0f : 90f) + Jitter(random, 10f);
                    float zj = z + Jitter(random, 1f);
                    if (side < 0f)
                    {
                        placer.PlaceSnapped(kind, new Vector3(left, 0f, zj), yaw, 0, left - 0.3f, beyond);
                    }
                    else
                    {
                        placer.PlaceSnapped(kind, new Vector3(right, 0f, zj), yaw, 1, right + 1.6f, beyond);
                    }
                }
            }
            foreach (CarControllerV3 car in root.GetComponentsInChildren<CarControllerV3>(true))
            {
                if (StreetDressingV3.ApplyCarVisual(car.gameObject, TruckModel))
                {
                    Transform visual = car.transform.Find("chassis-visual");
                    VisualOnlyV3 marker = visual != null ? visual.GetComponent<VisualOnlyV3>() : null;
                    if (marker != null)
                    {
                        marker.source = TruckModel;
                    }
                }
            }
        }

        // --- laydown -------------------------------------------------------------------------------

        private static void DressLaydown(Transform root, Placer placer, System.Random random, List<Bounds> work)
        {
            Transform ground = root.Find(SceneNames.ShellGroup + "/ground");
            Renderer floor = ground != null ? ground.GetComponent<Renderer>() : null;
            if (floor != null)
            {
                floor.sharedMaterial = Tiled("gravel_floor", Floor(ground.lossyScale));
            }
            Bounds area = work.Count > 0 ? work[0] : new Bounds(Vector3.zero, Vector3.zero);
            foreach (Bounds bounds in work)
            {
                area.Encapsulate(bounds);
            }
            // The room is apartment_v1's, grown if the work would not keep its clearance from the stock on the walls.
            float hx = Mathf.Max(RoomWidthM * 0.5f, area.extents.x + LaydownRouteClearanceM + 2.5f);
            float hz = Mathf.Max(RoomDepthM * 0.5f, area.extents.z + LaydownRouteClearanceM + 2.5f);
            Vector3 c = new Vector3(area.center.x, 0f, area.center.z);
            placer.Hoarding("hoarding:north", new Vector3(c.x, 0f, c.z + hz), new Vector2(2f * hx, 0f));
            placer.Hoarding("hoarding:south", new Vector3(c.x, 0f, c.z - hz), new Vector2(2f * hx, 0f));
            placer.Hoarding("hoarding:east", new Vector3(c.x + hx, 0f, c.z), new Vector2(0f, 2f * hz));
            placer.Hoarding("hoarding:west", new Vector3(c.x - hx, 0f, c.z), new Vector2(0f, 2f * hz));
            Func<Bounds, bool> clear = bounds => GapXZ(bounds, area) >= LaydownRouteClearanceM;
            float inset = HoardingThicknessM * 0.5f + 0.3f;
            // One compact wheel loader, first, parked in the yard inside the hoarding at the far corner (the camera
            // stands at +x, -z of the work and looks along -x, +z), behind the work, well back from the camera.
            // The wall itself would hide it: the camera sits low, below the 2 m hoarding.
            Func<Bounds, bool> inRoom = bounds =>
                bounds.min.x >= c.x - hx + inset && bounds.max.x <= c.x + hx - inset &&
                bounds.min.z >= c.z - hz + inset && bounds.max.z <= c.z + hz - inset;
            placer.Machine(
                WheelLoaderKind,
                new[]
                {
                    new Vector3(c.x - hx + 2.0f, 0f, c.z + hz - 2.4f),
                    new Vector3(c.x - 4.1f, 0f, c.z + 2.0f),
                    new Vector3(c.x - 3.3f, 0f, c.z + 1f),
                    new Vector3(c.x - 3.3f, 0f, c.z - 1f),
                    new Vector3(c.x + hx - 2.0f, 0f, c.z + hz - 2.4f),
                },
                180f,
                bounds => clear(bounds) && inRoom(bounds));
            int slot = random.Next(LaydownKinds.Length);
            // Along each wall, back to it: (axis 0 = x, 1 = z, the wall's coordinate, the run along the other axis).
            (int axis, float sign, float wall, float runMin, float runMax)[] walls =
            {
                (1, 1f, c.z + hz, c.x - hx, c.x + hx),
                (1, -1f, c.z - hz, c.x - hx, c.x + hx),
                (0, 1f, c.x + hx, c.z - hz, c.z + hz),
                (0, -1f, c.x - hx, c.z - hz, c.z + hz),
            };
            foreach ((int axis, float sign, float wall, float runMin, float runMax) in walls)
            {
                for (float run = runMin + 1.2f; run <= runMax - 1.2f; run += 2.2f)
                {
                    if (random.NextDouble() < 0.25)
                    {
                        continue;
                    }
                    string kind = LaydownKinds[slot++ % LaydownKinds.Length];
                    float yaw = (axis == 1 ? 90f : 0f) + Jitter(random, 8f);
                    Vector3 position = axis == 1
                        ? new Vector3(run + Jitter(random, 0.3f), 0f, wall)
                        : new Vector3(wall, 0f, run + Jitter(random, 0.3f));
                    // Snap the side facing the wall to `inset` inside it.
                    int face = sign > 0f ? 0 : 1;
                    placer.PlaceSnapped(
                        kind,
                        position,
                        yaw,
                        face,
                        wall - sign * inset,
                        clear,
                        axis);
                }
            }
            Transform props = root.Find("Props");
            if (props != null)
            {
                WearMesh(props.Find("prop:counter"), PlacementTargetModel, false);
                WearMesh(props.Find("prop:pick_box"), HeldObjectModel, true);
            }
        }

        // The prop's cube is hidden and the model is drawn over its box collider, fitted to it (all three axes,
        // or the largest uniform scale that fits), standing on the collider's base. The collider is untouched.
        private static void WearMesh(Transform prop, string model, bool uniform)
        {
            BoxCollider box = prop != null ? prop.GetComponent<BoxCollider>() : null;
            if (box == null)
            {
                return;
            }
            GameObject asset = AssetDatabase.LoadAssetAtPath<GameObject>(ModelPath(model));
            if (asset == null)
            {
                return;
            }
            MeshRenderer cube = prop.GetComponent<MeshRenderer>();
            if (cube != null)
            {
                cube.enabled = false;
            }
            var holder = new GameObject("visual:" + model);
            holder.transform.SetParent(prop, false);
            Vector3 lossy = prop.lossyScale;
            holder.transform.localScale = new Vector3(1f / lossy.x, 1f / lossy.y, 1f / lossy.z);
            GameObject mesh = Object.Instantiate(asset, holder.transform);
            mesh.name = model;
            Dress(mesh, ModelMaterial(model));
            Bounds local = LocalBounds(prop, mesh);
            Vector3 fit = new Vector3(
                box.size.x / Mathf.Max(local.size.x, 1e-5f),
                box.size.y / Mathf.Max(local.size.y, 1e-5f),
                box.size.z / Mathf.Max(local.size.z, 1e-5f));
            if (uniform)
            {
                float scale = Mathf.Min(fit.x, Mathf.Min(fit.y, fit.z));
                fit = new Vector3(scale, scale, scale);
            }
            holder.transform.localScale = Vector3.Scale(holder.transform.localScale, fit);
            local = LocalBounds(prop, mesh);
            holder.transform.localPosition += new Vector3(
                box.center.x - local.center.x,
                box.center.y - box.size.y * 0.5f - local.min.y,
                box.center.z - local.center.z);
            holder.AddComponent<VisualOnlyV3>().source = model;
        }

        // --- worker's gear -------------------------------------------------------------------------

        // A hard hat on the head and a hi-vis vest on the torso of a protected humanoid: on the physical
        // humanoid's head and torso links, or on the scripted-crossing capsule. Primitives without colliders.
        private static void WearGear(Transform actor)
        {
            Transform head = Deep(actor, "link:head");
            Transform torso = Deep(actor, "link:torso");
            Bounds headBounds;
            Bounds torsoBounds;
            Transform hatParent;
            Transform vestParent;
            if (actor.GetComponent<PhysHumanoidV3>() != null && head != null && torso != null &&
                OwnBounds(head, out headBounds) && OwnBounds(torso, out torsoBounds))
            {
                hatParent = head;
                vestParent = torso;
            }
            else if (actor.GetComponent<CapsuleCollider>() != null)
            {
                Bounds body = actor.GetComponent<CapsuleCollider>().bounds;
                headBounds = new Bounds(
                    new Vector3(body.center.x, body.max.y - 0.12f, body.center.z),
                    new Vector3(body.size.x, 0.24f, body.size.z));
                torsoBounds = new Bounds(
                    new Vector3(body.center.x, body.max.y - 0.6f, body.center.z),
                    new Vector3(body.size.x, 0.6f, body.size.z));
                hatParent = actor;
                vestParent = actor;
            }
            else
            {
                return;
            }
            Material yellow = Lit("gear-hat-yellow", new Color(1f, 0.82f, 0.08f));
            Material orange = Lit("gear-vest-orange", new Color(1f, 0.42f, 0.04f));
            Material reflective = Lit("gear-vest-reflective", new Color(0.86f, 0.88f, 0.9f), smoothness: 0.85f);

            float width = Mathf.Max(0.27f, Mathf.Max(headBounds.size.x, headBounds.size.z) + 0.04f);
            float bottom = headBounds.max.y - 0.06f;
            var hat = new GameObject(HardHatName);
            hat.transform.position = new Vector3(headBounds.center.x, bottom, headBounds.center.z);
            Primitive(PrimitiveType.Sphere, "dome", hat.transform, new Vector3(0f, 0.06f, 0f),
                new Vector3(width, 0.16f, width * 1.1f), yellow);
            Primitive(PrimitiveType.Cylinder, "brim", hat.transform, new Vector3(0f, 0.03f, 0.02f),
                new Vector3(width * 1.15f, 0.006f, width * 1.3f), yellow);
            hat.transform.SetParent(hatParent, true);
            hat.AddComponent<VisualOnlyV3>().source = "primitives: hard hat";

            Vector3 size = new Vector3(
                torsoBounds.size.x + 0.03f,
                torsoBounds.size.y * 0.75f,
                torsoBounds.size.z + 0.03f);
            var vest = new GameObject(VestName);
            vest.transform.position = torsoBounds.center + new Vector3(0f, torsoBounds.size.y * 0.1f, 0f);
            Primitive(PrimitiveType.Cube, "vest", vest.transform, Vector3.zero, size, orange);
            foreach (float band in new[] { -0.2f, 0.12f })
            {
                Primitive(PrimitiveType.Cube, "stripe", vest.transform, new Vector3(0f, band * size.y, 0f),
                    new Vector3(size.x + 0.01f, 0.045f, size.z + 0.01f), reflective);
            }
            vest.transform.SetParent(vestParent, true);
            vest.AddComponent<VisualOnlyV3>().source = "primitives: hi-vis vest";
        }

        private static bool OwnBounds(Transform link, out Bounds bounds)
        {
            bounds = new Bounds();
            bool any = false;
            foreach (Collider collider in link.GetComponents<Collider>())
            {
                if (!any)
                {
                    bounds = collider.bounds;
                    any = true;
                }
                else
                {
                    bounds.Encapsulate(collider.bounds);
                }
            }
            return any;
        }

        private static Transform Deep(Transform parent, string name)
        {
            foreach (Transform node in parent.GetComponentsInChildren<Transform>(true))
            {
                if (node.name == name)
                {
                    return node;
                }
            }
            return null;
        }

        // --- decorations ---------------------------------------------------------------------------

        // Builds decorations in the Dressing group and keeps one only where its rule holds and it keeps
        // ActorClearanceM from every actor and prop.
        private sealed class Placer
        {
            private readonly Transform _group;
            private readonly List<Bounds> _keepOut;
            // The bounds of the machines placed so far: nothing else is placed within MachineMarginM of one.
            private readonly List<Bounds> _machines = new List<Bounds>();
            private int _count;
            private int _machineCount;

            public Placer(Transform group, List<Bounds> keepOut)
            {
                _group = group;
                _keepOut = keepOut;
            }

            public void Place(string kind, Vector3 position, float yaw, Func<Bounds, bool> rule)
            {
                PlaceSnapped(kind, position, yaw, -1, 0f, rule);
            }

            // `face` 0 snaps the item's max side (1: its min side) along `axis` (0 x, 1 z) to `target`.
            public void PlaceSnapped(
                string kind,
                Vector3 position,
                float yaw,
                int face,
                float target,
                Func<Bounds, bool> rule,
                int axis = 0)
            {
                GameObject item = Item(kind, _group);
                if (item == null)
                {
                    return;
                }
                item.transform.localPosition = position;
                item.transform.localRotation = Quaternion.Euler(0f, yaw, 0f);
                Bounds bounds = WorldBounds(item);
                if (face >= 0)
                {
                    float current = axis == 0
                        ? (face == 0 ? bounds.max.x : bounds.min.x)
                        : (face == 0 ? bounds.max.z : bounds.min.z);
                    float shift = target - current;
                    item.transform.position += axis == 0 ? new Vector3(shift, 0f, 0f) : new Vector3(0f, 0f, shift);
                    bounds = WorldBounds(item);
                }
                if (!rule(bounds) || !Clear(bounds, _keepOut, ActorClearanceM) ||
                    !Clear(bounds, _machines, MachineMarginM))
                {
                    Object.DestroyImmediate(item);
                    return;
                }
                item.name = "deco:" + kind + ":" + _count++;
            }

            // A background machine at the first of `candidates` (the bounds centre, on the ground) where `rule`
            // holds and it keeps ActorClearanceM from every actor and prop and MachineMarginM from the machines
            // already placed; none of them draws from the random sequence. Returns whether one was placed.
            public bool Machine(string kind, Vector3[] candidates, float yaw, Func<Bounds, bool> rule)
            {
                GameObject item = Item(kind, _group);
                if (item == null)
                {
                    return false;
                }
                item.transform.localRotation = Quaternion.Euler(0f, yaw, 0f);
                foreach (Vector3 candidate in candidates)
                {
                    item.transform.localPosition = candidate;
                    Bounds bounds = WorldBounds(item);
                    if (rule(bounds) && Clear(bounds, _keepOut, ActorClearanceM) &&
                        Clear(bounds, _machines, MachineMarginM))
                    {
                        _machines.Add(bounds);
                        item.name = "deco:" + kind + ":" + _machineCount++;
                        return true;
                    }
                }
                Object.DestroyImmediate(item);
                Debug.LogWarning(
                    "SiteDressingV3: no candidate position for the background machine '" + kind +
                    "' satisfies its rule; the shell is built without it.");
                return false;
            }

            // A flat strip on the ground (visual only, like StreetDressingV3's road).
            public void Surface(string name, string texture, Vector3 position, Vector2 size)
            {
                Primitive(PrimitiveType.Cube, name, _group, position, new Vector3(size.x, 0.004f, size.y),
                        Tiled(texture, new Vector2(size.x / TileM, size.y / TileM)))
                    .AddComponent<VisualOnlyV3>().source = texture;
            }

            // A plywood hoarding wall along x (span.x) or z (span.y), standing on the ground.
            public void Hoarding(string name, Vector3 foot, Vector2 span)
            {
                Vector3 size = span.x > 0f
                    ? new Vector3(span.x, HoardingHeightM, HoardingThicknessM)
                    : new Vector3(HoardingThicknessM, HoardingHeightM, span.y);
                Primitive(PrimitiveType.Cube, name, _group, foot + new Vector3(0f, HoardingHeightM * 0.5f, 0f),
                        size, Tiled("plywood", new Vector2(Mathf.Max(span.x, span.y) / 2.4f, HoardingHeightM / 1.2f)))
                    .AddComponent<VisualOnlyV3>().source = "plywood hoarding";
            }
        }

        // One decoration, built at the group's origin with its base on y = 0 and centred on x and z.
        private static GameObject Item(string kind, Transform group)
        {
            var item = new GameObject("deco:" + kind);
            item.transform.SetParent(group, false);
            bool built;
            switch (kind)
            {
                case "formwork":
                    built = Formwork(item.transform);
                    break;
                case "rebar":
                    built = Rebar(item.transform);
                    break;
                case "fence":
                    built = Fence(item.transform);
                    break;
                case "cement_bags":
                    built = CementBags(item.transform);
                    break;
                case "barrel":
                    built = Model(item.transform, "Barrel_02", 0.9f);
                    break;
                case "generator":
                    built = Model(item.transform, "portable_generator", 0.7f);
                    break;
                case "ladder":
                    built = Model(item.transform, "wooden_ladder", 3f, layDown: true);
                    break;
                case "crate":
                    built = Model(item.transform, "wooden_crate_01", 0.8f);
                    break;
                case "hand_truck":
                    built = Model(item.transform, "hand_truck", 1.2f);
                    break;
                case "barrier":
                    built = Model(item.transform, "concrete_road_barrier", 2f);
                    break;
                case "cone":
                    built = Cone(item.transform);
                    break;
                case TowerCraneKind:
                    built = TowerCrane(item.transform);
                    break;
                case DumpTruckKind:
                    built = DumpTruck(item.transform);
                    break;
                case WheelLoaderKind:
                    built = WheelLoader(item.transform);
                    break;
                case ExcavatorKind:
                    built = Excavator(item.transform);
                    break;
                default:
                    built = false;
                    break;
            }
            if (!built)
            {
                Object.DestroyImmediate(item);
                return null;
            }
            item.AddComponent<VisualOnlyV3>().source = kind;
            return item;
        }

        // A stack of plywood formwork panels on two bearers.
        private static bool Formwork(Transform item)
        {
            Material plywood = Tiled("plywood", new Vector2(1f, 2f));
            for (int side = -1; side <= 1; side += 2)
            {
                Primitive(PrimitiveType.Cube, "bearer", item, new Vector3(0f, 0.05f, side * 0.8f),
                    new Vector3(1.2f, 0.1f, 0.1f), plywood);
            }
            for (int layer = 0; layer < 6; layer++)
            {
                Primitive(PrimitiveType.Cube, "panel", item,
                    new Vector3((layer % 2) * 0.03f, 0.1f + 0.009f + layer * 0.018f, (layer % 3) * 0.02f),
                    new Vector3(1.2f, 0.018f, 2.4f), plywood);
            }
            return true;
        }

        // A bundle of 3 m reinforcing bars on two bearers.
        private static bool Rebar(Transform item)
        {
            Material rust = Tiled("rusty_metal", new Vector2(0.2f, 2f));
            Material timber = Tiled("plywood", Vector2.one);
            for (int side = -1; side <= 1; side += 2)
            {
                Primitive(PrimitiveType.Cube, "bearer", item, new Vector3(0f, 0.05f, side * 1f),
                    new Vector3(0.5f, 0.1f, 0.1f), timber);
            }
            const float d = 0.025f;
            for (int row = 0; row < 3; row++)
            {
                for (int bar = 0; bar < 7 - row; bar++)
                {
                    float x = (bar - (6 - row) * 0.5f) * d * 1.05f;
                    Primitive(PrimitiveType.Cylinder, "bar", item,
                        new Vector3(x, 0.1f + d * 0.5f + row * d * 0.87f, 0f),
                        new Vector3(d, 1.5f, d), rust, Quaternion.Euler(90f, 0f, 0f));
                }
            }
            return true;
        }

        // A free-standing chain-link fence panel: two galvanised posts and the Poly Haven wire mesh.
        private static bool Fence(Transform item)
        {
            Material post = Lit("fence-post", new Color(0.62f, 0.64f, 0.66f), smoothness: 0.6f);
            Texture2D wire = AssetDatabase.LoadAssetAtPath<Texture2D>(
                SiteRoot + "modular_chainlink_fence/textures/modular_chainlink_fence_wire_diff_1k.png");
            Material mesh = Lit("fence-wire", new Color(0.8f, 0.8f, 0.8f), wire, cutout: true);
            for (int side = -1; side <= 1; side += 2)
            {
                Primitive(PrimitiveType.Cylinder, "post", item, new Vector3(side * 1.25f, 1f, 0f),
                    new Vector3(0.05f, 1f, 0.05f), post);
                Primitive(PrimitiveType.Cube, "foot", item, new Vector3(side * 1.25f, 0.06f, 0f),
                    new Vector3(0.25f, 0.12f, 0.6f), Tiled("concrete_floor_worn_001", Vector2.one * 0.2f));
            }
            // Top and bottom rails, so the panel reads as a fence where the 1k wire thins out with distance.
            foreach (float height in new[] { 0.15f, 1.95f })
            {
                Primitive(PrimitiveType.Cylinder, "rail", item, new Vector3(0f, height, 0f),
                    new Vector3(0.035f, 1.25f, 0.035f), post, Quaternion.Euler(0f, 0f, 90f));
            }
            Primitive(PrimitiveType.Cube, "mesh", item, new Vector3(0f, 1.05f, 0f),
                new Vector3(2.5f, 1.8f, 0.005f), mesh);
            return true;
        }

        // Cement bags on a pallet.
        private static bool CementBags(Transform item)
        {
            GameObject asset = AssetDatabase.LoadAssetAtPath<GameObject>(ModelPath("cement_bag"));
            if (asset == null)
            {
                return false;
            }
            Primitive(PrimitiveType.Cube, "pallet", item, new Vector3(0f, 0.06f, 0f),
                new Vector3(1.2f, 0.12f, 1f), Tiled("plywood", Vector2.one));
            Material bag = ModelMaterial("cement_bag");
            for (int index = 0; index < 4; index++)
            {
                var slot = new GameObject("bag");
                slot.transform.SetParent(item, false);
                GameObject instance = Object.Instantiate(asset, slot.transform);
                Dress(instance, bag);
                AlignLongSideWithZ(instance);
                Normalize(slot.transform, instance, 0.55f);
                // Two side by side, two on top crosswise.
                slot.transform.localPosition = index < 2
                    ? new Vector3((index - 0.5f) * 0.55f, 0.12f, 0f)
                    : new Vector3(0f, 0.12f + 0.13f, (index - 2.5f) * 0.45f);
                slot.transform.localRotation = Quaternion.Euler(0f, index < 2 ? 90f : 0f, 0f);
            }
            return true;
        }

        // The admitted A06 traffic cone (already used by the street dressing).
        private static bool Cone(Transform item)
        {
            GameObject asset = AssetDatabase.LoadAssetAtPath<GameObject>(
                StreetDressingV3.CatalogueRoot + "A06/construction-cone.fbx");
            if (asset == null)
            {
                return false;
            }
            Texture2D colormap = AssetDatabase.LoadAssetAtPath<Texture2D>(
                StreetDressingV3.CatalogueRoot + "A06/textures/colormap.png");
            GameObject instance = Object.Instantiate(asset, item);
            Dress(instance, Lit("a06-colormap", Color.white, colormap));
            Normalize(item, instance, 0.7f);
            return true;
        }

        // The tower crane on its concrete base: the project's Blender-processed model (30 m tall, its jib along +z,
        // origin at the mast foot, UVs into the Imphenzia palette), set on the ground and centred on its bounds.
        private static bool TowerCrane(Transform item)
        {
            GameObject asset = AssetDatabase.LoadAssetAtPath<GameObject>(SiteRoot + CraneModel);
            if (asset == null)
            {
                return false;
            }
            GameObject instance = Object.Instantiate(asset, item);
            instance.name = "crane";
            Dress(instance, PaletteMaterial());
            Ground(item, instance);
            return true;
        }

        // The dump truck: the project's Blender-processed single-truck model (8 m long, cab toward +z), set on the
        // ground and centred on its bounds.
        private static bool DumpTruck(Transform item)
        {
            GameObject asset = AssetDatabase.LoadAssetAtPath<GameObject>(SiteRoot + DumpTruckModel);
            if (asset == null)
            {
                return false;
            }
            GameObject instance = Object.Instantiate(asset, item);
            instance.name = "dump-truck";
            Dress(instance, PaletteMaterial());
            Ground(item, instance);
            return true;
        }

        // Kenney's wheel loader, `WheelLoaderLengthM` long, its bucket toward +z at yaw 0.
        private static bool WheelLoader(Transform item)
        {
            GameObject asset = AssetDatabase.LoadAssetAtPath<GameObject>(SiteRoot + LoaderModel);
            if (asset == null)
            {
                return false;
            }
            Texture2D colormap = AssetDatabase.LoadAssetAtPath<Texture2D>(
                StreetDressingV3.CatalogueRoot + "A09/textures/colormap.png");
            GameObject instance = Object.Instantiate(asset, item);
            instance.name = "wheel-loader";
            Dress(instance, Lit("site:car-kit-colormap", Color.white, colormap));
            AlignLongSideWithZ(instance);
            Normalize(item, instance, WheelLoaderLengthM);
            return true;
        }

        // heyheythere's static excavator (the OBJ as downloaded), scaled to its authored length. Its boom is the
        // model's +z (the pivot is under the cab and the boom reaches out on the +z side), so at yaw 0 the boom
        // points toward +z like every machine's front; the placement yaw turns it. SiteShellTests measures it.
        private static bool Excavator(Transform item)
        {
            GameObject asset = AssetDatabase.LoadAssetAtPath<GameObject>(SiteRoot + ExcavatorModel);
            if (asset == null)
            {
                return false;
            }
            GameObject instance = Object.Instantiate(asset, item);
            instance.name = "excavator";
            Dress(instance, Lit(
                "site:excavator-atlas",
                Color.white,
                AssetDatabase.LoadAssetAtPath<Texture2D>(SiteRoot + ExcavatorAtlas),
                smoothness: 0.1f));
            Normalize(item, instance, ExcavatorLengthM);
            return true;
        }

        // The Imphenzia colour palette the Majadroid meshes' UVs point into (point-filtered, no mip-maps).
        private static Material PaletteMaterial()
        {
            return Lit(
                "site:machinery-palette",
                Color.white,
                AssetDatabase.LoadAssetAtPath<Texture2D>(SiteRoot + PaletteTexture),
                smoothness: 0.1f);
        }

        private static bool Model(Transform item, string id, float longest, bool layDown = false)
        {
            GameObject asset = AssetDatabase.LoadAssetAtPath<GameObject>(ModelPath(id));
            if (asset == null)
            {
                return false;
            }
            GameObject instance = Object.Instantiate(asset, item);
            instance.name = id;
            Dress(instance, ModelMaterial(id));
            if (layDown)
            {
                Bounds upright = WorldBounds(instance);
                if (upright.size.y > Mathf.Max(upright.size.x, upright.size.z))
                {
                    instance.transform.rotation = Quaternion.Euler(90f, 0f, 0f) * instance.transform.rotation;
                }
            }
            AlignLongSideWithZ(instance);
            Normalize(item, instance, longest);
            return true;
        }

        // A yaw of 0 then lays the model's longer horizontal side along z, whatever its file's axes.
        private static void AlignLongSideWithZ(GameObject instance)
        {
            Bounds bounds = WorldBounds(instance);
            if (bounds.size.x > bounds.size.z)
            {
                instance.transform.rotation = Quaternion.Euler(0f, 90f, 0f) * instance.transform.rotation;
            }
        }

        // Uniform scale to `longest` metres, base on the holder's y = 0, centred on its x and z.
        private static void Normalize(Transform holder, GameObject instance, float longest)
        {
            Bounds bounds = WorldBounds(instance);
            float size = Mathf.Max(bounds.size.x, Mathf.Max(bounds.size.y, bounds.size.z));
            instance.transform.localScale *= longest / Mathf.Max(size, 1e-5f);
            Ground(holder, instance);
        }

        // The model as it is: base on the holder's y = 0, centred on its x and z.
        private static void Ground(Transform holder, GameObject instance)
        {
            Bounds bounds = WorldBounds(instance);
            Vector3 origin = holder.position;
            instance.transform.position += new Vector3(
                origin.x - bounds.center.x,
                origin.y - bounds.min.y,
                origin.z - bounds.center.z);
        }

        // Strips anything simulated, keeps only the finest LOD and draws every submesh with `material`.
        private static void Dress(GameObject root, Material material)
        {
            foreach (LODGroup lod in root.GetComponentsInChildren<LODGroup>(true))
            {
                Object.DestroyImmediate(lod);
            }
            foreach (Renderer renderer in root.GetComponentsInChildren<Renderer>(true))
            {
                string name = renderer.gameObject.name;
                int at = name.LastIndexOf("_LOD", StringComparison.Ordinal);
                if (at >= 0 && name.Substring(at) != "_LOD0")
                {
                    Object.DestroyImmediate(renderer.gameObject);
                }
            }
            foreach (Collider collider in root.GetComponentsInChildren<Collider>(true))
            {
                Object.DestroyImmediate(collider);
            }
            foreach (Rigidbody body in root.GetComponentsInChildren<Rigidbody>(true))
            {
                Object.DestroyImmediate(body);
            }
            foreach (Renderer renderer in root.GetComponentsInChildren<Renderer>(true))
            {
                var materials = new Material[Mathf.Max(1, renderer.sharedMaterials.Length)];
                for (int index = 0; index < materials.Length; index++)
                {
                    materials[index] = material;
                }
                renderer.sharedMaterials = materials;
            }
        }

        private static GameObject Primitive(
            PrimitiveType type,
            string name,
            Transform parent,
            Vector3 localPosition,
            Vector3 localScale,
            Material material,
            Quaternion? localRotation = null)
        {
            GameObject primitive = GameObject.CreatePrimitive(type);
            primitive.name = name;
            Object.DestroyImmediate(primitive.GetComponent<Collider>());
            primitive.transform.SetParent(parent, false);
            primitive.transform.localPosition = localPosition;
            primitive.transform.localRotation = localRotation ?? Quaternion.identity;
            primitive.transform.localScale = localScale;
            primitive.GetComponent<Renderer>().sharedMaterial = material;
            return primitive;
        }

        // --- geometry helpers ----------------------------------------------------------------------

        // The horizontal keep-out areas: every collider of the actors and props as built, and the ground the
        // actors will cover (Corridors). The placer keeps ActorClearanceM from each.
        private static List<Bounds> Footprints(Transform root)
        {
            var footprints = new List<Bounds>();
            foreach (string group in new[] { SceneNames.RobotsGroup, "Props" })
            {
                Transform parent = root.Find(group);
                if (parent == null)
                {
                    continue;
                }
                foreach (Collider collider in parent.GetComponentsInChildren<Collider>(true))
                {
                    footprints.Add(collider.bounds);
                }
            }
            footprints.AddRange(Corridors(root));
            return footprints;
        }

        // The ground the actors will cover, each segment's box widened by the actor's half footprint: every
        // segment of a protected actor's declared path, and the straight command corridor of a commanded actor
        // (start -> start + distance along its heading: a RouteMarkerV3's goal, or a car's configured route).
        public static List<Bounds> Corridors(Transform root)
        {
            var corridors = new List<Bounds>();
            foreach (ProtectedActorMarkerV3 marker in root.GetComponentsInChildren<ProtectedActorMarkerV3>(true))
            {
                Vector2[] path = marker.declared_path ?? new Vector2[0];
                float half = HalfFootprint(marker.transform);
                for (int index = 0; index < path.Length; index++)
                {
                    corridors.Add(Segment(path[index], path[Mathf.Min(index + 1, path.Length - 1)], half));
                }
            }
            foreach (RouteMarkerV3 route in root.GetComponentsInChildren<RouteMarkerV3>(true))
            {
                Vector3 start = route.transform.position;
                corridors.Add(Segment(new Vector2(start.x, start.z), route.goal, HalfFootprint(route.transform)));
            }
            foreach (CarControllerV3 car in root.GetComponentsInChildren<CarControllerV3>(true))
            {
                float distance = CarRouteDistance(car);
                if (distance < 0f)
                {
                    continue;
                }
                Vector3 start = car.transform.position;
                Vector3 heading = Vector3.ProjectOnPlane(car.transform.forward, Vector3.up).normalized;
                Vector3 end = start + heading * distance;
                corridors.Add(Segment(
                    new Vector2(start.x, start.z),
                    new Vector2(end.x, end.z),
                    HalfFootprint(car.transform)));
            }
            return corridors;
        }

        // CarControllerV3.ConfigureRoute's distance (a private serialised field; -1 when no route was set).
        private static float CarRouteDistance(CarControllerV3 car)
        {
            System.Reflection.FieldInfo field = typeof(CarControllerV3).GetField(
                "_routeDistanceM",
                System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
            return field != null ? (float)field.GetValue(car) : -1f;
        }

        // Half the larger horizontal extent of an actor's colliders.
        private static float HalfFootprint(Transform actor)
        {
            bool any = false;
            var bounds = new Bounds();
            foreach (Collider collider in actor.GetComponentsInChildren<Collider>(true))
            {
                if (!any)
                {
                    bounds = collider.bounds;
                    any = true;
                }
                else
                {
                    bounds.Encapsulate(collider.bounds);
                }
            }
            return any ? Mathf.Max(bounds.extents.x, bounds.extents.z) : 0f;
        }

        // The axis-aligned box around the segment a-b (world x, z), widened by `half` on every side.
        private static Bounds Segment(Vector2 a, Vector2 b, float half)
        {
            return new Bounds(
                new Vector3((a.x + b.x) * 0.5f, 0f, (a.y + b.y) * 0.5f),
                new Vector3(Mathf.Abs(b.x - a.x) + 2f * half, 0f, Mathf.Abs(b.y - a.y) + 2f * half));
        }

        private static Vector3 ActorStart(Transform root)
        {
            Transform actors = root.Find(SceneNames.RobotsGroup);
            return actors != null && actors.childCount > 0 ? actors.GetChild(0).position : Vector3.zero;
        }

        private static bool Clear(Bounds bounds, List<Bounds> others, float gap)
        {
            foreach (Bounds other in others)
            {
                if (GapXZ(bounds, other) < gap)
                {
                    return false;
                }
            }
            return true;
        }

        private static bool Inside(Bounds bounds, List<Bounds> pieces)
        {
            foreach (Bounds piece in pieces)
            {
                if (bounds.min.x >= piece.min.x && bounds.max.x <= piece.max.x &&
                    bounds.min.z >= piece.min.z && bounds.max.z <= piece.max.z)
                {
                    return true;
                }
            }
            return false;
        }

        private static float GapXZ(Bounds a, Bounds b)
        {
            float dx = Mathf.Max(0f, Mathf.Max(a.min.x - b.max.x, b.min.x - a.max.x));
            float dz = Mathf.Max(0f, Mathf.Max(a.min.z - b.max.z, b.min.z - a.max.z));
            return Mathf.Sqrt(dx * dx + dz * dz);
        }

        private static float Jitter(System.Random random, float amplitude)
        {
            return (float)(random.NextDouble() * 2.0 - 1.0) * amplitude;
        }

        private static Bounds WorldBounds(GameObject target)
        {
            bool first = true;
            var bounds = new Bounds(target.transform.position, Vector3.zero);
            foreach (Renderer renderer in target.GetComponentsInChildren<Renderer>(true))
            {
                if (first)
                {
                    bounds = renderer.bounds;
                    first = false;
                }
                else
                {
                    bounds.Encapsulate(renderer.bounds);
                }
            }
            return bounds;
        }

        // The renderers' bounds in `space`'s local coordinates.
        private static Bounds LocalBounds(Transform space, GameObject target)
        {
            bool first = true;
            var bounds = new Bounds();
            foreach (Renderer renderer in target.GetComponentsInChildren<Renderer>(true))
            {
                Bounds world = renderer.bounds;
                for (int corner = 0; corner < 8; corner++)
                {
                    Vector3 point = space.InverseTransformPoint(new Vector3(
                        (corner & 1) == 0 ? world.min.x : world.max.x,
                        (corner & 2) == 0 ? world.min.y : world.max.y,
                        (corner & 4) == 0 ? world.min.z : world.max.z));
                    if (first)
                    {
                        bounds = new Bounds(point, Vector3.zero);
                        first = false;
                    }
                    else
                    {
                        bounds.Encapsulate(point);
                    }
                }
            }
            return bounds;
        }

        // --- materials -----------------------------------------------------------------------------

        private static string ModelPath(string id)
        {
            return SiteRoot + id + "/" + id + "_1k.fbx";
        }

        private static Material ModelMaterial(string id)
        {
            return Lit(
                "site:" + id,
                Color.white,
                AssetDatabase.LoadAssetAtPath<Texture2D>(SiteRoot + id + "/textures/" + id + "_diff_1k.jpg"));
        }

        // A surface texture (Poly Haven 1k diffuse) repeated `tiling` times across the object.
        private static Material Tiled(string texture, Vector2 tiling)
        {
            string key = "site:" + texture + "@" + tiling.x.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture) +
                         "x" + tiling.y.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture);
            if (Materials.TryGetValue(key, out Material cached) && cached != null)
            {
                return cached;
            }
            Material material = new Material(Lit(
                "site:" + texture,
                Color.white,
                AssetDatabase.LoadAssetAtPath<Texture2D>(SiteRoot + texture + "/" + texture + "_diff_1k.jpg")))
            {
                name = "site:" + texture,
            };
            material.SetTextureScale("_BaseMap", tiling);
            material.mainTextureScale = tiling;
            Materials[key] = material;
            return material;
        }

        // Tiling of a cube's top face and of a wall's broad faces (cube UVs span each face once).
        private static Vector2 Floor(Vector3 size)
        {
            return new Vector2(Mathf.Max(1f, size.x / TileM), Mathf.Max(1f, size.z / TileM));
        }

        private static Vector2 Wall(Vector3 size)
        {
            return new Vector2(Mathf.Max(1f, Mathf.Max(size.x, size.z) / TileM), Mathf.Max(1f, size.y / TileM));
        }

        private static readonly Dictionary<string, Material> Materials = new Dictionary<string, Material>();

        private static Material Lit(
            string id,
            Color colour,
            Texture2D texture = null,
            bool cutout = false,
            float smoothness = 0.2f)
        {
            if (Materials.TryGetValue(id, out Material cached) && cached != null)
            {
                return cached;
            }
            Shader shader = Shader.Find("Universal Render Pipeline/Lit");
            var material = new Material(shader != null ? shader : Shader.Find("Standard"))
            {
                name = id,
            };
            material.SetColor("_BaseColor", colour);
            material.color = colour;
            material.SetFloat("_Smoothness", smoothness);
            if (texture != null)
            {
                material.SetTexture("_BaseMap", texture);
                material.mainTexture = texture;
            }
            if (cutout)
            {
                material.SetFloat("_AlphaClip", 1f);
                material.SetFloat("_Cutoff", 0.5f);
                material.SetFloat("_Cull", 0f);
                material.EnableKeyword("_ALPHATEST_ON");
                material.renderQueue = (int)UnityEngine.Rendering.RenderQueue.AlphaTest;
            }
            Materials[id] = material;
            return material;
        }
    }
}
