#!/usr/bin/env python3
"""Assembles artifacts/apartment-validation-r1/README.md from the template, the findings and the generated tables. Run in e2-pr after build_artifact.sh."""

import json
from pathlib import Path

L = Path.home() / ".local/state/scenelab/lane-notes/e2-jobs"
A = Path("artifacts/apartment-validation-r1")
table = json.loads((A / "validation_apartment.json").read_text())
bands = ["| gate | band [min, max] | clean samples |", "|---|---|---|"]
for gate, b in sorted(table["control_bands"].items()):
    bands.append(f"| `{gate}` | {b['band'][0]} to {b['band'][1]} | {b['samples']} |")
fb11 = (
    next(
        (r.get("plan_rule_text") for r in table["validation"] if r.get("plan_rule") == "FB11"), None
    )
    or "(the plan's FB11 rule)"
)
d5 = (
    (L / "apartment_d5.md").read_text()
    if (L / "apartment_d5.md").is_file()
    else "2. **D5: PENDING.**"
)
findings = (
    (L / "apartment_findings.md")
    .read_text()
    .replace("{{d5}}", d5)
    .replace("{{fb11}}", fb11)
    .replace("{{bands}}", "\n".join(bands) + "\n")
)
text = (L / "apartment_readme_template.md").read_text()
for key, value in (
    ("{{results}}", (A / "results.md").read_text()),
    ("{{findings}}", findings),
    ("{{determinism}}", (A / "determinism.md").read_text()),
    ("{{appendix}}", (A / "set_aside_runs.md").read_text()),
):
    text = text.replace(key, value)
assert "{{" not in text, "an unfilled placeholder"
(A / "README.md").write_text(text, encoding="utf-8", newline="\n")
print("README.md", len(text))
