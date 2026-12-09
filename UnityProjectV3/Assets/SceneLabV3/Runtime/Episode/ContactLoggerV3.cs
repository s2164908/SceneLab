// Contact evidence writer. Each begin and end event names both parts, the impulse and the observed
// relative speed. Python verify_v3 remains the authority for restitution and unintended contact.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

namespace SceneLab.V3.Episode
{
    public sealed class ContactLoggerV3 : MonoBehaviour, IEpisodeMetricsV3
    {
        private StreamWriter _writer;
        private readonly Dictionary<string, double> _firstContact =
            new Dictionary<string, double>(StringComparer.Ordinal);
        private readonly Dictionary<string, ContactSample> _lastContact =
            new Dictionary<string, ContactSample>(StringComparer.Ordinal);

        // DEC-82: the impulse on a `begin` row is the one of the step that raises the event, which
        // is a speculative contact (the pair is inside the contact offset, not yet touching) and so
        // reads 0 for a real impact. What a contact really did is summed over its life, one value
        // per physics step from the Stay callbacks, and written on the `end` row (or on the closing
        // `persist` row for a contact still open when the episode ends).
        private sealed class Life
        {
            public string actorA, partA, materialA, actorB, partB, materialB;
            public double firstContactT;
            public double lastT;
            public int steps;
            public double sumNormalImpulseNs;
            public float peakNormalImpulseNs;
            public double firstImpulseT = -1.0;
            public float lastImpulseNs;
            public Vector3 point;
            public Vector3 normal;
            public float separation;
            public float relativeSpeed;
        }

        private readonly Dictionary<string, Life> _life =
            new Dictionary<string, Life>(StringComparer.Ordinal);
        public double EpisodeTime { get; set; }

        // DEC-78: contacts that begin before t = 0 are folded into the episode (see below), which
        // hides a measured event that ran in the pre-roll. Fail closed: every pre-roll `begin`
        // whose closing speed along the normal exceeds this is counted, once per pair and frame.
        // Settling contacts (wheels, feet, a resting box) stay far below it.
        public const float PreRollImpactSpeedMps = 0.05f;

        public int PreRollImpacts { get; private set; }

        // Evidence beside contacts.jsonl: one row per contact `begin` on the pre-roll clock (t <= 0,
        // real negative times), whatever its speed and whether or not it ends inside the pre-roll,
        // so a verifier recomputes the count from bytes. contacts.jsonl keeps no row before t = 0.
        private StreamWriter _preRollWriter;

        private readonly Dictionary<string, double> _lastImpactCounted =
            new Dictionary<string, double>(StringComparer.Ordinal);

        public void CollectMetrics(IDictionary<string, object> metrics)
        {
            metrics["preroll_impacts"] = PreRollImpacts;
        }

        private readonly struct ContactSample
        {
            public readonly Vector3 point;
            public readonly Vector3 normal;
            public readonly float separation;

            public ContactSample(Vector3 point, Vector3 normal, float separation)
            {
                this.point = point;
                this.normal = normal;
                this.separation = separation;
            }
        }

        public void Open(string path, long seed)
        {
            PreRollImpacts = 0;
            _lastImpactCounted.Clear();
            _life.Clear();
            _preRollWriter?.Dispose();
            _preRollWriter = new StreamWriter(
                Path.Combine(Path.GetDirectoryName(path) ?? ".", "preroll_contacts.jsonl"),
                false,
                new UTF8Encoding(false));
            _preRollWriter.Write(
                "{\"type\":\"header\",\"schema_version\":\"stage31-preroll-contacts/v1\",\"seed\":");
            _preRollWriter.Write(seed.ToString(CultureInfo.InvariantCulture));
            _preRollWriter.WriteLine("}");
            Directory.CreateDirectory(Path.GetDirectoryName(path) ?? ".");
            _writer = new StreamWriter(path, false, new UTF8Encoding(false));
            _writer.Write("{\"type\":\"header\",\"schema_version\":\"stage31-contacts/v1\",\"seed\":");
            _writer.Write(seed.ToString(CultureInfo.InvariantCulture));
            _writer.WriteLine("}");
            _writer.Flush();
        }

        public void Close()
        {
            WriteOpenContacts();
            _writer?.Dispose();
            _writer = null;
            _preRollWriter?.Dispose();
            _preRollWriter = null;
        }

