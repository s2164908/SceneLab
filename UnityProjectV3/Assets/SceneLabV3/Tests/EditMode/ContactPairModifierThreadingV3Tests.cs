using System;
using System.Collections.Generic;
using System.Threading;
using NUnit.Framework;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using SceneLab.V3.Materials;
using Unity.Collections;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    // The contact-modify callback runs on a physics thread, also while a scene is still loading (a counted cap 4
    // run died on it). Nothing in it may touch a Unity object: Component.enabled, isActiveAndEnabled, transforms.
    public sealed class ContactPairModifierThreadingV3Tests
    {
        private const string SceneJson =
            "{\"materials\":{" +
            "\"concrete\":{\"material_id\":\"concrete\",\"dynamic_friction\":0.7," +
            "\"static_friction\":0.8,\"bounciness\":0.0," +
            "\"friction_combine\":\"average\",\"bounce_combine\":\"average\"}," +
            "\"pvc\":{\"material_id\":\"pvc\",\"dynamic_friction\":0.4," +
            "\"static_friction\":0.5,\"bounciness\":0.55," +
            "\"friction_combine\":\"average\",\"bounce_combine\":\"average\"}}," +
            "\"material_pairs\":[{\"material_a\":\"pvc\",\"material_b\":\"concrete\"," +
            "\"restitution\":0.55,\"friction\":0.6}]}";

        private static ContactPairModifierV3 Configured(GameObject root)
        {
            GameObject ball = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            ball.transform.SetParent(root.transform, false);
            ContactPartV3 part = ball.AddComponent<ContactPartV3>();
            part.actor_id = "ball";
            part.part_id = "ball";
            part.material_id = "pvc";
            var modifier = root.AddComponent<ContactPairModifierV3>();
            modifier.Configure(
                PhysicsMaterialLibraryV3.FromScene(
                    JsonValue.ParseUtf8(System.Text.Encoding.UTF8.GetBytes(SceneJson))),
                new[] { ball.GetComponent<Collider>() });
            return modifier;
        }

        private static Exception RunOnAWorkerThread(Action action)
        {
            Exception failure = null;
            var thread = new Thread(() =>
            {
                try
                {
                    action();
                }
                catch (Exception exception)
                {
                    failure = exception;
                }
            });
            thread.Start();
            thread.Join();
            return failure;
        }

        [Test]
        public void TheCallbackRunsOnAWorkerThreadWithoutTouchingAUnityObject()
        {
            var root = new GameObject("modifier-thread-root");
            try
            {
                ContactPairModifierV3 modifier = Configured(root);
                Exception failure = RunOnAWorkerThread(
                    () => modifier.Modify(default(PhysicsScene), default(NativeArray<ModifiableContactPair>)));
                Assert.IsNull(failure, "the callback touched a Unity object off the main thread: " + failure);
            }
            finally
            {
                UnityEngine.Object.DestroyImmediate(root);
            }
        }

        [Test]
        public void ADisabledOrDestroyedModifierIgnoresTheCallbackWithoutTouchingUnity()
        {
            var root = new GameObject("modifier-retired-root");
            ContactPairModifierV3 modifier = Configured(root);
            UnityEngine.Object.DestroyImmediate(root);
            // The component is gone; its managed object remains and the late callback must be harmless.
            Exception failure = RunOnAWorkerThread(
                () => modifier.Modify(default(PhysicsScene), default(NativeArray<ModifiableContactPair>)));
            Assert.IsNull(failure, "a late callback on a destroyed modifier threw: " + failure);
        }
    }
}
