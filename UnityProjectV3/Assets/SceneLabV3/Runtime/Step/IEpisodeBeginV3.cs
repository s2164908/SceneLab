// A controller that stores where its actors started (a start pose, a route origin, a dry-distance
// origin) re-reads it here. The episode runner applies the seeded perturbation to the built scene and
// then calls OnEpisodeBegin on every implementer, before the pre-roll, so nothing keeps a pose from
// before the jitter.

namespace SceneLab.V3.Step
{
    public interface IEpisodeBeginV3
    {
        void OnEpisodeBegin();
    }
}