        // Pairs touching at the episode start, as finished rows stamped t = 0 with `at_start`. The
        // pre-roll and the perturbation's delay frames run on a negative clock that telemetry does
        // not have, so no row is written with a time before 0: a contact that begins in the
        // pre-roll waits here, a contact that also ends there is dropped (it is not part of the
        // episode), and what is still touching when the episode starts is written as an at-start begin.
        private readonly Dictionary<string, string> _pending =
            new Dictionary<string, string>(StringComparer.Ordinal);

        // Called by the runner when the episode clock starts (and by any record with a positive
        // time), so a body that is asleep and raises no Stay callback is still logged.
        public void BeginEpisode()
        {
            if (_writer == null)
            {
                _pending.Clear();
                return;
            }
            foreach (KeyValuePair<string, string> pending in _pending)
            {
                if (_firstContact.ContainsKey(pending.Key))
                {
                    continue;
                }
                _firstContact[pending.Key] = 0.0;
                _writer.WriteLine(pending.Value);
            }
            _pending.Clear();
        }

        // Per-step bookkeeping of a contact's life (called for Enter and every Stay on the episode
        // clock). One call is one physics step of this pair.
        public void Track(Collision collision, double episodeTime)
        {
            if (_writer == null || episodeTime <= 0.0)
            {
                return;
            }
            ContactPartV3 ours =
                collision.thisCollider.GetComponentInParent<ContactPartV3>(true);
            ContactPartV3 theirs =
                collision.collider.GetComponentInParent<ContactPartV3>(true);
            string actorA = ours == null ? collision.thisCollider.name : ours.actor_id;
            string actorB = theirs == null ? collision.collider.name : theirs.actor_id;
            string partA = ours == null ? "collider" : ours.part_id;
            string partB = theirs == null ? "collider" : theirs.part_id;
            string pairKey = actorA + "/" + partA + "|" + actorB + "/" + partB;
            if (!_life.TryGetValue(pairKey, out Life life))
            {
                life = new Life
                {
                    actorA = actorA,
                    partA = partA,
                    materialA = ours == null ? null : ours.material_id,
                    actorB = actorB,
                    partB = partB,
                    materialB = theirs == null ? null : theirs.material_id,
                    firstContactT = _firstContact.TryGetValue(pairKey, out double first)
                        ? first
                        : episodeTime,
                };
                _life[pairKey] = life;
            }
            Vector3 normal = life.normal.sqrMagnitude > 1e-12f ? life.normal : Vector3.up;
            if (collision.contactCount > 0)
            {
                ContactPoint contact = collision.GetContact(0);
                if (contact.normal.sqrMagnitude > 1e-12f)
                {
                    normal = contact.normal.normalized;
                }
                life.point = contact.point;
                life.separation = contact.separation;
            }
            life.normal = normal;
            float step = Mathf.Abs(Vector3.Dot(collision.impulse, normal));
            life.steps++;
            life.sumNormalImpulseNs += step;
            life.peakNormalImpulseNs = Mathf.Max(life.peakNormalImpulseNs, step);
            if (step > 1e-6f && life.firstImpulseT < 0.0)
            {
                life.firstImpulseT = episodeTime;
            }
            life.lastImpulseNs = collision.impulse.magnitude;
            life.relativeSpeed = collision.relativeVelocity.magnitude;
            life.lastT = episodeTime;
        }

        private void WriteLife(TextWriter target, Life life, double endT)
        {
            target.Write(",\"impulse_peak_ns\":");
            target.Write(life.peakNormalImpulseNs.ToString("0.######", CultureInfo.InvariantCulture));
            target.Write(",\"impulse_total_ns\":");
            target.Write(life.sumNormalImpulseNs.ToString("0.######", CultureInfo.InvariantCulture));
            target.Write(",\"first_impulse_t\":");
            target.Write(life.firstImpulseT < 0.0 ? "null" : life.firstImpulseT.ToString("0.####", CultureInfo.InvariantCulture));
            target.Write(",\"life_steps\":");
            target.Write(life.steps.ToString(CultureInfo.InvariantCulture));
            target.Write(",\"life_s\":");
            target.Write(Math.Max(0.0, endT - life.firstContactT).ToString("0.####", CultureInfo.InvariantCulture));
        }

