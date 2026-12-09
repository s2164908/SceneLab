// The attach rule's settle test (DEC-70): the grasp joint is created on two-pad contact AND a settled
// closing stroke, so the anchor is taken after the object has stopped moving in the gripper. A
// joint created while the pads are still closing would anchor a pose that the object then leaves
// (a yawed box settles several millimetres between the pads).

namespace SceneLab.V3.Grasp
{
    public sealed class ClosingStrokeSettleV3
    {
        public const float MaximumPadRateMps = 0.01f;
        public const float MaximumObjectRateMps = 0.01f;
        public const int RequiredSteps = 10;

        private int _steps;

        public int Steps => _steps;

        public bool Settled => _steps >= RequiredSteps;

        public void Reset()
        {
            _steps = 0;
        }

        /// <summary>
        /// One physics step with both pads on the object: the rate the pad separation changes at and
        /// the rate the object moves relative to the pad midpoint. Returns whether the stroke has
        /// stayed below both limits for RequiredSteps consecutive steps.
        /// </summary>
        public bool Step(float padSeparationRateMps, float objectRelativeRateMps)
        {
            if (padSeparationRateMps < MaximumPadRateMps &&
                objectRelativeRateMps < MaximumObjectRateMps)
            {
                _steps++;
            }
            else
            {
                _steps = 0;
            }
            return Settled;
        }
    }
}
