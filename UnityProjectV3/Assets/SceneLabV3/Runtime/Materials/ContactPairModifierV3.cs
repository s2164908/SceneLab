// Pair-specific restitution that PhysX's per-material combine modes cannot express. The normative
// PVC/concrete pair is overridden by collider identity and every modified pair is marked in the
// build manifest. `ContactPartV3` remains the contact logger's source of actor/part provenance.

using System;
using System.Collections.Generic;
using SceneLab.V2.Json;
using SceneLab.V3.Episode;
using Unity.Collections;
using UnityEngine;

namespace SceneLab.V3.Materials
{
    public sealed class ContactPairModifierV3 : MonoBehaviour
    {
        // The main thread's working table. Nothing but the main thread touches it.
        private readonly Dictionary<int, string> _materialByCollider =
            new Dictionary<int, string>();
        private PhysicsMaterialLibraryV3 _library;

        // What the contact-modify callback reads. The callback runs on a physics thread (also while a scene is
        // still loading, when physics runs in the background), where nearly every Unity API call is forbidden
        // (Component.enabled, isActiveAndEnabled, transforms, GetComponent) and the working table above may be
        // rewritten by Awake at the same moment. So the callback sees only an immutable snapshot of plain data,
        // published whole by a single reference write (volatile) at the end of Configure / Register, and
        // withdrawn (null) when the component is disabled or destroyed or while it is reconfigured.
        private sealed class Snapshot
        {
            public readonly Dictionary<int, string> Materials;
            public readonly PhysicsMaterialLibraryV3 Library;

            public Snapshot(Dictionary<int, string> materials, PhysicsMaterialLibraryV3 library)
            {
                Materials = materials;
                Library = library;
            }
        }

        private volatile Snapshot _snapshot;

        public PhysicsMaterialSpecV3[] materialSpecs = Array.Empty<PhysicsMaterialSpecV3>();
        public MaterialPairV3[] materialPairs = Array.Empty<MaterialPairV3>();
        public bool enabledForRun;
        public int pairsSeen;
        public int pairsModified;
        public int pairsWithoutOverride;
        public string lastMaterialA;
        public string lastMaterialB;

        public void Configure(PhysicsMaterialLibraryV3 library, IEnumerable<Collider> colliders)
        {
            _snapshot = null;
            _library = library ?? throw new ArgumentNullException(nameof(library));
            materialSpecs = library.SpecsSnapshot();
            materialPairs = library.PairsSnapshot();
            _materialByCollider.Clear();
            var parts = new List<ContactPartV3>();
            // DEC-82 (S1's harness-vs-episode finding): contact modification costs time for every pair
            // it sees (cap 5 seed 33: 20,289 pairs seen, 0 modified) and can change the solver's
            // behaviour, so only the colliders that can take part in a declared pair are marked
            // modifiable: a collider whose material is in the pair table, except the shell ground,
            // which is the passive partner (a pair needs one modifiable side, and the ground's material
            // is still registered so the handler can read it). The humanoid, the Jackal and the props of
            // other materials never are.
            var pairMaterials = new HashSet<string>(StringComparer.Ordinal);
            foreach (MaterialPairV3 declared in materialPairs)
            {
                pairMaterials.Add(declared.material_a);
                pairMaterials.Add(declared.material_b);
            }
            foreach (Collider collider in colliders)
            {
                if (collider == null)
                {
                    continue;
                }
                ContactPartV3 part = collider.GetComponent<ContactPartV3>();
                collider.hasModifiableContacts = false;
                if (part != null && !string.IsNullOrEmpty(part.material_id))
                {
                    _materialByCollider[collider.GetInstanceID()] = part.material_id;
                    collider.hasModifiableContacts =
                        pairMaterials.Contains(part.material_id) && part.actor_id != "ground";
                    parts.Add(part);
                }
            }
            foreach (ContactPartV3 left in parts)
            {
                foreach (ContactPartV3 right in parts)
                {
                    if (left == right || string.IsNullOrEmpty(right.material_id))
                    {
                        continue;
                    }
                    MaterialPairV3 pair = library.Pair(left.material_id, right.material_id);
                    if (pair != null)
                    {
                        left.SetPairMaterial(
                            right.material_id,
                            pair.restitution,
                            pair.friction);
                    }
                }
            }
            enabledForRun = true;
            Publish();
        }