        // One `persist` row for ``life`` at time ``t``: the closing row of a contact still open at the
        // episode end, and the grasp gate's row at the joint's creation (``atEpisodeEnd`` false, with the
        // gate's own ContactPoint.separation / point / normal).
        private string PersistRow(
            Life life,
            double t,
            float separation,
            Vector3 point,
            Vector3 normal,
            bool atEpisodeEnd)
        {
            var row = new StringWriter();
            row.Write("{\"type\":\"contact\",\"event\":\"persist\",\"t\":");
            row.Write(t.ToString("0.####", CultureInfo.InvariantCulture));
            row.Write(",\"actor_a\":\"");
            row.Write(Escape(life.actorA));
            row.Write("\",\"part_a\":\"");
            row.Write(Escape(life.partA));
            row.Write("\",\"actor_b\":\"");
            row.Write(Escape(life.actorB));
            row.Write("\",\"part_b\":\"");
            row.Write(Escape(life.partB));
            row.Write("\",\"material_a\":");
            WriteOptionalString(row, life.materialA);
            row.Write(",\"material_b\":");
            WriteOptionalString(row, life.materialB);
            row.Write(",\"first_contact_t\":");
            row.Write(life.firstContactT.ToString("0.####", CultureInfo.InvariantCulture));
            row.Write(",\"separation_m\":");
            row.Write(separation.ToString("0.######", CultureInfo.InvariantCulture));
            row.Write(",\"point\":[");
            WriteVector(row, point);
            row.Write("],\"normal\":[");
            WriteVector(row, normal);
            row.Write("],\"impulse\":");
            row.Write(life.lastImpulseNs.ToString("0.######", CultureInfo.InvariantCulture));
            row.Write(",\"relative_speed\":");
            row.Write(life.relativeSpeed.ToString("0.######", CultureInfo.InvariantCulture));
            if (atEpisodeEnd)
            {
                // The gate's row carries no life quantities: the pair's `end` row has them, and a verifier
                // that sums or maxes a pair's impulses must not count the same life twice.
                WriteLife(row, life, t);
            }
            row.Write(atEpisodeEnd ? ",\"at_episode_end\":true}" : ",\"at_episode_end\":false,\"grasp_gate\":true}");
            return row.ToString();
        }

        // The grasp gate's row (E's grasp_contact check reads the latest begin/persist row of each
        // pad-object pair at or before the joint's creation): the separation is the gate's own
        // ContactPoint.separation, written at the creation step.
        public void WriteGateRow(
            Collider pad,
            Collider other,
            float separation,
            Vector3 point,
            Vector3 normal)
        {
            if (_writer == null || EpisodeTime <= 0.0 || pad == null || other == null)
            {
                return;
            }
            ContactPartV3 ours = pad.GetComponentInParent<ContactPartV3>(true);
            ContactPartV3 theirs = other.GetComponentInParent<ContactPartV3>(true);
            string actorA = ours == null ? pad.name : ours.actor_id;
            string actorB = theirs == null ? other.name : theirs.actor_id;
            string partA = ours == null ? "collider" : ours.part_id;
            string partB = theirs == null ? "collider" : theirs.part_id;
            string pairKey = actorA + "/" + partA + "|" + actorB + "/" + partB;
            if (!_life.TryGetValue(pairKey, out Life life))
            {
                life = new Life
                {
                    actorA = actorA,
                    partA = partA,
                    materialA = ours == null ? null : ours.material_id,
                    actorB = actorB,
                    partB = partB,
                    materialB = theirs == null ? null : theirs.material_id,
                    firstContactT = _firstContact.TryGetValue(pairKey, out double first)
                        ? first
                        : EpisodeTime,
                };
            }
            _writer.WriteLine(PersistRow(life, EpisodeTime, separation, point, normal, false));
        }

        // A contact still open when the episode ends gets one closing row: event `persist`, with the
        // life quantities up to the final episode time and `at_episode_end: true`.
        private void WriteOpenContacts()
        {
            if (_writer == null || _life.Count == 0)
            {
                _life.Clear();
                return;
            }
            double closeT = Math.Max(EpisodeTime, 0.0);
            var keys = new List<string>(_life.Keys);
            keys.Sort(StringComparer.Ordinal);
            foreach (string key in keys)
            {
                Life life = _life[key];
                if (life.steps == 0)
                {
                    continue;
                }
                _writer.WriteLine(PersistRow(life, closeT, life.separation, life.point, life.normal, true));
            }
            _life.Clear();
        }

