// Spike (plan: lane D, 29 Oct): does ArticulationBody.GetJointExternalForces / GetJointForces on a
// free-root articulation give the total external force (or the ground reaction including friction)
// per step? The test records the readings under a scripted horizontal test force of 0, 20, 30 and
// 50 N on the root and on a child link, on slippery and grippy ground, and logs one SPIKE_FORCE
// line per sample. It asserts nothing about the readings: the result is the finding.

using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;

namespace SceneLab.V3.Tests.PlayMode
{
    public sealed class ExternalForceSpikeTests
    {
        private const float StepSeconds = 0.005f;

        private static string Format(List<float> values)
        {
            var text = new StringBuilder("[");
            for (int index = 0; index < values.Count; index++)
            {
                if (index > 0)
                {
                    text.Append(',');
                }
                text.Append(values[index].ToString("0.###", CultureInfo.InvariantCulture));
            }
            return text.Append(']').ToString();
        }

        private static IEnumerable<(string label, float friction, float force, bool onChild)> Cases()
        {
            foreach (float friction in new[] { 0f, 1f })
            {
                foreach (bool onChild in new[] { false, true })
                {
                    foreach (float force in new[] { 0f, 20f, 30f, 50f })
                    {
                        yield return (
                            "mu" + friction.ToString(CultureInfo.InvariantCulture) +
                            (onChild ? "_child" : "_root") +
                            "_F" + force.ToString(CultureInfo.InvariantCulture),
                            friction,
                            force,
                            onChild);
                    }
                }
            }
        }

        [UnityTest]
        public IEnumerator HorizontalTestForceReadings()
        {
            SimulationMode previous = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            try
            {
                foreach ((string label, float friction, float force, bool onChild) in Cases())
                {
                    var root = new GameObject("spike-" + label);
                    try
                    {
                        PhysicsMaterial material = new PhysicsMaterial("spike")
                        {
                            dynamicFriction = friction,
                            staticFriction = friction,
                            frictionCombine = PhysicsMaterialCombine.Minimum,
                            bounciness = 0f,
                        };
                        GameObject ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
                        ground.transform.SetParent(root.transform, false);
                        ground.transform.localPosition = new Vector3(0f, -0.05f, 0f);
                        ground.transform.localScale = new Vector3(40f, 0.1f, 40f);
                        ground.GetComponent<Collider>().sharedMaterial = material;

                        GameObject trunk = GameObject.CreatePrimitive(PrimitiveType.Cube);
                        trunk.transform.SetParent(root.transform, false);
                        trunk.transform.localPosition = new Vector3(0f, 0.15f, 0f);
                        trunk.transform.localScale = new Vector3(0.4f, 0.3f, 0.4f);
                        trunk.GetComponent<Collider>().sharedMaterial = material;
                        ArticulationBody body = trunk.AddComponent<ArticulationBody>();
                        body.mass = 20f;
                        body.immovable = false;
                        body.useGravity = true;

                        GameObject arm = GameObject.CreatePrimitive(PrimitiveType.Cube);
                        arm.transform.SetParent(trunk.transform, false);
                        arm.transform.localPosition = new Vector3(0f, 0.9f, 0f);
                        arm.transform.localScale = new Vector3(0.5f, 1.2f, 0.5f);
                        arm.GetComponent<Collider>().sharedMaterial = material;
                        ArticulationBody link = arm.AddComponent<ArticulationBody>();
                        link.mass = 5f;
                        link.jointType = ArticulationJointType.RevoluteJoint;
                        link.anchorPosition = new Vector3(0f, -0.5f, 0f);
                        link.parentAnchorPosition = new Vector3(0f, 0.5f, 0f);
                        link.twistLock = ArticulationDofLock.LockedMotion;
                        link.swingYLock = ArticulationDofLock.LockedMotion;
                        link.swingZLock = ArticulationDofLock.LockedMotion;
                        link.useGravity = true;

                        Physics.SyncTransforms();
                        var jointForces = new List<float>();
                        var externalForces = new List<float>();
                        var dofStarts = new List<int>();
                        for (int step = 0; step < 200; step++)
                        {
                            Physics.Simulate(StepSeconds);
                        }
                        body.GetDofStartIndices(dofStarts);
                        var sample = new StringBuilder();
                        for (int step = 0; step < 100; step++)
                        {
                            if (force > 0f)
                            {
                                (onChild ? link : body).AddForce(
                                    new Vector3(force, 0f, 0f),
                                    ForceMode.Force);
                            }
                            Physics.Simulate(StepSeconds);
                            if (step == 20 || step == 60 || step == 99)
                            {
                                body.GetJointForces(jointForces);
                                body.GetJointExternalForces(externalForces, StepSeconds);
                                sample.Append(
                                    "SPIKE_FORCE case=" + label +
                                    " step=" + step +
                                    " dof=" + body.dofCount +
                                    " dof_starts=" + string.Join("/", dofStarts) +
                                    " joint_forces=" + Format(jointForces) +
                                    " external_forces=" + Format(externalForces) +
                                    " root_v=" + body.linearVelocity.ToString("0.###") +
                                    "\n");
                            }
                        }
                        Debug.Log(sample.ToString());
                    }
                    finally
                    {
                        Object.DestroyImmediate(root);
                    }
                    yield return null;
                }
            }
            finally
            {
                Physics.simulationMode = previous;
            }
            Assert.Pass("see SPIKE_FORCE lines in the play-mode log");
        }

