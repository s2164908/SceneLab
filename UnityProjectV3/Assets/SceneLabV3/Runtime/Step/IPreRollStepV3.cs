// A body that cannot rest passively (the physical humanoid has no ankle spring and no hip abductor)
// must keep its own balance during the pre-roll, or it has fallen before t = 0. It implements this
// and the episode runner steps it in the pre-roll like a controller, with no task command: a pure
// stand. Task controllers still do not run before t = 0.

using System.Collections.Generic;

namespace SceneLab.V3.Step
{
    public interface IPreRollStepV3
    {
        void StepPreRoll(float deltaSeconds);
    }

    public sealed class PreRollAdapterV3 : IManualStepV3
    {
        private readonly IPreRollStepV3 _target;

        public PreRollAdapterV3(IPreRollStepV3 target)
        {
            _target = target;
        }

        public void StepPhysics(float deltaSeconds)
        {
            _target.StepPreRoll(deltaSeconds);
        }

        public static List<IManualStepV3> For(IEnumerable<IManualStepV3> controllers)
        {
            var list = new List<IManualStepV3>();
            foreach (IManualStepV3 controller in controllers)
            {
                if (controller is IPreRollStepV3 preRoll)
                {
                    list.Add(new PreRollAdapterV3(preRoll));
                }
            }
            return list;
        }
    }
}