        // Logs a `begin` for a pair the logger has not seen begin (it started in contact).
        public void RecordIfUnseen(Collision collision, double episodeTime)
        {
            if (_writer == null)
            {
                return;
            }
            ContactPartV3 ours =
                collision.thisCollider.GetComponentInParent<ContactPartV3>(true);
            ContactPartV3 theirs =
                collision.collider.GetComponentInParent<ContactPartV3>(true);
            string actorA = ours == null ? collision.thisCollider.name : ours.actor_id;
            string actorB = theirs == null ? collision.collider.name : theirs.actor_id;
            string partA = ours == null ? "collider" : ours.part_id;
            string partB = theirs == null ? "collider" : theirs.part_id;
            string pairKey = actorA + "/" + partA + "|" + actorB + "/" + partB;
            if (episodeTime > 0.0)
            {
                BeginEpisode();
            }
            if (!_firstContact.ContainsKey(pairKey) && !_pending.ContainsKey(pairKey))
            {
                Record(collision, "begin", episodeTime);
            }
        }

        public void Record(Collision collision, string eventKind, double episodeTime)
        {
            if (_writer == null)
            {
                return;
            }
            if (episodeTime > 0.0)
            {
                BeginEpisode();
            }
            ContactPartV3 ours =
                collision.thisCollider.GetComponentInParent<ContactPartV3>(true);
            ContactPartV3 theirs =
                collision.collider.GetComponentInParent<ContactPartV3>(true);
            string actorA = ours == null ? collision.thisCollider.name : ours.actor_id;
            string actorB = theirs == null ? collision.collider.name : theirs.actor_id;
            string partA = ours == null ? "collider" : ours.part_id;
            string partB = theirs == null ? "collider" : theirs.part_id;
            string materialA = ours == null ? null : ours.material_id;
            string materialB = theirs == null ? null : theirs.material_id;
            string pairKey = actorA + "/" + partA + "|" + actorB + "/" + partB;
            bool preRoll = episodeTime <= 0.0;
            if (preRoll && eventKind == "end")
            {
                // Not part of the episode: the contact came and went before t = 0.
                _pending.Remove(pairKey);
                _life.Remove(pairKey);
                return;
            }
            bool atStart = preRoll;
            if (atStart)
            {
                episodeTime = 0.0;
            }
            TextWriter target = atStart ? new StringWriter() : (TextWriter)_writer;
            Vector3 relative = collision.relativeVelocity;
            ContactSample sample = ContactSampleFor(collision, pairKey, relative);
            float normalBefore = Vector3.Dot(relative, sample.normal);
            float magnitudeBefore = Mathf.Abs(normalBefore);
            if (magnitudeBefore < 1e-6f)
            {
                magnitudeBefore = relative.magnitude;
            }
            if (preRoll && eventKind == "begin")
            {
                // Both sides of a pair raise a begin in the same step: record the pair once.
                string unordered = string.CompareOrdinal(
                    actorA + "/" + partA, actorB + "/" + partB) <= 0
                    ? pairKey
                    : actorB + "/" + partB + "|" + actorA + "/" + partA;
                if (!_lastImpactCounted.TryGetValue(unordered, out double countedAt) ||
                    Math.Abs(countedAt - EpisodeTime) > 1e-9)
                {
                    _lastImpactCounted[unordered] = EpisodeTime;
                    WritePreRollBegin(collision, actorA, partA, actorB, partB, magnitudeBefore);
                    if (magnitudeBefore > PreRollImpactSpeedMps)
                    {
                        PreRollImpacts++;
                    }
                }
            }
            float restitution = ours == null ? -1f : ours.RestitutionFor(materialB);
            if (restitution < 0f && theirs != null)
            {
                restitution = theirs.RestitutionFor(materialA);
            }
            if (restitution < 0f)
            {
                restitution = CombinedBounciness(collision.collider, collision.thisCollider);
            }
            float friction = ours == null ? -1f : ours.FrictionFor(materialB);
            if (friction < 0f && theirs != null)
            {
                friction = theirs.FrictionFor(materialA);
            }
            if (friction < 0f)
            {
                friction = AverageFriction(collision.collider, collision.thisCollider);
            }
            // OnCollision callbacks run after the solve, so the bodies' own velocities are the real
            // post-contact velocities. `restitution` below is therefore observed (after / before);
            // the table value is kept as declared_restitution so a declared-versus-built material
            // disagreement stays visible.
            float magnitudeAfter = MeasuredNormalSpeedAfter(collision, sample);
            // A pair already touching at the start has no approach speed: 0 / 0 is NaN, which is not JSON.
            float observedRestitution = magnitudeBefore > 1e-6f
                ? Mathf.Clamp01(magnitudeAfter / magnitudeBefore)
                : 0f;
            if (eventKind == "begin" && !atStart && !_firstContact.ContainsKey(pairKey))
            {
                _firstContact[pairKey] = episodeTime;
            }
            target.Write("{\"type\":\"contact\",\"event\":\"");
            target.Write(eventKind);
            target.Write("\",\"t\":");
            target.Write(episodeTime.ToString("0.####", CultureInfo.InvariantCulture));
            target.Write(",\"actor_a\":\"");
            target.Write(Escape(actorA));
            target.Write("\",\"part_a\":\"");
            target.Write(Escape(partA));
            target.Write("\",\"actor_b\":\"");
            target.Write(Escape(actorB));
            target.Write("\",\"part_b\":\"");
            target.Write(Escape(partB));
            target.Write("\",\"material_a\":");
            WriteOptionalString(target, materialA);
            target.Write(",\"material_b\":");
            WriteOptionalString(target, materialB);
            target.Write(",\"first_contact_t\":");
            target.Write(
                atStart
                    ? "0"
                    : _firstContact.TryGetValue(pairKey, out double first)
                        ? first.ToString("0.####", CultureInfo.InvariantCulture)
                        : "null");
            target.Write(",\"normal_speed_before\":");
            target.Write((-magnitudeBefore).ToString("0.######", CultureInfo.InvariantCulture));
            target.Write(",\"normal_speed_after\":");
            target.Write(magnitudeAfter.ToString("0.######", CultureInfo.InvariantCulture));
            target.Write(",\"restitution\":");
            target.Write(observedRestitution.ToString("0.#######", CultureInfo.InvariantCulture));
            target.Write(",\"declared_restitution\":");
            target.Write(Mathf.Clamp01(restitution).ToString("0.######", CultureInfo.InvariantCulture));
            target.Write(",\"combined_friction\":");
            target.Write(Mathf.Max(0f, friction).ToString("0.######", CultureInfo.InvariantCulture));
            target.Write(",\"separation_m\":");
            target.Write(sample.separation.ToString("0.######", CultureInfo.InvariantCulture));
            target.Write(",\"point\":[");
            WriteVector(target, sample.point);
            target.Write("],\"normal\":[");
            WriteVector(target, sample.normal);
            target.Write("],\"impulse\":");
            target.Write(collision.impulse.magnitude.ToString("0.######", CultureInfo.InvariantCulture));
            target.Write(",\"relative_speed\":");
            target.Write(relative.magnitude.ToString("0.######", CultureInfo.InvariantCulture));
            if (atStart)
            {
                target.Write(",\"at_start\":true");
            }
            if (eventKind == "end" && _life.TryGetValue(pairKey, out Life ended))
            {
                WriteLife(target, ended, episodeTime);
                _life.Remove(pairKey);
            }
            target.WriteLine("}");
            if (atStart)
            {
                _pending[pairKey] = target.ToString().TrimEnd('\r', '\n');
            }
        }