        // Sanity and variants: does the API return anything at all in Script-mode stepping? A
        // driven revolute child holding against a horizontal force on the child link must show the
        // drive torque in GetJointForces if the call works; readings are taken before and after
        // the step, on the child and on the root, with the root fixed and free.
        [UnityTest]
        public IEnumerator DrivenJointSanityAndVariants()
        {
            SimulationMode previous = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            try
            {
                foreach (bool immovableRoot in new[] { true, false })
                {
                    foreach (float force in new[] { 0f, 20f, 50f })
                    {
                        var world = new GameObject("spike2");
                        try
                        {
                            GameObject ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
                            ground.transform.SetParent(world.transform, false);
                            ground.transform.localPosition = new Vector3(0f, -0.05f, 0f);
                            ground.transform.localScale = new Vector3(40f, 0.1f, 40f);
                            GameObject trunk = GameObject.CreatePrimitive(PrimitiveType.Cube);
                            trunk.transform.SetParent(world.transform, false);
                            trunk.transform.localPosition = new Vector3(0f, 0.15f, 0f);
                            trunk.transform.localScale = new Vector3(0.4f, 0.3f, 0.4f);
                            ArticulationBody body = trunk.AddComponent<ArticulationBody>();
                            body.mass = 20f;
                            body.immovable = immovableRoot;
                            GameObject arm = GameObject.CreatePrimitive(PrimitiveType.Cube);
                            arm.transform.SetParent(trunk.transform, false);
                            arm.transform.localPosition = new Vector3(0f, 0.9f, 0f);
                            arm.transform.localScale = new Vector3(0.1f, 1.2f, 0.1f);
                            ArticulationBody link = arm.AddComponent<ArticulationBody>();
                            link.mass = 5f;
                            link.jointType = ArticulationJointType.RevoluteJoint;
                            link.anchorPosition = new Vector3(0f, -0.5f, 0f);
                            link.parentAnchorPosition = new Vector3(0f, 0.5f, 0f);
                            link.anchorRotation = Quaternion.Euler(0f, 90f, 0f);
                            link.twistLock = ArticulationDofLock.LimitedMotion;
                            ArticulationDrive drive = link.xDrive;
                            drive.stiffness = 5000f;
                            drive.damping = 200f;
                            drive.forceLimit = 1e6f;
                            drive.lowerLimit = -90f;
                            drive.upperLimit = 90f;
                            drive.target = 0f;
                            link.xDrive = drive;
                            Physics.SyncTransforms();
                            for (int step = 0; step < 200; step++)
                            {
                                Physics.Simulate(StepSeconds);
                            }
                            var before = new List<float>();
                            var after = new List<float>();
                            var external = new List<float>();
                            var childForces = new List<float>();
                            var text = new StringBuilder();
                            for (int step = 0; step < 100; step++)
                            {
                                if (force > 0f)
                                {
                                    link.AddForce(new Vector3(force, 0f, 0f), ForceMode.Force);
                                }
                                body.GetJointForces(before);
                                Physics.Simulate(StepSeconds);
                                if (step == 50 || step == 99)
                                {
                                    body.GetJointForces(after);
                                    body.GetJointExternalForces(external, StepSeconds);
                                    link.GetJointForces(childForces);
                                    text.Append(
                                        "SPIKE_FORCE2 immovable=" + immovableRoot +
                                        " F=" + force +
                                        " step=" + step +
                                        " root_forces_before=" + Format(before) +
                                        " root_forces_after=" + Format(after) +
                                        " root_external=" + Format(external) +
                                        " child_forces=" + Format(childForces) +
                                        " child_jointForce=" + link.jointForce[0].ToString("0.###") +
                                        " child_jointPosition=" + link.jointPosition[0].ToString("0.####") +
                                        "\n");
                                }
                            }
                            Debug.Log(text.ToString());
                        }
                        finally
                        {
                            Object.DestroyImmediate(world);
                        }
                        yield return null;
                    }
                }
            }
            finally
            {
                Physics.simulationMode = previous;
            }
            Assert.Pass("see SPIKE_FORCE2 lines in the play-mode log");
        }

