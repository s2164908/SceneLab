// actuator_steps.jsonl: the effort of the Jackal's and the car's actuators, one row per 20 ms frame
// (the maximum absolute value of each channel over the frame's four physics steps), with the declared
// limit of every channel in the header so a verifier can check them without reading the code.
//
//   {"type":"header","schema_version":"stage31-actuator-steps/v1","readback_api":"...","limits":{channel:limit,...}}
//   {"type":"frame","frame":n,"t":<s>,"max_abs":{channel:value,...}}
//
// Units: arm, wheel and steering-angle drives in N m (fingers in N), steering angle in degrees, steering
// rate in degrees per second. Sampled after each Physics.Simulate (ManualStepClock.AfterSimulate), so a
// drive force is the one the solver applied in that very step.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using SceneLab.V3.Step;
using UnityEngine;

namespace SceneLab.V3.Episode
{
    public sealed class ActuatorStepLogV3 : IDisposable
    {
        public const string SchemaVersion = "stage31-actuator-steps/v1";
        public const string ReadbackApi =
            "ArticulationBody.GetDriveForces sliced per body with GetDofStartIndices; " +
            "WheelCollider.motorTorque / brakeTorque / steerAngle as commanded for the step";

        private readonly List<IActuatorSourceV3> _sources;
        private readonly ActuatorSinkV3 _sink = new ActuatorSinkV3();
        private StreamWriter _writer;
        private int _steps;
        private long _frame;

        public ActuatorStepLogV3(string path, IEnumerable<IActuatorSourceV3> sources)
        {
            _sources = new List<IActuatorSourceV3>(sources);
            // One probe sample declares every channel and its limit before the header is written.
            foreach (IActuatorSourceV3 source in _sources)
            {
                source.SampleActuators(_sink);
            }
            _sink.EndStep();
            _sink.ResetMaxima();
            _writer = new StreamWriter(path, false, new UTF8Encoding(false));
            var header = new StringBuilder();
            header.Append("{\"type\":\"header\",\"schema_version\":\"").Append(SchemaVersion)
                .Append("\",\"readback_api\":\"").Append(ReadbackApi).Append("\",\"limits\":{");
            for (int index = 0; index < _sink.Channels.Count; index++)
            {
                string channel = _sink.Channels[index];
                if (index > 0)
                {
                    header.Append(',');
                }
                header.Append('"').Append(channel).Append("\":")
                    .Append(Number(_sink.LimitOf(channel)));
            }
            header.Append("}}");
            _writer.WriteLine(header.ToString());
            _writer.Flush();
        }

        public bool HasChannels => _sink.Channels.Count > 0;

        // Called after every physics step of the episode.
        public void Step(double episodeTime)
        {
            if (_writer == null)
            {
                return;
            }
            foreach (IActuatorSourceV3 source in _sources)
            {
                source.SampleActuators(_sink);
            }
            _sink.EndStep();
            _steps++;
            if (_steps < ManualStepClock.StepsPerFrame)
            {
                return;
            }
            _steps = 0;
            _frame++;
            var row = new StringBuilder();
            row.Append("{\"type\":\"frame\",\"frame\":").Append(_frame.ToString(CultureInfo.InvariantCulture))
                .Append(",\"t\":").Append(episodeTime.ToString("0.####", CultureInfo.InvariantCulture))
                .Append(",\"max_abs\":{");
            for (int index = 0; index < _sink.Channels.Count; index++)
            {
                string channel = _sink.Channels[index];
                if (index > 0)
                {
                    row.Append(',');
                }
                row.Append('"').Append(channel).Append("\":").Append(Number(_sink.MaxAbsOf(channel)));
            }
            row.Append("}}");
            _writer.WriteLine(row.ToString());
            _sink.ResetMaxima();
        }

        public void Dispose()
        {
            _writer?.Dispose();
            _writer = null;
        }

        // Strict JSON: a non-finite value is written as null (the verifier fails closed on it).
        private static string Number(float value)
        {
            return float.IsNaN(value) || float.IsInfinity(value)
                ? "null"
                : value.ToString("0.####", CultureInfo.InvariantCulture);
        }
    }
}