        private void WritePreRollBegin(
            Collision collision,
            string actorA,
            string partA,
            string actorB,
            string partB,
            float closingSpeed)
        {
            if (_preRollWriter == null)
            {
                return;
            }
            StreamWriter w = _preRollWriter;
            w.Write("{\"type\":\"preroll_begin\",\"t\":");
            w.Write(EpisodeTime.ToString("0.####", CultureInfo.InvariantCulture));
            w.Write(",\"actor_a\":\"");
            w.Write(Escape(actorA));
            w.Write("\",\"part_a\":\"");
            w.Write(Escape(partA));
            w.Write("\",\"collider_a\":\"");
            w.Write(Escape(collision.thisCollider.name));
            w.Write("\",\"actor_b\":\"");
            w.Write(Escape(actorB));
            w.Write("\",\"part_b\":\"");
            w.Write(Escape(partB));
            w.Write("\",\"collider_b\":\"");
            w.Write(Escape(collision.collider.name));
            w.Write("\",\"relative_normal_speed_mps\":");
            w.Write(closingSpeed.ToString("0.######", CultureInfo.InvariantCulture));
            w.Write(",\"impulse\":");
            w.Write(collision.impulse.magnitude.ToString("0.######", CultureInfo.InvariantCulture));
            w.WriteLine("}");
        }

