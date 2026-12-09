// SceneLab bounded extension API (engine-agnostic).
//
// Generated extensions compile against THIS FILE ONLY (plus System, System.Collections.Generic,
// System.Linq and System.Math). They never see UnityEngine or UnityEditor types: the Unity-side
// ExtensionHost adapts real scene objects to the handles below and clamps every value, so an
// extension can adjust the scene only through this narrow, validated surface.
//
// The Roslyn validator (tools/ExtensionValidator) compiles extension source against this file, so
// the file must stay free of any UnityEngine reference.
using System;
using System.Collections.Generic;

namespace SceneLab.Extensions
{
    /// <summary>Linear RGB colour; the host clamps each channel to [0, 1].</summary>
    public struct Rgb
    {
        public float R;
        public float G;
        public float B;

        public Rgb(float r, float g, float b)
        {
            R = r;
            G = g;
            B = b;
        }
    }

    /// <summary>A named light in the scene (e.g. "Headlight", "EntryProxyLight", "Sun").</summary>
    public interface ILightHandle
    {
        string Name { get; }

        /// <summary>Host clamps to [0, 5000] in unity_urp_light units.</summary>
        float Intensity { get; set; }

        Rgb Color { get; set; }

        /// <summary>Host clamps each angle to [-360, 360].</summary>
        void SetEulerAngles(float pitchDeg, float yawDeg, float rollDeg);
    }

    /// <summary>A material from the owned catalogue.</summary>
    public interface IMaterialHandle
    {
        string Name { get; }

        Rgb BaseColor { get; set; }

        /// <summary>Host clamps to [0, 50].</summary>
        float EmissionIntensity { get; set; }
    }

    /// <summary>A movable scene object (owned yard assets only; never the pipe or the robot).</summary>
    public interface IObjectHandle
    {
        string Name { get; }

        /// <summary>Host clamps each coordinate to [-100, 100].</summary>
        void SetPosition(float x, float y, float z);

        void SetEulerAngles(float pitchDeg, float yawDeg, float rollDeg);

        /// <summary>Host clamps each component to [0.01, 100].</summary>
        void SetScale(float x, float y, float z);
    }

    public sealed class ExtensionContext
    {
        public ExtensionContext(
            IReadOnlyDictionary<string, ILightHandle> lights,
            IReadOnlyDictionary<string, IMaterialHandle> materials,
            IReadOnlyDictionary<string, IObjectHandle> objects,
            int seed)
        {
            Lights = lights ?? throw new ArgumentNullException(nameof(lights));
            Materials = materials ?? throw new ArgumentNullException(nameof(materials));
            Objects = objects ?? throw new ArgumentNullException(nameof(objects));
            Seed = seed;
        }

        public IReadOnlyDictionary<string, ILightHandle> Lights { get; }

        public IReadOnlyDictionary<string, IMaterialHandle> Materials { get; }

        public IReadOnlyDictionary<string, IObjectHandle> Objects { get; }

        /// <summary>Deterministic scene seed (SceneSpec.seed); extensions must not use any other randomness.</summary>
        public int Seed { get; }
    }

    public sealed class ExtensionResult
    {
        private ExtensionResult(bool ok, string message)
        {
            Ok = ok;
            Message = message ?? string.Empty;
        }

        public bool Ok { get; }

        public string Message { get; }

        public static ExtensionResult Success(string message = null)
        {
            return new ExtensionResult(true, message);
        }

        public static ExtensionResult Failure(string message)
        {
            return new ExtensionResult(false, message);
        }
    }

    /// <summary>
    /// The single hook a generated extension implements. The class must be named
    /// <c>GeneratedExtension</c> (ExtensionRef.entry_type) and expose a public parameterless constructor.
    /// </summary>
    public interface ISceneExtension
    {
        ExtensionResult Apply(ExtensionContext context);
    }
}
