// The template's own physics materials (S3-B29): the floors' and the catalogue's, with the combine modes the template owns.
//
// Contact friction between two colliders is combined by the higher-priority combine mode of the two materials, and the Jackal's wheels use Minimum
// (JackalDrive), so with every template material on Minimum too a wheel's effective friction is the lesser of its own (params.wheel_friction, 0.1 to 1.5)
// and the surface's: a floor of 0.8 caps a wheel_friction of 1.0 at 0.8, a wheel_friction of 0.1 decides on any floor (05 section 9: D10b, mu_eff =
// min(0.1, mu_ground)). The combine mode is never writable (the catalogue's PhysicsMaterialInfo carries only the coefficients). Before this the template's floors
// had no material at all, and Unity's default 0.6 capped every wheel_friction at 0.6. Since DEC-47 (23 Oct) the template's physics settings run improved patch
// friction (ProjectSettings/DynamicsManager.asset), so the combined coefficient is the effective one: under plain patch friction a wheel's four-point contact
// carried about 2.1 to 2.9 times it (artifacts/jackal-traction-r1).

using UnityEngine;

namespace SceneLab.V2.Scene
{
    public static class TemplatePhysics
    {
        /// <summary>
        /// Dynamic and static friction of every floor, wall, curb, ramp and the yard's ground. Design judgment from 05's D10b row (a wheel_friction of 1.0 gives
        /// an effective friction of about 0.8 outdoors); the indoor floors use the same value so that one number decides the Jackal's grip in both families.
        /// Re-checked at burn-in.
        /// </summary>
        public const float FloorFriction = 0.8f;

        public const float FloorBounciness = 0f;

        private static PhysicsMaterial _floor;

        /// <summary>One shared floor material (recreated if the previous one was destroyed with its scene).</summary>
        public static PhysicsMaterial Floor()
        {
            if (_floor == null)
            {
                _floor = Make("template_floor", FloorFriction, FloorFriction, FloorBounciness);
            }
            return _floor;
        }

        /// <summary>A template material: the given coefficients, friction and bounce combined by the minimum.</summary>
        public static PhysicsMaterial Make(string name, float dynamicFriction, float staticFriction, float bounciness)
        {
            return new PhysicsMaterial(name)
            {
                dynamicFriction = dynamicFriction,
                staticFriction = staticFriction,
                bounciness = bounciness,
                frictionCombine = PhysicsMaterialCombine.Minimum,
                bounceCombine = PhysicsMaterialCombine.Minimum,
            };
        }
    }
}
