# S7 eval_v4 v1.3: errata

Lane D's errata to eval_v4 v1.3 (`errata-v1.3-D.md`, sha256 7d805ef4…, PM R324) list the items found in the final review of the WP17 s2 branch. None of them changes a score, a frozen constraint sheet, the sheets' `SHA256SUMS` or the eval_v4 source digest; none is fixed in the repository, because the frozen `eval_v4/` and the converter that scored WP17 s2 stay as they are (PM R324).

- **E1**: `SOURCES.md` of the constraint sheets says, in its WP17 s2 section, that eval_v4 writes the "no evidence" label for the hook runs without an evidence launch. eval_v4 has no such code path: the converter leaves those runs out, and the label is the value of the result table's eval_v4 column. `SOURCES.md` is not a sheet, is not in the sheets' `SHA256SUMS` and is not hashed into the eval_v4 source digest, and the scorer never reads it.
- **E2**: the module docstring of the WP17 s2 converter names fewer added entries than the converter has. Editing the docstring would change the converter's recorded digest, so it stays.
- **E3**: the eval_v4 README's development and gate commands write to unversioned folders. The first v1.3 run followed them; its outputs were moved aside, and the official v1.3 outputs are the versioned ones.

The entries as Lane D wrote them. E1 (review M1), the line of `SOURCES.md` that says eval_v4 writes the label (the file was held back until the evidence freeze, PM R357, and is opened since, PM R370):

{{quote:errata:9-13}}

{{generated:errata-e1-line}}

E2 (review M2), a stale docstring in the WP17 s2 converter:

{{quote:errata:17-22}}

E3 (review M4), the README's development and gate commands write to unversioned folders:

{{quote:errata:26-31}}
