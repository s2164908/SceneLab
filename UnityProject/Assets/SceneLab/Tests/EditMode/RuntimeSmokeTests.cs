using NUnit.Framework;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace SceneLab.EditModeTests
{
    public sealed class RuntimeSmokeTests
    {
        [Test]
        public void EditMode_Smoke()
        {
            StringAssert.StartsWith("6000.3", Application.unityVersion);
            Assert.IsTrue(
                GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset,
                "The active render pipeline must be URP");
            Assert.IsNotNull(
                Shader.Find("Universal Render Pipeline/Lit"),
                "The URP Lit shader must resolve in the pinned template");
            Assert.AreEqual(ColorSpace.Linear, QualitySettings.activeColorSpace);
        }
    }
}