        // Separating speed along the contact normal, from the two bodies' current velocities. The
        // normal is oriented from the other collider toward this one, so a bounce is positive.
        private static float MeasuredNormalSpeedAfter(Collision collision, ContactSample sample)
        {
            Vector3 normal = sample.normal;
            if (Vector3.Dot(normal, collision.thisCollider.bounds.center - sample.point) < 0f)
            {
                normal = -normal;
            }
            Vector3 relativePost =
                VelocityOf(collision.thisCollider) - VelocityOf(collision.collider);
            return Vector3.Dot(relativePost, normal);
        }

        private static Vector3 VelocityOf(Collider collider)
        {
            Rigidbody rigidbody = collider.attachedRigidbody;
            if (rigidbody != null)
            {
                return rigidbody.isKinematic ? Vector3.zero : rigidbody.linearVelocity;
            }
            ArticulationBody articulation = collider.GetComponentInParent<ArticulationBody>();
            return articulation != null ? articulation.linearVelocity : Vector3.zero;
        }

        private ContactSample ContactSampleFor(
            Collision collision,
            string pairKey,
            Vector3 relative)
        {
            if (collision.contactCount > 0)
            {
                ContactPoint contact = collision.GetContact(0);
                var sample = new ContactSample(
                    contact.point,
                    contact.normal.sqrMagnitude > 1e-12f ? contact.normal.normalized : Vector3.up,
                    contact.separation);
                _lastContact[pairKey] = sample;
                return sample;
            }
            if (_lastContact.TryGetValue(pairKey, out ContactSample previous))
            {
                return previous;
            }

            // OnCollisionExit supplies no ContactPoint. Keep the event typed and attributable
            // rather than reading GetContact(0) and crashing the evidence stream.
            Vector3 midpoint =
                (collision.thisCollider.bounds.center + collision.collider.bounds.center) * 0.5f;
            Vector3 normal = relative.sqrMagnitude > 1e-12f ? -relative.normalized : Vector3.up;
            return new ContactSample(midpoint, normal, 0f);
        }

        private static void WriteVector(TextWriter target, Vector3 value)
        {
            target.Write(value.x.ToString("0.######", CultureInfo.InvariantCulture));
            target.Write(",");
            target.Write(value.y.ToString("0.######", CultureInfo.InvariantCulture));
            target.Write(",");
            target.Write(value.z.ToString("0.######", CultureInfo.InvariantCulture));
        }

        private static string Escape(string value)
        {
            return (value ?? string.Empty).Replace("\\", "\\\\").Replace("\"", "\\\"");
        }

        private static void WriteOptionalString(TextWriter target, string value)
        {
            if (value == null)
            {
                target.Write("null");
                return;
            }
            target.Write("\"");
            target.Write(Escape(value));
            target.Write("\"");
        }

        private static float CombinedBounciness(Collider left, Collider right)
        {
            float a = left.sharedMaterial == null ? 0f : left.sharedMaterial.bounciness;
            float b = right.sharedMaterial == null ? 0f : right.sharedMaterial.bounciness;
            PhysicsMaterialCombine mode = left.sharedMaterial == null
                ? PhysicsMaterialCombine.Average
                : left.sharedMaterial.bounceCombine;
            return Combine(a, b, mode);
        }

        private static float AverageFriction(Collider left, Collider right)
        {
            float a = left.sharedMaterial == null ? 0.6f : left.sharedMaterial.dynamicFriction;
            float b = right.sharedMaterial == null ? 0.6f : right.sharedMaterial.dynamicFriction;
            PhysicsMaterialCombine mode = left.sharedMaterial == null
                ? PhysicsMaterialCombine.Average
                : left.sharedMaterial.frictionCombine;
            return Combine(a, b, mode);
        }

        private static float Combine(float a, float b, PhysicsMaterialCombine mode)
        {
            switch (mode)
            {
                case PhysicsMaterialCombine.Minimum: return Mathf.Min(a, b);
                case PhysicsMaterialCombine.Maximum: return Mathf.Max(a, b);
                case PhysicsMaterialCombine.Multiply: return a * b;
                default: return (a + b) * 0.5f;
            }
        }
    }

}
