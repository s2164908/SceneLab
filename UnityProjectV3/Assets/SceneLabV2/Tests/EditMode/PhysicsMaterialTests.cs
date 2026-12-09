// EditMode tests of the physics materials, material variants and robot parameters the builder applies (S3-B29).
//
// Spec-agnostic: each test runs on whatever spec and catalogue the job supplies and asserts the rule (the template's floor material on every floor, wall,
// ramp and ground; the catalogue's material of each object on its colliders; each variant's colour on the object; the spec's wheel friction on the Jackal's
// wheels; the spec's base offset on the humanoid), never a value of a fixture.

using NUnit.Framework;
using SceneLab.V2.Editor.Build;
using SceneLab.V2.Humanoid;
using SceneLab.V2.Jackal;
using SceneLab.V2.Json;
using SceneLab.V2.Scene;
using SceneLab.V2.Spec;
using UnityEngine;

namespace SceneLab.V2.EditModeTests
{
    public sealed class PhysicsMaterialTests
    {
        private const float Tolerance = 1e-4f;

        [TearDown]
        public void RemoveRoots()
        {
            foreach (var candidate in Object.FindObjectsByType<GameObject>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (candidate != null && candidate.transform.parent == null && candidate.name == SceneNames.Root)
                {
                    Object.DestroyImmediate(candidate);
                }
            }
        }

        private static SceneBuildResult Build(SceneSpecV2Dto spec, out SceneBuildOptions options)
        {
            options = TestSpec.Options();
            return SceneBuilderV2.Construct(spec, options);
        }

        private static void AssertMaterial(Collider collider, float dynamicFriction, float staticFriction, float bounciness, string what)
        {
            var material = collider.sharedMaterial;
            Assert.IsNotNull(material, $"{what}: no physics material");
            Assert.AreEqual(dynamicFriction, material.dynamicFriction, Tolerance, $"{what}: dynamic friction");
            Assert.AreEqual(staticFriction, material.staticFriction, Tolerance, $"{what}: static friction");
            Assert.AreEqual(bounciness, material.bounciness, Tolerance, $"{what}: bounciness");
            Assert.AreEqual(PhysicsMaterialCombine.Minimum, material.frictionCombine, $"{what}: friction combine (the template's, so a wheel's friction is the lesser)");
            Assert.AreEqual(PhysicsMaterialCombine.Minimum, material.bounceCombine, $"{what}: bounce combine");
        }

        [Test]
        public void FloorsWallsRampsAndGround_CarryTheTemplateFloorMaterial()
        {
            var spec = TestSpec.Load();
            var build = Build(spec, out _);
            int checkedColliders = 0;
            foreach (var entry in build.Entities)
            {
                var entity = entry.Value.GetComponent<SceneEntity>();
                if (entity == null || entity.collection != "shell")
                {
                    continue;
                }
                foreach (var collider in entry.Value.GetComponentsInChildren<Collider>(true))
                {
                    AssertMaterial(collider, TemplatePhysics.FloorFriction, TemplatePhysics.FloorFriction, TemplatePhysics.FloorBounciness, entry.Key);
                    checkedColliders++;
                }
            }
            foreach (var floor in build.Root.transform.Find(SceneNames.ShellGroup).GetComponentsInChildren<MeshCollider>(true))
            {
                AssertMaterial(floor, TemplatePhysics.FloorFriction, TemplatePhysics.FloorFriction, TemplatePhysics.FloorBounciness, floor.name);
                checkedColliders++;
            }
            foreach (var wall in build.Root.transform.Find(SceneNames.ShellGroup).GetComponentsInChildren<BoxCollider>(true))
            {
                AssertMaterial(wall, TemplatePhysics.FloorFriction, TemplatePhysics.FloorFriction, TemplatePhysics.FloorBounciness, wall.name);
                checkedColliders++;
            }
            Assert.Greater(checkedColliders, 0, "the shell has no collider");
        }

        [Test]
        public void ObjectColliders_CarryTheirCataloguePhysicsMaterial()
        {
            var spec = TestSpec.Load();
            var build = Build(spec, out var options);
            if (options.Catalogue == null)
            {
                Assert.Pass("the job supplied no catalogue");
            }
            foreach (var entry in spec.objects)
            {
                var info = options.Catalogue.physics_materials[entry.Value.physics.material];
                var go = build.Entities["/objects/" + JsonValue.EscapePointer(entry.Key)];
                var colliders = go.GetComponentsInChildren<Collider>(true);
                Assert.Greater(colliders.Length, 0, entry.Key);
                foreach (var collider in colliders)
                {
                    AssertMaterial(collider, (float)info.dynamic_friction, (float)info.static_friction, (float)info.bounciness, entry.Key);
                }
            }
            foreach (var member in MotifExpansion.ExpandAll(spec, options.Catalogue))
            {
                var info = options.Catalogue.physics_materials[options.Catalogue.assets[member.AssetId].default_physics.material];
                var go = build.Entities[SceneBuilderV2.MemberPointer(member)];
                foreach (var collider in go.GetComponentsInChildren<Collider>(true))
                {
                    AssertMaterial(collider, (float)info.dynamic_friction, (float)info.static_friction, (float)info.bounciness, member.Id);
                }
            }
        }

