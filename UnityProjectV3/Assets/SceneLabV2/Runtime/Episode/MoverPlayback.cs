// Plays a mover's keyframes in the episode (S3-B29; 05 §4.2; 03 §8.1 P5).
//
// A scripted_path mover (cart, car, pedestrian) is a kinematic Rigidbody moved with MovePosition and MoveRotation;
// a hinge mover (door or gate leaf) turns its "hinge" child about its local y. Both are frozen at their built pose
// through the pre-roll and start with the robots: Begin is called just before the step that yields the t = 0 row, and
// the step yielding row k (t = k * 0.02 s) puts the mover at its pose for t, so a telemetry or trace sample taken after
// that step sees nominal(t) exactly (KeyframeMath). The time offset is the negated EpisodeInputs.mover_time_offsets_s
// (S3-B35): an offset d moves the schedule d seconds later, so the step yielding row k puts the mover at nominal(t - d),
// and HoldAtStart holds it at that t = 0 pose through the pre-roll (a schedule moved earlier would otherwise jump at t = 0).

using System.Collections.Generic;
using SceneLab.V2.Spec;
using UnityEngine;

namespace SceneLab.V2.Episode
{
    [DisallowMultipleComponent]
    public sealed class MoverPlayback : MonoBehaviour
    {
        public string kind = MotionDto.None;
        public float[] times = new float[0];
        public Vector3[] positions = new Vector3[0];
        public float[] yaws = new float[0];
        public Vector3 basePosition;
        public float baseYawDeg;

        /// <summary>The "hinge" child of a hinged leaf (the object's pivot at the hinge axis), turned by yaw minus the base yaw.</summary>
        public Transform hinge;

        public float timeOffsetS;
        public bool running;

        private Rigidbody _body;
        private int _steps;
        private List<KeyframeDto> _frames;

        public double TimeS => (_steps - 1) * (double)Time.fixedDeltaTime + timeOffsetS;

        public void Begin()
        {
            BuildFrames();
            _steps = 0;
            running = true;
        }

        /// <summary>
        /// Puts the mover at its pose for the episode's t = 0, the keyframes' pose at timeOffsetS, before the pre-roll: with an offset
        /// that moves the schedule earlier the mover is already under way at t = 0 and would otherwise jump there in one step.
        /// </summary>
        public void HoldAtStart()
        {
            BuildFrames();
            var pose = KeyframeMath.At(kind, _frames, basePosition.x, basePosition.y, basePosition.z, baseYawDeg, timeOffsetS);
            if (kind == MotionDto.ScriptedPath)
            {
                var rotation = Quaternion.Euler(0f, (float)pose.YawDeg, 0f);
                var position = new Vector3((float)pose.X, (float)pose.Y, (float)pose.Z);
                transform.SetPositionAndRotation(position, rotation);
                if (_body != null)
                {
                    _body.position = position;
                    _body.rotation = rotation;
                }
            }
            else if (kind == MotionDto.Hinge && hinge != null)
            {
                hinge.localRotation = Quaternion.Euler(0f, (float)(pose.YawDeg - baseYawDeg), 0f);
            }
        }

        private void BuildFrames()
        {
            _body = GetComponent<Rigidbody>();
            _frames = new List<KeyframeDto>(times.Length);
            for (int i = 0; i < times.Length; i++)
            {
                _frames.Add(new KeyframeDto
                {
                    t_s = times[i],
                    yaw_deg = yaws[i],
                    position = kind == MotionDto.ScriptedPath
                        ? new Vec3Dto { x = positions[i].x, y = positions[i].y, z = positions[i].z }
                        : null,
                });
            }
        }

        private void FixedUpdate()
        {
            if (!running)
            {
                return;
            }
            _steps++;
            var pose = KeyframeMath.At(kind, _frames, basePosition.x, basePosition.y, basePosition.z, baseYawDeg, TimeS);
            if (kind == MotionDto.ScriptedPath)
            {
                var rotation = Quaternion.Euler(0f, (float)pose.YawDeg, 0f);
                var position = new Vector3((float)pose.X, (float)pose.Y, (float)pose.Z);
                if (_body != null)
                {
                    _body.MovePosition(position);
                    _body.MoveRotation(rotation);
                }
                else
                {
                    transform.SetPositionAndRotation(position, rotation);
                }
            }
            else if (kind == MotionDto.Hinge && hinge != null)
            {
                hinge.localRotation = Quaternion.Euler(0f, (float)(pose.YawDeg - baseYawDeg), 0f);
            }
        }
    }
}
