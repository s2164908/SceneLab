#!/bin/bash
# Reference script (optional): rebuild the redress branches of delivery v1 in a clone of the old repository.
#   apply/apply.sh <repo> [rc3|site|both] [worktree-parent]
# For each branch: checks the patch files against SHA256SUMS, creates a local branch and worktree at the binding base
# commit, applies the series with git am --keep-non-patch, checks HEAD^{tree} after every patch against MANIFEST.json,
# then installs the A02 files exactly as MANIFEST.json "a02_install" says (sha256 checked before and after the copy,
# the generated A02.meta written from its inline content). Nothing is pushed. Needs git, python3, sha256sum.
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
REPO=$(cd "$1" && pwd)
WHICH=${2:-both}
PARENT=${3:-$(dirname "$REPO")}
cd "$HERE" && sha256sum -c --quiet SHA256SUMS
for NAME in rc3 site; do
  [ "$WHICH" = both ] || [ "$WHICH" = "$NAME" ] || continue
  python3 - "$HERE" "$REPO" "$PARENT" "$NAME" <<'PY'
import hashlib, json, os, shutil, subprocess, sys
here, repo, parent, name = sys.argv[1:5]
m = json.load(open(os.path.join(here, "MANIFEST.json")))
b = m["branches"][name]
target = os.path.join(parent, os.path.basename(repo) + f"-redress-{name}-v1")
def git(*a, cwd=repo):
    return subprocess.run(["git", "-C", cwd, *a], check=True, capture_output=True, text=True).stdout.strip()
if git("rev-parse", b["base_commit"] + "^{commit}") != b["base_commit"]:
    sys.exit(f"{name}: base {b['base_commit']} missing")
git("worktree", "add", "-b", b["name"] + "-v1", target, b["base_commit"])
for p in b["patches"]:
    subprocess.run(["git", "-C", target, "am", "--keep-non-patch", os.path.join(here, p["file"])], check=True)
    tree = git("rev-parse", "HEAD^{tree}", cwd=target)
    if tree != p["result_tree"]:
        sys.exit(f"{name}: patch {p['n']} tree {tree} != {p['result_tree']}")
if git("rev-parse", "HEAD^{tree}", cwd=target) != b["final_tree"]:
    sys.exit(f"{name}: final tree mismatch")
a = m["a02_install"]
def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()
if sha(a["hash_record"]) != a["hash_record_sha256"]:
    sys.exit("A02 hash record changed")
dest = os.path.join(target, a["target_dir"])
os.makedirs(dest, exist_ok=True)
for f in a["files"]:
    src = os.path.join(a["source_root"], f["source"])
    if sha(src) != f["sha256"]:
        sys.exit(f"A02 source sha256 mismatch: {src}")
    shutil.copyfile(src, os.path.join(dest, f["target"]))
    if sha(os.path.join(dest, f["target"])) != f["sha256"]:
        sys.exit(f"A02 copy sha256 mismatch: {f['target']}")
for g in a["generated"]:
    path = os.path.join(target, g["target"])
    with open(path, "w", encoding="utf-8", newline="") as out:
        out.write(g["content_utf8"])
    if sha(path) != g["sha256"]:
        sys.exit(f"generated file sha256 mismatch: {g['target']}")
extra = set(os.listdir(dest)) - {f["target"] for f in a["files"]}
if extra:
    sys.exit(f"unexpected files in {dest}: {sorted(extra)}")
print(json.dumps({"branch": name, "worktree": target, "tree": b["final_tree"],
                  "expected_template_sha256": b["template_sha256"]["redress"]}, indent=1))
PY
done
