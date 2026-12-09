// A body that is at rest through the pre-roll and starts the episode already moving (DEC-81, the car's
// rolling start). The episode runner calls it once, at the boundary between the pre-roll and t = 0,
// after the held bodies are released and before the audit and the first task step. What it does is
// a velocity assignment, not a transform write and not a kinematic switch.

namespace SceneLab.V3.Step
{
    public interface IEpisodeReleaseV3
    {
        void OnEpisodeRelease();
    }
}