        [Test]
        public void MaterialVariants_PaintTheObject_InTheTemplatesColourOfTheVariant()
        {
            var spec = TestSpec.Load();
            var build = Build(spec, out _);
            int painted = 0;
            foreach (var entry in spec.objects)
            {
                string variant = entry.Value.render.material_variant;
                if (variant == CatalogueModels.DefaultVariant || !CatalogueModels.VariantColours.TryGetValue(variant, out var colour))
                {
                    continue; // the model's own look, or a variant the template has no colour for (the builder warns)
                }
                var go = build.Entities["/objects/" + JsonValue.EscapePointer(entry.Key)];
                foreach (var renderer in go.GetComponentsInChildren<MeshRenderer>(true))
                {
                    foreach (var material in renderer.sharedMaterials)
                    {
                        Assert.IsNotNull(material, entry.Key);
                        var actual = material.GetColor("_BaseColor");
                        Assert.AreEqual(colour.r, actual.r, Tolerance, $"{entry.Key} ({variant}) red");
                        Assert.AreEqual(colour.g, actual.g, Tolerance, $"{entry.Key} ({variant}) green");
                        Assert.AreEqual(colour.b, actual.b, Tolerance, $"{entry.Key} ({variant}) blue");
                        painted++;
                    }
                }
            }
            if (painted == 0)
            {
                Assert.Pass("no object of the spec has a variant with a colour of its own");
            }
        }

        /// <summary>
        /// DEC-47 (23 Oct): the template runs PhysX with improved patch friction, so a contact's friction stays within the bound of its combined coefficient.
        /// Under plain patch friction a Jackal wheel's four-point contact carried about 2.1 to 2.9 times it (artifacts/jackal-traction-r1), so wheel friction 0.1
        /// climbed a 10 degree ramp. The setting is ProjectSettings/DynamicsManager.asset's m_ImprovedPatchFriction; this fails if it reverts.
        /// </summary>
        [Test]
        public void Template_RunsImprovedPatchFriction_DEC47()
        {
            Assert.IsTrue(Physics.improvedPatchFriction,
                "the template's physics settings must keep improved patch friction on (DEC-47; ProjectSettings/DynamicsManager.asset m_ImprovedPatchFriction: 1)");
        }

        [Test]
        public void JackalWheels_CarryTheSpecsWheelFriction()
        {
            var spec = TestSpec.Load();
            var build = Build(spec, out _);
            foreach (var entry in spec.robots)
            {
                if (entry.Value.prefab_id != RobotSpecDto.Jackal)
                {
                    continue;
                }
                var holder = build.Entities["/robots/" + JsonValue.EscapePointer(entry.Key)];
                var drive = holder.GetComponentInChildren<JackalDrive>(true);
                if (drive == null)
                {
                    continue; // the baked prefab is not in this template
                }
                float expected = (float)(entry.Value.@params.wheel_friction ?? 1.0);
                Assert.AreEqual(expected, drive.wheelFriction, Tolerance, entry.Key);
                int wheelColliders = 0;
                foreach (var wheel in drive.wheels)
                {
                    foreach (var collider in wheel.GetComponentsInChildren<Collider>(true))
                    {
                        AssertMaterial(collider, expected, expected, 0f, entry.Key + " wheel");
                        wheelColliders++;
                    }
                }
                Assert.Greater(wheelColliders, 0, entry.Key);
            }
        }

        [Test]
        public void HumanoidBaseOffset_IsTheSpecsAndMovesTheBodyNotTheHolder()
        {
            var spec = TestSpec.Load();
            var build = Build(spec, out _);
            foreach (var entry in spec.robots)
            {
                if (entry.Value.prefab_id != RobotSpecDto.Humanoid)
                {
                    continue;
                }
                var holder = build.Entities["/robots/" + JsonValue.EscapePointer(entry.Key)];
                var rig = holder.GetComponent<HumanoidRig>();
                Assert.IsNotNull(rig, entry.Key);
                float offset = (float)(entry.Value.@params.base_offset_m ?? 0.0);
                Assert.AreEqual(offset, rig.model.localPosition.y, Tolerance, $"{entry.Key}: the model's height above its holder");
                Assert.AreEqual(0.5f * HumanoidBody.Height + offset, holder.GetComponent<CharacterController>().center.y, Tolerance, $"{entry.Key}: the controller's centre");
                Assert.AreEqual(entry.Value.spawn.position.y, holder.transform.position.y, Tolerance, $"{entry.Key}: the holder stays on its spawn");
            }
        }
    }
}
