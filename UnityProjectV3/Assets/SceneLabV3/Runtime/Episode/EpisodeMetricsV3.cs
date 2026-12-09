// Capability components contribute measured values to one canonical metrics object. The Python
// verifier remains responsible for turning those values and the raw streams into verdicts.

using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using SceneLab.V2.Json;
using UnityEngine;

namespace SceneLab.V3.Episode
{
    public interface IEpisodeMetricsV3
    {
        void CollectMetrics(IDictionary<string, object> metrics);
    }

    public static class EpisodeMetricsWriterV3
    {
        public static void Write(GameObject root, string evidenceDirectory)
        {
            var values = new SortedDictionary<string, object>(StringComparer.Ordinal);
            foreach (MonoBehaviour component in root.GetComponentsInChildren<MonoBehaviour>(true))
            {
                if (component is IEpisodeMetricsV3 provider)
                {
                    provider.CollectMetrics(values);
                }
            }
            JsonValue metrics = JsonValue.NewObject();
            foreach (KeyValuePair<string, object> item in values)
            {
                metrics.Set(item.Key, ToJsonValue(item.Value));
            }
            Directory.CreateDirectory(evidenceDirectory);
            File.WriteAllText(
                Path.Combine(evidenceDirectory, "metrics.json"),
                metrics.ToPrettyString(),
                new UTF8Encoding(false));
        }

        private static JsonValue ToJsonValue(object value)
        {
            switch (value)
            {
                case bool boolean:
                    return JsonValue.From(boolean);
                case string text:
                    return JsonValue.From(text);
                case int integer:
                    return JsonValue.From((long)integer);
                case long integer:
                    return JsonValue.From(integer);
                case float number:
                    return JsonValue.From((double)number);
                case double number:
                    return JsonValue.From(number);
                case JsonValue json:
                    return json;
                default:
                    throw new InvalidOperationException(
                        "metric " + value + " has unsupported type " +
                        (value == null ? "null" : value.GetType().Name));
            }
        }
    }
}