        // The readings taken BETWEEN AddForce and Simulate (the external accumulator is consumed by
        // the step), with the free root, and GetDriveForces alongside.
        [UnityTest]
        public IEnumerator ReadBeforeTheStep()
        {
            SimulationMode previous = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            try
            {
                foreach (bool onChild in new[] { false, true })
                {
                    foreach (float force in new[] { 0f, 20f, 30f, 50f })
                    {
                        var world = new GameObject("spike3");
                        try
                        {
                            GameObject ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
                            ground.transform.SetParent(world.transform, false);
                            ground.transform.localPosition = new Vector3(0f, -0.05f, 0f);
                            ground.transform.localScale = new Vector3(40f, 0.1f, 40f);
                            GameObject trunk = GameObject.CreatePrimitive(PrimitiveType.Cube);
                            trunk.transform.SetParent(world.transform, false);
                            trunk.transform.localPosition = new Vector3(0f, 0.15f, 0f);
                            trunk.transform.localScale = new Vector3(0.4f, 0.3f, 0.4f);
                            ArticulationBody body = trunk.AddComponent<ArticulationBody>();
                            body.mass = 20f;
                            body.immovable = false;
                            GameObject arm = GameObject.CreatePrimitive(PrimitiveType.Cube);
                            arm.transform.SetParent(trunk.transform, false);
                            arm.transform.localPosition = new Vector3(0f, 0.9f, 0f);
                            arm.transform.localScale = new Vector3(0.1f, 1.2f, 0.1f);
                            ArticulationBody link = arm.AddComponent<ArticulationBody>();
                            link.mass = 5f;
                            link.jointType = ArticulationJointType.RevoluteJoint;
                            link.anchorPosition = new Vector3(0f, -0.5f, 0f);
                            link.parentAnchorPosition = new Vector3(0f, 0.5f, 0f);
                            link.anchorRotation = Quaternion.Euler(0f, 90f, 0f);
                            link.twistLock = ArticulationDofLock.FreeMotion;
                            Physics.SyncTransforms();
                            for (int step = 0; step < 200; step++)
                            {
                                Physics.Simulate(StepSeconds);
                            }
                            var pending = new List<float>();
                            var pending20 = new List<float>();
                            var drive = new List<float>();
                            var afterExternal = new List<float>();
                            var text = new StringBuilder();
                            for (int step = 0; step < 60; step++)
                            {
                                if (force > 0f)
                                {
                                    (onChild ? link : body).AddForce(
                                        new Vector3(force, 0f, 0f),
                                        ForceMode.Force);
                                }
                                body.GetJointExternalForces(pending, StepSeconds);
                                body.GetJointExternalForces(pending20, 0.02f);
                                body.GetDriveForces(drive);
                                Physics.Simulate(StepSeconds);
                                body.GetJointExternalForces(afterExternal, StepSeconds);
                                if (step == 30)
                                {
                                    text.Append(
                                        "SPIKE_FORCE3 onChild=" + onChild +
                                        " F=" + force +
                                        " pending_dt005=" + Format(pending) +
                                        " pending_dt02=" + Format(pending20) +
                                        " drive=" + Format(drive) +
                                        " after_step=" + Format(afterExternal) +
                                        "\n");
                                }
                            }
                            Debug.Log(text.ToString());
                        }
                        finally
                        {
                            Object.DestroyImmediate(world);
                        }
                        yield return null;
                    }
                }
            }
            finally
            {
                Physics.simulationMode = previous;
            }
            Assert.Pass("see SPIKE_FORCE3 lines in the play-mode log");
        }

