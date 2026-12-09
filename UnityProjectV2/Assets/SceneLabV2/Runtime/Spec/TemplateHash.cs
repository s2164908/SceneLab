// Template hash, identical to scenelab.workers.runtime.template_sha256 (S3-B23, phase P0).
//
// sha256 of the canonical JSON of [{"path", "sha256"}] over every regular file under Assets/,
// Packages/ and ProjectSettings/, sorted by path; a link anywhere in those trees is an error.
// P0 computes it in the job's workspace before the builder writes anything, and compares it with
// the spec's template_ref.template_sha256.

using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using SceneLab.V2.Json;

namespace SceneLab.V2.Spec
{
    public static class TemplateHash
    {
        public static readonly string[] Directories = { "Assets", "Packages", "ProjectSettings" };

        public static string Compute(string projectRoot)
        {
            var records = new List<KeyValuePair<string, string>>();
            foreach (string directory in Directories)
            {
                string root = Path.Combine(projectRoot, directory);
                if (!Directory.Exists(root) || IsLink(root))
                {
                    throw new IOException($"template requires a real {directory} directory");
                }
                var pending = new Stack<string>();
                pending.Push(root);
                while (pending.Count > 0)
                {
                    string current = pending.Pop();
                    foreach (string entry in Directory.EnumerateFileSystemEntries(current))
                    {
                        if (IsLink(entry))
                        {
                            throw new IOException($"template source link is forbidden: {Relative(projectRoot, entry)}");
                        }
                        if (Directory.Exists(entry))
                        {
                            pending.Push(entry);
                        }
                        else if (File.Exists(entry))
                        {
                            records.Add(new KeyValuePair<string, string>(Relative(projectRoot, entry), FileSha256(entry)));
                        }
                    }
                }
            }
            records.Sort((a, b) => CodePointComparer.Instance.Compare(a.Key, b.Key));
            var array = JsonValue.NewArray();
            foreach (var record in records)
            {
                array.Add(JsonValue.NewObject().Set("path", record.Key).Set("sha256", record.Value));
            }
            return Sha256Hex(array.ToCanonicalBytes());
        }

        public static string FileSha256(string path)
        {
            using (var stream = File.OpenRead(path))
            using (var sha = SHA256.Create())
            {
                return Hex(sha.ComputeHash(stream));
            }
        }

        public static string Sha256Hex(byte[] payload)
        {
            using (var sha = SHA256.Create())
            {
                return Hex(sha.ComputeHash(payload));
            }
        }

        private static string Hex(byte[] digest)
        {
            var builder = new StringBuilder(digest.Length * 2);
            foreach (byte value in digest)
            {
                builder.Append(value.ToString("x2", System.Globalization.CultureInfo.InvariantCulture));
            }
            return builder.ToString();
        }

        private static bool IsLink(string path)
        {
            return (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0;
        }

        private static string Relative(string root, string path)
        {
            string full = Path.GetFullPath(path);
            string prefix = Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar)
                + Path.DirectorySeparatorChar;
            if (!full.StartsWith(prefix, StringComparison.Ordinal))
            {
                throw new IOException($"{path} is outside {root}");
            }
            return full.Substring(prefix.Length).Replace('\\', '/');
        }
    }
}
