using System.Text;
using NUnit.Framework;
using SceneLab.V3.Editor.Build;
using SceneLab.V3.Safety;
using SceneLab.V3.Spec;
using SceneLab.V3.Vehicle;
using UnityEngine;

namespace SceneLab.V3.Tests.EditMode
{
    public sealed class SafetyEnvelopeLogV3Tests
    {
        [Test]
        public void TheCarIsJudgedAndLoggedWithTheFrozenCarEnvelope()
        {
            SceneBuildResultV3 result = SceneBuilderV3.Construct(
                SceneSpecV3Dto.ParseUtf8(
                    new UTF8Encoding(false).GetBytes(StreetDressingV3Tests.PedestrianScene(-4f, 4f))),
                null);
            try
            {
                SafetyStepControllerV3 controller =
                    result.Root.GetComponent<SafetyStepControllerV3>();
                Assert.IsNotNull(controller);
                // config/stage31_vehicle_envelope.json: t_lat 0.03 s, a_cal 6.182 m/s2.
                Assert.AreEqual(0.03f, controller.latencyS, 1e-6f);
                Assert.AreEqual(6.182f, controller.calibratedDecelMps2, 1e-6f);
                StringAssert.Contains("CarControllerV3", controller.envelopeSource);
            }
            finally
            {
                Object.DestroyImmediate(result.Root);
            }
        }
    }
}