        // The confound: the humanoid's declared stabiliser applies an AddTorque on the root at
        // every step. What does the pending-external-force reading show for a root torque alone,
        // for a root force alone, and for both together?
        [UnityTest]
        public IEnumerator RootTorqueConfound()
        {
            SimulationMode previous = Physics.simulationMode;
            Physics.simulationMode = SimulationMode.Script;
            try
            {
                var cases = new (string label, Vector3 torque, Vector3 force)[]
                {
                    ("none", Vector3.zero, Vector3.zero),
                    ("torqueZ20", new Vector3(0f, 0f, 20f), Vector3.zero),
                    ("torqueZ40", new Vector3(0f, 0f, 40f), Vector3.zero),
                    ("torqueZ80", new Vector3(0f, 0f, 80f), Vector3.zero),
                    ("torqueX80", new Vector3(80f, 0f, 0f), Vector3.zero),
                    ("forceX40", Vector3.zero, new Vector3(40f, 0f, 0f)),
                    ("torqueZ40_forceX40", new Vector3(0f, 0f, 40f), new Vector3(40f, 0f, 0f)),
                    ("torqueZ80_forceX40", new Vector3(0f, 0f, 80f), new Vector3(40f, 0f, 0f)),
                };
                foreach ((string label, Vector3 torque, Vector3 force) in cases)
                {
                    var world = new GameObject("spike4");
                    try
                    {
                        GameObject ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
                        ground.transform.SetParent(world.transform, false);
                        ground.transform.localPosition = new Vector3(0f, -0.05f, 0f);
                        ground.transform.localScale = new Vector3(40f, 0.1f, 40f);
                        GameObject trunk = GameObject.CreatePrimitive(PrimitiveType.Cube);
                        trunk.transform.SetParent(world.transform, false);
                        trunk.transform.localPosition = new Vector3(0f, 0.15f, 0f);
                        trunk.transform.localScale = new Vector3(0.4f, 0.3f, 0.4f);
                        ArticulationBody body = trunk.AddComponent<ArticulationBody>();
                        body.mass = 20f;
                        body.immovable = false;
                        GameObject arm = GameObject.CreatePrimitive(PrimitiveType.Cube);
                        arm.transform.SetParent(trunk.transform, false);
                        arm.transform.localPosition = new Vector3(0f, 0.9f, 0f);
                        arm.transform.localScale = new Vector3(0.1f, 1.2f, 0.1f);
                        ArticulationBody link = arm.AddComponent<ArticulationBody>();
                        link.mass = 5f;
                        link.jointType = ArticulationJointType.RevoluteJoint;
                        link.anchorPosition = new Vector3(0f, -0.5f, 0f);
                        link.parentAnchorPosition = new Vector3(0f, 0.5f, 0f);
                        link.anchorRotation = Quaternion.Euler(0f, 90f, 0f);
                        link.twistLock = ArticulationDofLock.FreeMotion;
                        Physics.SyncTransforms();
                        for (int step = 0; step < 200; step++)
                        {
                            Physics.Simulate(StepSeconds);
                        }
                        var pending = new List<float>();
                        string line = "";
                        for (int step = 0; step < 10; step++)
                        {
                            if (torque != Vector3.zero)
                            {
                                body.AddTorque(torque, ForceMode.Force);
                            }
                            if (force != Vector3.zero)
                            {
                                body.AddForce(force, ForceMode.Force);
                            }
                            body.GetJointExternalForces(pending, StepSeconds);
                            if (step == 5)
                            {
                                line = "SPIKE_FORCE4 case=" + label + " pending=" + Format(pending);
                            }
                            Physics.Simulate(StepSeconds);
                        }
                        Debug.Log(line);
                    }
                    finally
                    {
                        Object.DestroyImmediate(world);
                    }
                    yield return null;
                }
            }
            finally
            {
                Physics.simulationMode = previous;
            }
            Assert.Pass("see SPIKE_FORCE4 lines in the play-mode log");
        }
    }
}
