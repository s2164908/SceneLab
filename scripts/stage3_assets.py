"""Audit and render the stage 3 asset catalogue manifest draft (WS-F, DEC-35).

    uv run --frozen python scripts/stage3_assets.py audit             # licence audit; exit 1 on any error
    uv run --frozen python scripts/stage3_assets.py audit --incoming  # also verify the downloaded bytes
    uv run --frozen python scripts/stage3_assets.py render            # rewrite the package pages
    uv run --frozen python scripts/stage3_assets.py render --check    # exit 1 if a page is stale

The manifest (``docs/stage3/assets/catalogue_manifest_draft.json``) is the source of truth; the
package pages, the needs table and the attribution draft are rendered from it, so a hash can never
differ between a page and the manifest. The audit is the acceptance check of the "Asset admissions
and catalogue freeze" deliverable (07 section 3.5): no Tier 3 bytes in the repository or in the
incoming area, every licence text matches its recorded hash, every listed file is data (never a
script), the polycount and texture gates hold, every need has a package or a stated gap, and no
asset counts as admitted without the operator's decision, name and date. Downloaded files are only
hashed and read, never executed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
ASSETS_DIR = REPO / "docs" / "stage3" / "assets"
MANIFEST = ASSETS_DIR / "catalogue_manifest_draft.json"

IMPORT_ROLES = {"mesh", "texture", "animation", "urdf"}
STATUSES = {"prepared", "operator_step", "deferred", "admitted", "rejected"}
DECISIONS = {"admitted", "rejected"}
GROUND_ROLES = ("ground:",)


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(path: Path = MANIFEST) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _is_ground(asset: dict[str, Any]) -> bool:
    return any(str(u.get("role", "")).startswith(GROUND_ROLES) for u in asset.get("use", []))


def audit_policy(manifest: dict[str, Any], report: Report) -> None:
    policy = manifest["policy"]
    tier1 = set(policy["tier1_spdx"])
    tier2 = set(policy["tier2_spdx"])
    licences = manifest["licences"]
    for asset in manifest["assets"]:
        aid = asset["id"]
        lic = asset["licence"]
        tier, spdx = lic["tier"], lic["spdx"]
        if tier not in (1, 2):
            report.error(f"{aid}: tier {tier} is not admissible (Tier 1 or Tier 2 only, DEC-35)")
        elif tier == 1 and spdx not in tier1:
            report.error(f"{aid}: {spdx} is not a Tier 1 licence")
        elif tier == 2 and spdx not in tier2:
            report.error(
                f"{aid}: {spdx} is not a Tier 2 licence (only the Unity Companion License)"
            )
        if asset.get("status") not in STATUSES:
            report.error(f"{aid}: unknown status {asset.get('status')!r}")
        for key in ("statement", "legal_text"):
            ref = lic.get(key)
            if ref is None:
                if asset.get("status") != "operator_step" and key == "legal_text":
                    report.error(f"{aid}: no licence text recorded")
                continue
            if ref not in licences:
                report.error(f"{aid}: licence {key} {ref!r} is not in the manifest's licences")
        if lic.get("attribution_required") and not asset.get("attribution"):
            report.error(f"{aid}: attribution is required but no attribution text is recorded")
        if lic.get("ai_input_restriction") is True:
            report.error(f"{aid}: an AI-input restriction makes the asset inadmissible")


def audit_licence_texts(manifest: dict[str, Any], assets_dir: Path, report: Report) -> None:
    for key, lic in manifest["licences"].items():
        path = assets_dir / lic["file"]
        if not path.is_file():
            report.error(f"licence {key}: {lic['file']} is missing")
            continue
        actual = sha256_file(path)
        if actual != lic["repo_sha256"]:
            report.error(
                f"licence {key}: {lic['file']} hashes to {actual}, not {lic['repo_sha256']}"
            )


def audit_files(manifest: dict[str, Any], report: Report) -> None:
    policy = manifest["policy"]
    allowed = {e.lower() for e in policy["gates"]["data_only_extensions"]}
    allowed_names = set(policy["gates"].get("data_only_names", []))
    tris_max = policy["gates"]["tris_max"]
    px_max = policy["gates"]["texture_px_max"]
    ground_px_max = policy["gates"]["ground_texture_px_max"]
    for asset in manifest["assets"]:
        aid = asset["id"]
        files = asset.get("files", [])
        if asset.get("status") != "operator_step" and not files:
            report.error(f"{aid}: no files listed")
        gate = report.warn if asset.get("status") in ("deferred", "rejected") else report.error
        limit = ground_px_max if _is_ground(asset) else px_max
        for f in files:
            suffix = Path(f["path"]).suffix.lower()
            if suffix not in allowed and Path(f["path"]).name not in allowed_names:
                report.error(f"{aid}: {f['path']} is not a data file ({suffix or 'no extension'})")
            if f.get("import") and f.get("role") not in IMPORT_ROLES:
                report.error(f"{aid}: {f['path']} is marked for import with role {f.get('role')!r}")
            if not f.get("import"):
                continue
            # An operator waiver (``waiver``: the decision, its date and why) turns a gate error into a warning for that file.
            file_gate = report.warn if f.get("waiver") else gate
            tris = f.get("tris")
            if tris is not None and tris > tris_max:
                file_gate(f"{aid}: {f['path']} has {tris} triangles (cap {tris_max})")
            px = f.get("texture_px")
            if px and max(px) > limit:
                file_gate(f"{aid}: {f['path']} is {px[0]}x{px[1]} px (cap {limit})")


def audit_needs(manifest: dict[str, Any], report: Report) -> None:
    ids = {a["id"] for a in manifest["assets"]}
    for need in manifest["needs"]:
        missing = [i for i in need["filled_by"] if i not in ids]
        if missing:
            report.error(f"{need['id']}: filled by unknown assets {missing}")
        if not need["filled_by"] and not need.get("gap"):
            report.error(f"{need['id']}: no package and no stated gap")


def audit_admission(manifest: dict[str, Any], report: Report) -> None:
    for asset in manifest["assets"]:
        aid = asset["id"]
        adm = asset.get("admission") or {}
        decision = adm.get("decision")
        if decision is None:
            if asset.get("status") in DECISIONS:
                report.error(f"{aid}: status {asset['status']} without an operator decision")
            continue
        if decision not in DECISIONS:
            report.error(f"{aid}: unknown admission decision {decision!r}")
        if not adm.get("operator") or not adm.get("date"):
            report.error(f"{aid}: an admission decision needs the operator's name and the date")
        if asset.get("status") != decision:
            report.error(
                f"{aid}: status {asset.get('status')!r} does not match the decision {decision!r}"
            )
        if decision == "admitted" and asset["licence"]["tier"] == 2 and not adm.get("note"):
            report.warn(f"{aid}: Tier 2 admission without a note on where its bytes live (KD9)")


def audit_incoming(manifest: dict[str, Any], incoming: Path, report: Report) -> None:
    """Verify the downloaded bytes and that nothing unpackaged sits in the incoming area."""
    known = {"_licences"}
    for asset in manifest["assets"]:
        aid = asset["id"]
        if asset.get("files_root") is None:
            continue
        known.add(asset["slug"])
        archive = asset.get("archive")
        if archive:
            path = incoming / archive["path"]
            if not path.is_file():
                report.error(f"{aid}: archive {archive['path']} is missing")
            elif sha256_file(path) != archive["sha256"]:
                report.error(f"{aid}: archive {archive['path']} does not match its sha256")
        root = incoming / asset["files_root"]
        for f in asset["files"]:
            path = root / f["path"]
            if not path.is_file():
                report.error(f"{aid}: {f['path']} is missing from {root}")
                continue
            if path.stat().st_size != f["bytes"] or sha256_file(path) != f["sha256"]:
                report.error(f"{aid}: {f['path']} does not match its recorded size and sha256")
    if not incoming.is_dir():
        report.error(f"incoming area {incoming} does not exist")
        return
    for entry in sorted(incoming.iterdir()):
        if entry.name not in known:
            report.error(f"incoming/{entry.name} belongs to no package: move it out or package it")


def tracked_files(repo: Path) -> list[str]:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "ls-files", "-z"], capture_output=True, check=True
        ).stdout
        return [p for p in out.decode("utf-8").split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        skip = {".git", ".venv", "var", "Library", "Temp", "node_modules"}
        return [
            p.relative_to(repo).as_posix()
            for p in repo.rglob("*")
            if p.is_file() and not skip.intersection(p.relative_to(repo).parts)
        ]


def audit_repository(manifest: dict[str, Any], repo: Path, report: Report) -> None:
    """No third-party asset bytes in the repository unless owned or admitted."""
    scan = manifest["repository_scan"]
    exts = {e.lower() for e in scan["asset_extensions"]}
    allowed = set(scan["allowed_paths"])
    # An asset's repository copy (for example its catalogue folder in the v2 Unity project) counts
    # only once the operator has admitted it.
    prefixes = tuple(
        a["repo_prefix"].rstrip("/") + "/"
        for a in manifest["assets"]
        if a.get("repo_prefix") and a.get("status") == "admitted"
    )
    for path in tracked_files(repo):
        if Path(path).suffix.lower() not in exts or path in allowed:
            continue
        if prefixes and path.startswith(prefixes):
            continue
        # UnityProjectV3 carries a byte-identical copy of the frozen V2 template under
        # Assets/SceneLabV2.  It is not a new admission: accept it only while the source file
        # exists and has exactly the same bytes, so a local edit cannot hide behind this rule.
        if path.startswith("UnityProjectV3/Assets/SceneLabV2/"):
            source = "UnityProjectV2/" + path.removeprefix("UnityProjectV3/")
            source_path = repo / source
            mirror_path = repo / path
            if source_path.is_file() and sha256_file(source_path) == sha256_file(mirror_path):
                continue
            report.error(f"repository file {path} differs from its frozen V2 source {source}")
            continue
        report.error(f"repository file {path} is asset bytes that no admitted record covers")


def audit(
    manifest: dict[str, Any],
    *,
    assets_dir: Path = ASSETS_DIR,
    repo: Path = REPO,
    incoming: Path | None = None,
) -> Report:
    report = Report()
    audit_policy(manifest, report)
    audit_licence_texts(manifest, assets_dir, report)
    audit_files(manifest, report)
    audit_needs(manifest, report)
    audit_admission(manifest, report)
    audit_repository(manifest, repo, report)
    if incoming is not None:
        audit_incoming(manifest, incoming, report)
    return report


# ---------------------------------------------------------------------------------------------
# Rendering


def _cell(value: Any) -> str:
    if value is None or value == "" or value == []:
        return "n/a"
    return str(value).replace("|", "\\|").replace("\n", " ")


def _size(value: list[float] | None) -> str:
    return " x ".join(f"{v:g}" for v in value) if value else ""


def _bytes(n: int) -> str:
    return f"{n:,}"


def _package_name(asset: dict[str, Any]) -> str:
    return f"{asset['id']}-{asset['slug']}.md"


def render_package(asset: dict[str, Any], manifest: dict[str, Any]) -> str:
    lic = asset["licence"]
    licences = manifest["licences"]
    src = asset["source"]
    adm = asset["admission"]
    lines = [
        f"# {asset['id']} {asset['name']}",
        "",
        "Rendered from [`catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by "
        "`scripts/stage3_assets.py render`; edit the manifest, not this page.",
        "",
        f"**Status: {asset['status']}.** Prepared by {manifest['prepared_by']} on "
        f"{manifest['prepared_at']}. Nothing counts as admitted until the operator signs the block "
        "at the end (DEC-35).",
        "",
        f"- **Recommendation:** {asset.get('recommendation', 'n/a')}",
        f"- **Priority:** {asset.get('priority', 'n/a')}",
        f"- **Kind:** {asset['kind']}",
        "",
        "## Source",
        "",
        "| Field | Value |",
        "|---|---|",
    ]
    for key in (
        "kind",
        "page_url",
        "store_reference",
        "repository",
        "branch",
        "version",
        "commit",
        "download_url",
        "api_info_url",
        "api_files_url",
        "api_info_sha256",
        "api_files_sha256",
        "authors",
        "api_polycount",
        "api_dimensions_mm",
        "retrieved_at",
        "retrieved_by",
    ):
        if key in src and src[key] not in (None, ""):
            value = src[key]
            if isinstance(value, dict):
                value = ", ".join(value)
            lines.append(f"| {key} | {_cell(value)} |")
    archive = asset.get("archive")
    if archive:
        lines.append(f"| archive | `{archive['name']}` |")
        lines.append(f"| archive bytes | {_bytes(archive['bytes'])} |")
        lines.append(f"| archive sha256 | `{archive['sha256']}` |")
        lines.append(f"| archive file count | {archive['file_count']} |")
    if asset.get("files_root"):
        lines.append(f"| local copy | `{manifest['incoming_root']}/{asset['files_root']}/` |")
    lines += ["", "## Licence", "", "| Field | Value |", "|---|---|"]
    lines.append(f"| SPDX | {lic['spdx']} |")
    lines.append(f"| tier | {lic['tier']} |")
    for key in ("statement", "legal_text"):
        ref = lic.get(key)
        if ref and not (key == "legal_text" and ref == lic.get("statement")):
            rec = licences[ref]
            lines.append(
                f"| {key.replace('_', ' ')} | [{rec['file']}](../{rec['file']}) "
                f"from {_cell(rec['source_url'])}, retrieved {rec['retrieved_at']} |"
            )
            lines.append(
                f"| {key.replace('_', ' ')} sha256 (as fetched) | `{rec['source_sha256']}` |"
            )
            if rec["repo_sha256"] != rec["source_sha256"]:
                lines.append(
                    f"| {key.replace('_', ' ')} sha256 (repository copy, LF) | `{rec['repo_sha256']}` |"
                )
    lines.append(f"| redistribution | {_cell(lic.get('redistribution'))} |")
    lines.append(f"| AI-input restriction | {_cell(lic.get('ai_input_restriction'))} |")
    lines.append(f"| attribution required | {_cell(lic.get('attribution_required'))} |")
    lines += ["", "## Use", ""]
    for use in asset.get("use", []):
        lines.append(f"- `{use['family']}`: {use['role']}")
    lines.append(
        f"- Needs filled: {', '.join(asset.get('needs', [])) or 'n/a'} ([needs](../needs.md))"
    )
    lines += ["", "## Gates", "", asset.get("gates_summary") or "n/a", ""]
    for heading, key in (
        ("Facts read from the files", "facts_from_files"),
        ("Import notes for E2", "import_notes"),
        ("Alternatives", "alternatives"),
    ):
        items = asset.get(key) or []
        if items:
            lines += [f"## {heading}", ""] + [f"- {item}" for item in items] + [""]
    files = asset.get("files", [])
    lines += ["## Files", ""]
    if files:
        imported = [f for f in files if f["import"]]
        total = sum(f["bytes"] for f in imported)
        lines += [
            f"{len(files)} files listed; {len(imported)} to import ({_bytes(total)} bytes).",
            "",
            "| Path | Role | Import | Bytes | sha256 | Triangles | Native size | Texture px |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for f in files:
            px = f.get("texture_px")
            lines.append(
                f"| `{f['path']}` | {f['role']} | {'yes' if f['import'] else 'no'} | "
                f"{_bytes(f['bytes'])} | `{f['sha256']}` | {f.get('tris', '')} | "
                f"{_size(f.get('native_size_xyz'))} | {'x'.join(map(str, px)) if px else ''} |"
            )
        for f in files:
            if f.get("waiver"):
                lines += ["", f"**Waiver for `{f['path']}`:** {f['waiver']}"]
    else:
        lines.append("No file downloaded by the lane (operator step).")
    lines += ["", f"**Not imported:** {asset.get('not_imported') or 'n/a'}", ""]
    lines += ["## Attribution", "", asset.get("attribution") or "None required.", ""]
    questions = asset.get("open_questions") or []
    lines += ["## Open licence questions", ""]
    lines += [f"- {q}" for q in questions] if questions else ["None."]
    lines += [
        "",
        "## Operator admission",
        "",
        "Fill in the asset's `admission` record in the manifest (decision `admitted` or `rejected`, "
        "your name, the date, and a note), set `status` to the same word, re-run `render` and the "
        "audit, and commit. An admitted asset's files are then copied read-only to "
        f"`/data/scenelab-assets/admitted/{asset['slug']}/` for E2.",
        "",
        f"- Decision: {adm['decision'] or '(not yet decided)'}",
        f"- Operator: {adm['operator'] or ''}",
        f"- Date: {adm['date'] or ''}",
        f"- Note: {adm['note'] or ''}",
        "",
    ]
    return "\n".join(lines)


def render_index(manifest: dict[str, Any]) -> str:
    lines = [
        "# Stage 3 asset admission packages",
        "",
        "Rendered from [`../catalogue_manifest_draft.json`](../catalogue_manifest_draft.json) by "
        "`scripts/stage3_assets.py render`. See the [folder README](../README.md) for the policy, "
        "the workflow and what the operator decides.",
        "",
        "| Package | Kind | Licence | Tier | Use | Recommendation | Status | Decision |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for asset in manifest["assets"]:
        fams = sorted({u["family"] for u in asset.get("use", [])})
        lines.append(
            f"| [{asset['id']} {_cell(asset['name'])}]({_package_name(asset)}) | {asset['kind']} | "
            f"{asset['licence']['spdx']} | {asset['licence']['tier']} | {', '.join(fams)} | "
            f"{_cell(asset.get('recommendation'))} | {asset['status']} | "
            f"{asset['admission']['decision'] or 'pending'} |"
        )
    lines.append("")
    return "\n".join(lines)


def render_needs(manifest: dict[str, Any]) -> str:
    names = {a["id"]: a for a in manifest["assets"]}
    lines = [
        "# Stage 3 asset needs",
        "",
        "Derived from the plan (05 sections 4 to 7, 03 section 11, 07 section 3.5) and confirmed with "
        "the E2 lane on 2026-10-15. Rendered from "
        "[`catalogue_manifest_draft.json`](catalogue_manifest_draft.json); every need has a package "
        "or a stated gap (the audit checks this).",
        "",
        "| Need | What | Plan | Family | Filled by | Gap or owned | E2 |",
        "|---|---|---|---|---|---|---|",
    ]
    for need in manifest["needs"]:
        filled = ", ".join(
            f"[{i}](packages/{_package_name(names[i])})" for i in need["filled_by"] if i in names
        )
        lines.append(
            f"| {need['id']} | {_cell(need['need'])} | {_cell(need['plan_ref'])} | {need['family']} | "
            f"{filled or 'n/a'} | {_cell(need.get('gap'))} | {_cell(need.get('e2'))} |"
        )
    lines += ["", "## Owned (no third-party asset)", "", "| What | Family | Why |", "|---|---|---|"]
    for item in manifest["owned"]:
        lines.append(f"| {_cell(item['what'])} | {item['family']} | {_cell(item['why'])} |")
    lines += ["", "## Tooling (recorded, not catalogue assets)", ""]
    lines += ["| Tool | Version | Licence | Use |", "|---|---|---|---|"]
    for tool in manifest["tooling"]:
        lines.append(
            f"| {_cell(tool['name'])} | {_cell(tool['version'])} | {_cell(tool['spdx'])} | "
            f"{_cell(tool['use'])} |"
        )
    lines += ["", "## Considered and not packaged", "", "| What | Where | Why |", "|---|---|---|"]
    for item in manifest["considered_not_packaged"]:
        lines.append(f"| {_cell(item['what'])} | {_cell(item['where'])} | {_cell(item['why'])} |")
    lines += ["", "## Excluded sources (no bytes fetched)", "", "| Source | Why |", "|---|---|"]
    for item in manifest["excluded_sources"]:
        lines.append(f"| {_cell(item['source'])} | {_cell(item['why'])} |")
    lines.append("")
    return "\n".join(lines)


def render_attribution(manifest: dict[str, Any]) -> str:
    lines = [
        "# Attribution (draft)",
        "",
        "Rendered from [`catalogue_manifest_draft.json`](catalogue_manifest_draft.json). Lists every "
        "prepared package that is not rejected; trim it to the admitted assets at the catalogue freeze. "
        "Licence texts are in [`LICENSES/`](LICENSES/).",
        "",
    ]
    for asset in manifest["assets"]:
        if asset["status"] == "rejected" or not asset.get("attribution"):
            continue
        lines.append(f"- **{asset['id']}** {asset['attribution']}")
    if any(
        a["source"]["kind"] == "polyhaven" and a["status"] != "rejected" for a in manifest["assets"]
    ):
        lines += [
            "",
            "Powered by Poly Haven (https://polyhaven.com): the lane retrieved these assets through the "
            "live Poly Haven API, whose terms (2.5) ask for this credit.",
        ]
    lines.append("")
    return "\n".join(lines)


def rendered_pages(manifest: dict[str, Any], assets_dir: Path = ASSETS_DIR) -> dict[Path, str]:
    pages = {
        assets_dir / "packages" / _package_name(a): render_package(a, manifest)
        for a in manifest["assets"]
    }
    pages[assets_dir / "packages" / "README.md"] = render_index(manifest)
    pages[assets_dir / "needs.md"] = render_needs(manifest)
    pages[assets_dir / "ATTRIBUTION.md"] = render_attribution(manifest)
    return pages


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_audit = sub.add_parser("audit", help="licence audit of the manifest draft")
    p_audit.add_argument(
        "--incoming",
        nargs="?",
        const="",
        default=None,
        help="also verify the downloaded bytes (default: the manifest's incoming_root)",
    )
    p_audit.add_argument("--json", help="write the report as JSON to this path")
    p_render = sub.add_parser("render", help="render the package pages from the manifest")
    p_render.add_argument("--check", action="store_true", help="exit 1 if a page is stale")
    args = parser.parse_args(argv)
    manifest = load_manifest()

    if args.command == "render":
        stale = []
        for path, text in rendered_pages(manifest).items():
            if args.check:
                if not path.is_file() or path.read_text(encoding="utf-8") != text:
                    stale.append(path.relative_to(REPO).as_posix())
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
        if stale:
            print("stale (run: python scripts/stage3_assets.py render):", *stale, sep="\n  ")
            return 1
        return 0

    incoming = None
    if args.incoming is not None:
        incoming = Path(args.incoming or manifest["incoming_root"])
    report = audit(manifest, incoming=incoming)
    for message in report.warnings:
        print(f"warning: {message}")
    for message in report.errors:
        print(f"ERROR: {message}")
    tiers = sorted({a["licence"]["tier"] for a in manifest["assets"]})
    print(
        f"{len(manifest['assets'])} packages, tiers {tiers}, {len(manifest['licences'])} licence texts, "
        f"incoming {'verified' if incoming else 'not checked'}: "
        f"{len(report.errors)} errors, {len(report.warnings)} warnings"
    )
    if args.json:
        Path(args.json).write_text(
            json.dumps({"errors": report.errors, "warnings": report.warnings}, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
