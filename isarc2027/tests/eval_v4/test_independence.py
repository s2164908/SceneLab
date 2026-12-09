"""eval_v4 must be an independent implementation: nothing from scenelab or verify_v3."""

import ast
import subprocess
import sys
from pathlib import Path

import eval_v4

PACKAGE_DIR = Path(eval_v4.__file__).resolve().parent
SOURCES = sorted(p for p in PACKAGE_DIR.rglob("*.py") if "__pycache__" not in p.parts)


def imported_modules(tree: ast.AST) -> list[str]:
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names.append(module)
            names += [f"{module}.{alias.name}" for alias in node.names]
    return names


def test_sources_found():
    assert PACKAGE_DIR / "__init__.py" in SOURCES


def test_no_scenelab_or_verify_v3_imports():
    bad = []
    for path in SOURCES:
        for name in imported_modules(ast.parse(path.read_text(encoding="utf-8"))):
            if name.split(".")[0] == "scenelab" or "verify_v3" in name:
                bad.append(f"{path.name}: {name}")
    assert bad == []


def test_no_old_repository_path_in_source():
    marker = "SceneLab-" + "isarc27"
    assert [p.name for p in SOURCES if marker in p.read_text(encoding="utf-8")] == []


def test_the_scanner_catches_a_planted_import():
    tree = ast.parse("import scenelab.x\nfrom scenelab import y\nfrom a import verify_v3\n")
    names = imported_modules(tree)
    assert "scenelab.x" in names and "scenelab" in names and "a.verify_v3" in names


def test_importing_every_submodule_loads_no_scenelab():
    code = (
        "import importlib, pkgutil, sys, eval_v4\n"
        "for m in pkgutil.walk_packages(eval_v4.__path__, 'eval_v4.'):\n"
        "    importlib.import_module(m.name)\n"
        "bad = [k for k in sys.modules if k.split('.')[0].startswith('scenelab') or 'verify_v3' in k]\n"
        "print(bad)\n"
        "sys.exit(1 if bad else 0)\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          cwd=PACKAGE_DIR.parent)
    assert done.returncode == 0, done.stdout + done.stderr



def test_no_dynamic_reference_to_the_old_code():
    # importlib or __import__ with a string would slip past the AST import scan
    markers = ("scenelab", "verify_v3", "scenelab_isarc27")
    # The one exception (Task 9): DESIGN 2.2 names the output key `adjudication.verify_v3`; adjudicate.py writes it once,
    # as this exact line, and nowhere else may the name appear.
    allowed = {"adjudicate.py": '\nV3_KEY = "verify_v3"  # the DESIGN 2.2 output key (adjudication.<key>); the only place '
                                'this name is written\n'}
    hits = []
    for p in SOURCES:
        text = p.read_text(encoding="utf-8")
        if p.name in allowed:
            assert text.count(allowed[p.name]) == 1, p.name
            text = text.replace(allowed[p.name], "\n")
        if any(m in text.lower() for m in markers):
            hits.append(p.name)
    assert hits == []


def test_no_module_reads_the_receipt_start_poses():
    # PM R171: start poses come from the telemetry only; the receipt field start_poses_after_perturbation is wrong for a
    # class of articulated bodies and no eval_v4 file may name it (nor read episode_receipt.json at all)
    files = [p for p in PACKAGE_DIR.rglob("*") if p.suffix in (".py", ".json")]
    assert files
    assert [p.name for p in files if "start_poses_after_perturbation" in p.read_text(encoding="utf-8")] == []
    readers = [p.name for p in files if p.suffix == ".py" and "episode_receipt" in p.read_text(encoding="utf-8")]
    assert readers in ([], ["evidence.py"])  # evidence.py only names it among the files it does not read
    assert "episode_receipt" not in Path(PACKAGE_DIR / "evidence.py").read_text(encoding="utf-8").split('"""', 2)[2]


def test_no_module_reads_the_perturbed_humanoid_distances():
    # PM R172: for walking humanoids metrics.json lateral_deviation_m / distance_m and humanoid_steps' distance_m carry a
    # constant perturbation offset; lateral deviation and distance walked come from the telemetry. Only evidence.py may
    # name metrics.json (among the files it does not read) and parse humanoid_steps.jsonl; no other module uses them.
    files = [p for p in PACKAGE_DIR.rglob("*") if p.suffix in (".py", ".json") and p.name != "evidence.py"]
    assert files
    for marker in ("metrics.json", "lateral_deviation_m", "humanoid_steps"):
        assert [p.name for p in files if marker in p.read_text(encoding="utf-8")] == [], marker
