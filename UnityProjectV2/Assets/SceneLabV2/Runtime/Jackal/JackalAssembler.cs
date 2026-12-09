// Puts a Jackal together from its baked prefab (S3-B25): the one place that knows how, used by the builder (P5) and by
// the PlayMode tests, so a test drives exactly the robot a job builds.

using System.Collections.Generic;
using UnityEngine;

namespace SceneLab.V2.Jackal
{
    public static class JackalAssembler
    {
        public sealed class Options
        {
            public float WheelFriction = 1.0f;
            public float MaxSpeedMS = 0.8f;
            public float PayloadMassKg;
            public float PayloadComHeightM;
            public int AgentTypeId;
            public int RobotLayer = -1;
            public List<Vector3> Route = new List<Vector3>();
        }

        /// <summary>
        /// Instantiates the baked <paramref name="prefab"/> under <paramref name="holder"/> (already at the robot's spawn pose),
        /// turned so the chassis faces the holder's +z and standing on its wheels, and adds the drive and the follower. It is
        /// created at its final pose, never moved afterwards: an ArticulationBody root does not follow a later transform change.
        /// The importer's orientation is not assumed: the wheels say which way the chassis faces.
        /// </summary>
        public static JackalDriver Assemble(GameObject holder, GameObject prefab, Options options)
        {
            Vector3 front = Vector3.zero;
            Vector3 rear = Vector3.zero;
            int fronts = 0;
            int rears = 0;
            foreach (var body in prefab.GetComponentsInChildren<ArticulationBody>(true))
            {
                int index = System.Array.IndexOf(JackalBody.WheelLinks, body.name);
                if (index < 0)
                {
                    continue;
                }
                // wheels 0 and 1 are the front ones; the prefab asset's transforms are in its own frame (root at the origin)
                if (index < 2)
                {
                    front += prefab.transform.InverseTransformPoint(body.transform.position);
                    fronts++;
                }
                else
                {
                    rear += prefab.transform.InverseTransformPoint(body.transform.position);
                    rears++;
                }
            }
            if (fronts != 2 || rears != 2)
            {
                throw new System.InvalidOperationException("the Jackal prefab lacks a wheel link");
            }
            Vector3 facing = front / fronts - rear / rears;
            facing.y = 0f;
            Quaternion turn = Quaternion.FromToRotation(facing.normalized, Vector3.forward);
            Vector3 position = holder.transform.position + holder.transform.up * JackalBody.RootHeightM;
            var instance = Object.Instantiate(prefab, position, holder.transform.rotation * turn, holder.transform);
            instance.name = JackalBody.PrefabId;
            if (options.RobotLayer >= 0)
            {
                foreach (var t in holder.GetComponentsInChildren<Transform>(true))
                {
                    t.gameObject.layer = options.RobotLayer;
                }
            }
            var drive = holder.AddComponent<JackalDrive>();
            drive.Bind(instance.transform);
            drive.wheelFriction = options.WheelFriction;
            var driver = holder.AddComponent<JackalDriver>();
            driver.maxSpeed = options.MaxSpeedMS;
            driver.route.AddRange(options.Route);
            driver.agentTypeId = options.AgentTypeId;
            driver.Configure();
            drive.ApplyPayload(options.PayloadMassKg, options.PayloadComHeightM);
            return driver;
        }
    }
}