        private void Publish()
        {
            if (_library != null)
            {
                _snapshot = new Snapshot(new Dictionary<int, string>(_materialByCollider), _library);
            }
        }

        public void Register(Collider collider, string materialId)
        {
            if (collider == null)
            {
                throw new ArgumentNullException(nameof(collider));
            }
            if (string.IsNullOrEmpty(materialId))
            {
                throw new ArgumentException("materialId is required", nameof(materialId));
            }
            collider.hasModifiableContacts = true;
            _materialByCollider[collider.GetInstanceID()] = materialId;
            if (enabledForRun)
            {
                Publish();
            }
        }

        public string MaterialFor(int colliderInstanceId)
        {
            return _materialByCollider.TryGetValue(colliderInstanceId, out string material)
                ? material
                : null;
        }

        // The subscription must never outlive the instance: a stale pair table would keep rewriting
        // the next scene's contacts. Subscribe idempotently, unsubscribe on disable and destroy, and
        // ignore any callback that still reaches a disabled or destroyed instance.
        private void OnEnable()
        {
            Unsubscribe();
            Physics.ContactModifyEvent += Modify;
            Physics.ContactModifyEventCCD += Modify;
        }

        private void OnDisable()
        {
            Unsubscribe();
        }

        private void OnDestroy()
        {
            Unsubscribe();
        }

        private void Unsubscribe()
        {
            _snapshot = null;
            Physics.ContactModifyEvent -= Modify;
            Physics.ContactModifyEventCCD -= Modify;
        }

        // The declared pair table this instance enforces, for the episode receipt.
        public JsonValue PairTableJson()
        {
            JsonValue rows = JsonValue.NewArray();
            foreach (MaterialPairV3 pair in materialPairs)
            {
                rows.Add(JsonValue.NewObject()
                    .Set("material_a", pair.material_a)
                    .Set("material_b", pair.material_b)
                    .Set("restitution", (double)pair.restitution)
                    .Set("friction", (double)pair.friction));
            }
            return rows;
        }

        // Runs on a physics thread. Reads only the published snapshot and plain values of the pairs: no Unity
        // object is touched (the old guard `this == null || !isActiveAndEnabled` read a Component property off
        // the main thread, and the working table could be rewritten by Awake while a scene loaded).
        public void Modify(PhysicsScene scene, NativeArray<ModifiableContactPair> pairs)
        {
            Snapshot snapshot = _snapshot;
            if (snapshot == null || !enabledForRun)
            {
                return;
            }
            for (int index = 0; index < pairs.Length; index++)
            {
                ModifiableContactPair pair = pairs[index];
                if (!snapshot.Materials.TryGetValue(pair.colliderInstanceID, out string left) ||
                    !snapshot.Materials.TryGetValue(pair.otherColliderInstanceID, out string right))
                {
                    continue;
                }
                System.Threading.Interlocked.Increment(ref pairsSeen);
                lastMaterialA = left;
                lastMaterialB = right;
                MaterialPairV3 overridePair = snapshot.Library.Pair(left, right);
                if (overridePair == null)
                {
                    System.Threading.Interlocked.Increment(ref pairsWithoutOverride);
                    continue;
                }
                for (int contact = 0; contact < pair.contactCount; contact++)
                {
                    pair.SetBounciness(contact, overridePair.restitution);
                }
                System.Threading.Interlocked.Increment(ref pairsModified);
            }
        }

        private void Awake()
        {
            EnsureConfigured();
        }

        public void EnsureConfigured()
        {
            if (materialSpecs.Length == 0)
            {
                return;
            }
            var library = new PhysicsMaterialLibraryV3();
            foreach (PhysicsMaterialSpecV3 spec in materialSpecs)
            {
                library.Add(spec);
            }
            foreach (MaterialPairV3 pair in materialPairs)
            {
                library.AddPair(pair);
            }
            Configure(library, GetComponentsInChildren<Collider>(true));
        }
    }
}
