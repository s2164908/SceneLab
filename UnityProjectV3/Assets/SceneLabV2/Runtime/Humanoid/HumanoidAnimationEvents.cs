// The animation events a packaged humanoid clip carries (Unity Starter Assets: OnFootstep on the walk and run clips, OnLand on the landing ones) need a receiver on the Animator's object: Unity logs an unreceived
// event as an error, and a PlayMode test fails on any error message. The episode has no use for the events (no sound, no footprints), so the receiver only counts them; an event with any other name is still an error.

using UnityEngine;

namespace SceneLab.V2.Humanoid
{
    public sealed class HumanoidAnimationEvents : MonoBehaviour
    {
        public int Footsteps;
        public int Lands;

        public void OnFootstep(AnimationEvent animationEvent) { Footsteps++; }

        public void OnLand(AnimationEvent animationEvent) { Lands++; }
    }
}
