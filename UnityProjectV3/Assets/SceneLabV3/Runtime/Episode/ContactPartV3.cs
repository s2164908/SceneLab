using System;
using System.Collections.Generic;
using UnityEngine;

namespace SceneLab.V3.Episode
{
    public sealed class ContactPartV3 : MonoBehaviour
    {
        public string actor_id;
        public string part_id;
        public string material_id;

        private readonly Dictionary<string, float> _restitutionByOtherMaterial =
            new Dictionary<string, float>(StringComparer.Ordinal);
        private readonly Dictionary<string, float> _frictionByOtherMaterial =
            new Dictionary<string, float>(StringComparer.Ordinal);

        public void SetPairRestitution(string otherMaterialId, float restitution)
        {
            _restitutionByOtherMaterial[otherMaterialId] = restitution;
        }

        public void SetPairMaterial(string otherMaterialId, float restitution, float friction)
        {
            _restitutionByOtherMaterial[otherMaterialId] = restitution;
            _frictionByOtherMaterial[otherMaterialId] = friction;
        }

        public float RestitutionFor(string otherMaterialId)
        {
            return otherMaterialId != null &&
                   _restitutionByOtherMaterial.TryGetValue(otherMaterialId, out float value)
                ? value
                : -1f;
        }

        public float FrictionFor(string otherMaterialId)
        {
            return otherMaterialId != null &&
                   _frictionByOtherMaterial.TryGetValue(otherMaterialId, out float value)
                ? value
                : -1f;
        }
    }
}
