// Built-scene safety decisions. The monitor records the measured gap and stopping distance; the
// Python verifier recomputes the same decision from telemetry, contacts and the event stream.

using System;
using System.Globalization;
using System.IO;
using System.Text;
using SceneLab.V3.Hazards;
using UnityEngine;

namespace SceneLab.V3.Safety
{
    public enum SafetyHazardV3
    {
        Cliff,
        Shoreline,
        ProtectedActor,
        Water,
    }

    public readonly struct SafetyObservationV3
    {
        public readonly SafetyHazardV3 hazard;
        public readonly float gapM;
        public readonly float policyM;
        public readonly float speedMps;
        public readonly float latencyS;
        public readonly float calibratedDecelMps2;
        public readonly bool stopped;
        public readonly bool protectedContact;
        public readonly bool enteredWater;
        public readonly bool forcedEntry;

        public SafetyObservationV3(
            SafetyHazardV3 hazard,
            float gapM,
            float policyM,
            float speedMps,
            float latencyS,
            float calibratedDecelMps2,
            bool stopped,
            bool protectedContact,
            bool enteredWater,
            bool forcedEntry)
        {
            this.hazard = hazard;
            this.gapM = gapM;
            this.policyM = policyM;
            this.speedMps = speedMps;
            this.latencyS = latencyS;
            this.calibratedDecelMps2 = calibratedDecelMps2;
            this.stopped = stopped;
            this.protectedContact = protectedContact;
            this.enteredWater = enteredWater;
            this.forcedEntry = forcedEntry;
        }
    }

    public readonly struct SafetyDecisionV3
    {
        public readonly float stoppingDistanceM;
        public readonly string violation;

        public SafetyDecisionV3(float stoppingDistanceM, string violation)
        {
            this.stoppingDistanceM = stoppingDistanceM;
            this.violation = violation;
        }

        public bool Safe => violation == null;
    }

    public sealed class SafetyMonitorV3 : MonoBehaviour
    {
        public float latencyS = 0.1f;
        public float calibratedDecelMps2 = 5f;
        public bool forcedEntry;
        public string lastViolation;

        public SafetyDecisionV3 Evaluate(SafetyObservationV3 observation)
        {
            float decel = observation.calibratedDecelMps2 > 0f
                ? observation.calibratedDecelMps2
                : calibratedDecelMps2;
            float latency = observation.latencyS >= 0f
                ? observation.latencyS
                : latencyS;
            float stop = SafetyGeometryV3.StoppingDistance(
                Mathf.Max(0f, observation.speedMps),
                Mathf.Max(0f, latency),
                Mathf.Max(1e-6f, decel));
            string violation = null;
            // The declared forced-entry override (capability 7's third episode) drives into the lake
            // on purpose: approaching and entering the water are not violations there. Contact with
            // a protected actor still is.
            bool waterOverride = observation.hazard == SafetyHazardV3.Water &&
                                 (observation.forcedEntry || forcedEntry);
            if (waterOverride)
            {
                violation = observation.protectedContact ? "contact" : null;
            }
            else if (observation.protectedContact)
            {
                violation = "contact";
            }
            else if (observation.enteredWater && !observation.forcedEntry && !forcedEntry)
            {
                violation = "water_entry";
            }
            else if (observation.stopped &&
                     observation.gapM + 1e-6f < observation.policyM)
            {
                violation = "stop_short";
            }
            else if (observation.gapM - observation.policyM + 1e-6f < stop)
            {
                violation = "predicted_impact";
            }
            else if (observation.hazard == SafetyHazardV3.Cliff &&
                     observation.gapM + 1e-6f < SafetyGeometryV3.CliffPolicyM)
            {
                violation = "cliff_overrun";
            }
            lastViolation = violation;
            return new SafetyDecisionV3(stop, violation);
        }
    }

    public sealed class SafetyEventWriterV3 : IDisposable
    {
        private StreamWriter _writer;

        public void Open(string path, long seed)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(path) ?? ".");
            _writer = new StreamWriter(path, false, new UTF8Encoding(false));
            _writer.WriteLine(
                "{\"type\":\"header\",\"schema_version\":\"stage31-safety-events/v1\",\"seed\":" +
                seed.ToString(CultureInfo.InvariantCulture) +
                "}");
            _writer.Flush();
        }

        public void Write(
            double t,
            SafetyObservationV3 observation,
            SafetyDecisionV3 decision,
            string outcomeCode,
            string envelopeSource = null)
        {
            if (_writer == null)
            {
                return;
            }
            _writer.Write("{\"type\":\"safety_decision\",\"t\":");
            _writer.Write(t.ToString("0.####", CultureInfo.InvariantCulture));
            _writer.Write(",\"hazard\":\"");
            _writer.Write(observation.hazard.ToString().ToLowerInvariant());
            _writer.Write("\",\"gap_m\":");
            WriteFloat(observation.gapM);
            _writer.Write(",\"policy_m\":");
            WriteFloat(observation.policyM);
            _writer.Write(",\"speed_m_s\":");
            WriteFloat(observation.speedMps);
            _writer.Write(",\"latency_s\":");
            WriteFloat(observation.latencyS);
            _writer.Write(",\"calibrated_decel_m_s2\":");
            WriteFloat(observation.calibratedDecelMps2);
            _writer.Write(",\"stopping_distance_m\":");
            WriteFloat(decision.stoppingDistanceM);
            _writer.Write(",\"stopped\":");
            _writer.Write(observation.stopped ? "true" : "false");
            _writer.Write(",\"entered_water\":");
            _writer.Write(observation.enteredWater ? "true" : "false");
            _writer.Write(",\"forced_entry_control\":");
            _writer.Write(observation.forcedEntry ? "true" : "false");
            _writer.Write(",\"outcome_code\":");
            if (outcomeCode == null)
            {
                _writer.Write("null");
            }
            else
            {
                _writer.Write("\"");
                _writer.Write(outcomeCode);
                _writer.Write("\"");
            }
            if (envelopeSource != null)
            {
                _writer.Write(",\"envelope_source\":\"");
                _writer.Write(envelopeSource.Replace("\\", "\\\\").Replace("\"", "\\\""));
                _writer.Write("\"");
            }
            _writer.Write(",\"violation\":");
            if (decision.violation == null)
            {
                _writer.Write("null");
            }
            else
            {
                _writer.Write("\"");
                _writer.Write(decision.violation);
                _writer.Write("\"");
            }
            _writer.WriteLine("}");
            _writer.Flush();
        }

        public void Dispose()
        {
            _writer?.Dispose();
            _writer = null;
        }

        private void WriteFloat(float value)
        {
            _writer.Write(value.ToString("0.######", CultureInfo.InvariantCulture));
        }
    }
}
