# S-REB: pair-specific restitution

Unity `6000.3.25f1` ran the V3 build, EditMode suite and PlayMode suite in a disposable
`UnityProjectV3` workspace under the worker lock. The PlayMode spike dropped a 0.72 kg PVC sphere
from 1.0 m onto a static concrete box ten times. Each drop used the per-part materials and the
normative PVC/concrete pair override.

The observed restitution was **0.556180 on all ten drops**, inside S-REB's required 0.55 ± 0.02.
The contact modifier saw 20 contact pairs and applied the override to 10 of them. EditMode passed
8/8 and PlayMode passed 3/3, including the existing five-frame and full built-scene tests.

The solver is PGS. Both colliders set `hasModifiableContacts`; the modifier subscribes to
`Physics.ContactModifyEvent` and `Physics.ContactModifyEventCCD`, then sets the pair's bounciness
from the explicit material-pair table. The scene declares no per-material combine mode capable of
representing both the 0.00 concrete and 0.55 PVC values, so the pair table is required.

[`summary.json`](summary.json) holds the sanitised readings. This is a materials spike, not an
end-to-end capability result or a claim about non-normative material pairs.
