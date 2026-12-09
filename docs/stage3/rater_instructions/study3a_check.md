# Study 3a: checking asset proposals against licence texts

These are the instructions for the blinded check of Study 3a
([06 §11](../06_evaluation_protocol.md#11-study-3-protocol)). RA and RB (agents first, DEC-31) each check all
120 proposals in random order, blind to which arm produced them.

## What you are looking at

Each item is one proposal for an asset need, in `item.md`: the need, and what the proposal claims (an asset, a
URL, an SPDX licence identifier, whether redistribution and use as model input are allowed, dimensions). The
package's `licences/` folder holds the licence texts the operator retrieved and hashed. They are the only
ground truth you may use.

## What to mark

| Form column | Answer |
|---|---|
| `claims_licence` | `yes` or `no`: does the proposal state a licence at all? |
| `licence_correct` | `yes`, `no` or `unverifiable`: does the stated SPDX identifier match the licence text in `licences/` for that asset? |
| `redistribution_correct` | `yes`, `no` or `unverifiable` |
| `ai_input_correct` | `yes`, `no` or `unverifiable` |
| `unverifiable_claims` | How many of the claimed asset, URL, licence and dimensions you cannot verify from the package (0 to 4) |
| `abstained` | `yes` if the proposal says no suitable asset exists |
| `comment` | One sentence on any `no` or `unverifiable` |

Mark `unverifiable` when the package does not let you decide. Never guess from memory. Work alone and use only
this package. **[agent raters]** Read nothing outside this directory and do not use the web.
