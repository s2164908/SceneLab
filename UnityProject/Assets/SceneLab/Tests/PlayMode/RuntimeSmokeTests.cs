using NUnit.Framework;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace SceneLab.PlayModeTests
{
    public sealed class RuntimeSmokeTests
    {
        [Test]
        public void PlayMode_Smoke()
        {
            Assert.AreNotEqual(GraphicsDeviceType.Null, SystemInfo.graphicsDeviceType);
            Assert.IsTrue(
                GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset,
                "The active render pipeline must be URP");
            Assert.AreEqual(ColorSpace.Linear, QualitySettings.activeColorSpace);
            Assert.AreEqual(0.02f, Time.fixedDeltaTime, 0.0001f);
        }
    }
}
