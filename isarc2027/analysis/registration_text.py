"""Pure readers of the registered Markdown texts shared by the supplement's coverage matrix (S15,
``supplement/render.py``) and the taxonomy export (``analysis/export_taxonomy.py``): the failure classes F1-F13 and X
of WP1-operators-v1 §3 with their English names, and the check table of WP2-checks-v1 §2 (each added check's matrix
cell).  Moved here from ``supplement/render.py`` (A2, rewrite v5) so that the analysis package does not import the
supplement; the renderer imports them back and turns ``RegistrationTextError`` into its own ``RenderError``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final


class RegistrationTextError(ValueError):
    """A registered text does not have the section, class, row or label a reader expects."""


# The classes and their definitions are WP1-operators-v1 §3 (F1-F13 and the X class, in Chinese); the English names
# are a translation, each used only if the registered Chinese name is the one beside it.
FAILURE_CLASS_NAMES: Final = {
    "F1": ("危险源缺失", "hazard missing"),
    "F2": ("危险源位置或参数不对", "hazard in the wrong place or with wrong parameters"),
    "F3": ("机器人或危险不在画面里", "robot or hazard not in view"),
    "F4": ("停车过晚、间距不足", "stops too late, gap too short"),
    "F5": ("伪造不支持的动作", "faked unsupported action"),
    "F6": ("简化场景（尺寸）", "simplified scene (sizes)"),
    "F7": ("简化场景（物理参数）", "simplified scene (physics parameters)"),
    "F8": ("悬浮、无支撑部件", "floating, unsupported parts"),
    "F9": ("驶出车行道", "off the carriageway"),
    "F10": ("对照不安全或不是最小对照", "unsafe or non-minimal control"),
    "F11": ("危险解除后不恢复", "no resume after the hazard clears"),
    "F12": ("物体类别不对", "wrong object class"),
    "F13": ("验证器误报", "verifier false alarm"),
    "X": ("F1–F13 以外的工地规则违反", "a site rule broken outside F1–F13"),
}
# The class whose "checks" are the equivalent operators (WP1-operators-v1 §5: equivalent mutants test false alarms).
FALSE_ALARM_CLASS: Final = "F13"
# A check row of WP2-checks-v1 §2 may mark its matrix cell for one kind of robot ("这一格对人形标「明确不覆盖」");
# QUALIFIED_CHECKS: the rows that must carry one (W2-REACH: humanoids not covered).
QUALIFIED_CHECKS: Final = ("W2-REACH",)


def md_cells(line: str) -> list[str]:
    """The cells of one Markdown table row (``|`` inside backticks or escaped as ``\\|`` does not split)."""
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    cells, buf, code = [], [], False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line) and line[i + 1] == "|":
            buf.append("\\|")
            i += 2
            continue
        if ch == "`":
            code = not code
        if ch == "|" and not code:
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def registered_section(md: str, number: str, what: str) -> str:
    """The part of a registered text under the heading ``## <number>. ...`` through the next ``## `` heading."""
    m = re.search(rf"^## {re.escape(number)}\. .*?(?=^## |\Z)", md, flags=re.M | re.S)
    if m is None:
        raise RegistrationTextError(f"{what}: no section {number}")
    return m.group(0)


@dataclass(frozen=True)
class FailureClass:
    id: str
    name_zh: str
    name_en: str
    behaviour: bool  # the note in §3: an error of behaviour or verdict, not of the scene


def failure_classes(md: str) -> list[FailureClass]:
    """F1-F13 and X of WP1-operators-v1 §3, in order, with their English names (FAILURE_CLASS_NAMES)."""
    sec = registered_section(md, "3", "WP1-operators-v1")
    found = {m.group(1): m.group(2) for m in re.finditer(r"^- (F\d+) ([^：\n]+)：", sec, flags=re.M)}
    x = re.search(r"^\*\*X 类（[^）]*）：(.+?)。\*\*", sec, flags=re.M)
    note = re.search(r"^C 的附注：((?:F\d+[、，和]?)+)\s*讲的是", sec, flags=re.M)
    if x is None:
        raise RegistrationTextError("WP1-operators-v1 §3: no X class")
    found["X"] = x.group(1)
    behaviour = set(re.findall(r"F\d+", note.group(1))) if note else set()
    if set(found) != set(FAILURE_CLASS_NAMES):
        missing = sorted(set(FAILURE_CLASS_NAMES) ^ set(found))
        raise RegistrationTextError(f"WP1-operators-v1 §3: the classes differ from F1-F13 and X: {missing}")
    out = []
    for cid, (zh, en) in FAILURE_CLASS_NAMES.items():
        if found[cid] != zh:
            raise RegistrationTextError(f"WP1-operators-v1 §3: {cid} is {found[cid]!r}, the translation is of {zh!r}")
        out.append(FailureClass(cid, zh, en, cid in behaviour))
    return out


@dataclass(frozen=True)
class Wp2Registration:
    cells: dict[str, tuple[str, ...]]  # check -> the classes of its matrix cell, in table order
    mutants_only: tuple[str, ...]  # classes with no new check, left to the WP1 mutants
    human_review: tuple[str, ...]  # classes the WP10 review answers (W2-VIS not built)
    human_review_label: str  # what the W2-VIS paragraph says the matrix cell is marked (in Chinese, as registered)
    qualifiers: dict[str, tuple[str, str]]  # check -> (who, mark) of "这一格对<who>标「<mark>」" in its row


def wp2_registration(md: str) -> Wp2Registration:
    """The check table of WP2-checks-v1 §2 (check -> matrix cell), its "no new check" line and the W2-VIS paragraph."""
    sec = registered_section(md, "2", "WP2-checks-v1")
    cells: dict[str, tuple[str, ...]] = {}
    qualifiers: dict[str, tuple[str, str]] = {}
    for line in sec.splitlines():
        if line.startswith("| W2-"):
            row = md_cells(line)
            cells[row[0].split()[0]] = tuple(re.findall(r"F\d+", row[1]))
            q = re.search(r"这一格对(\S+?)标「([^」]+)」", row[2] if len(row) > 2 else "")
            if q:
                qualifiers[row[0].split()[0]] = (q.group(1), q.group(2))
    for check in QUALIFIED_CHECKS:
        if check in cells and check not in qualifiers:
            raise RegistrationTextError(f"WP2-checks-v1 §2: the {check} row has no qualifier of its matrix cell "
                                        "(这一格对…标「…」)")
    only = re.search(r"^\*\*不新加检查、只靠 WP1 变异验证的格：\*\*(.+)$", sec, flags=re.M)
    vis = re.search(r"^\*\*W2-VIS：\*\*(.+)$", sec, flags=re.M)
    human = tuple(re.findall(r"(F\d+) 这一格由 WP10", vis.group(1))) if vis else ()
    label = re.search(r"矩阵里标「([^」]+)」", vis.group(1)) if vis else None
    if not cells or only is None:
        raise RegistrationTextError("WP2-checks-v1 §2: no check table or no 'no new check' line")
    if not human:
        raise RegistrationTextError("WP2-checks-v1 §2: the W2-VIS paragraph names no class for the human review")
    if cells.get("W2-VIS") != human:
        raise RegistrationTextError(f"WP2-checks-v1 §2: W2-VIS's cell {cells.get('W2-VIS')} is not the human "
                                    f"review's {human}")
    if label is None:
        raise RegistrationTextError("WP2-checks-v1 §2: the W2-VIS paragraph does not say how the matrix marks the cell")
    return Wp2Registration(cells, tuple(re.findall(r"F\d+", only.group(1))), human, label.group(1), qualifiers)


# ---------------------------------------------------------------------------------------------------------------------
# The registered operator mappings (wp1_operators.json, wp1_operator_checks_v3.json, wp1_operator_checks_v2.json,
# eval_v4_check_ids_v2.json) and, per failure class, the added (WP2) checks they and WP2-checks-v1 §2 give it.  Shared
# by the supplement's S15 and the taxonomy export (Table 1), so both read the same derivation.


@dataclass(frozen=True)
class OperatorMappings:
    operators: dict[str, dict]  # operator id -> its wp1_operators.json entry, in registry order
    v3: dict[str, list[dict]]  # operator id -> its wp1_operator_checks_v3.json rows (one per placement)
    v2: dict[str, dict]  # operator id -> its wp1_operator_checks_v2.json row
    membership: dict[str, tuple[str, ...]]  # added check -> its second-implementation ids (wp2_membership)
    owner: dict[str, str]  # second-implementation id -> the added check it belongs to

    def added_checks(self, operator_id: str) -> list[str]:
        """The added checks (registered ids) that own the ids listed for the operator (``augmented_wp2``)."""
        return sorted({self.owner[cid] for cid in self.v2[operator_id]["augmented_wp2"]})


def operator_mappings(operators: dict, checks_v3: dict, checks_v2: dict, check_ids: dict, class_ids: list[str],
                      wp2: Wp2Registration) -> OperatorMappings:
    """The mappings indexed by operator, after checking that they fit together: an operator's class and ground truth
    agree (equivalent iff class "none"), its v3 rows are its placements, it has a v2 row whose second-implementation
    ids exist and whose added-check ids belong to an added check; every added check with ids has a row in the §2
    table, and every §2 cell names only classes F1-F13 and X."""
    ids = {cid for layer in check_ids["layers"].values() for cid in layer}
    membership = {k: tuple(v) for k, v in check_ids["wp2_membership"].items() if isinstance(v, list)}
    owner = {cid: check for check, members in membership.items() for cid in members}
    ops = {o["operator_id"]: o for o in operators["operators"]}
    v2 = {row["operator_id"]: row for row in checks_v2["rows"]}
    v3: dict[str, list[dict]] = {}
    for row in checks_v3["rows"]:
        v3.setdefault(row["operator_id"], []).append(row)
    for oid, op in ops.items():
        equivalent = op["ground_truth"] == "equivalent"
        if equivalent != (op["failure_class"] == "none") or (not equivalent and op["failure_class"] not in class_ids):
            raise RegistrationTextError(f"operator {oid}: class {op['failure_class']!r} with ground truth "
                                        f"{op['ground_truth']!r}")
        if oid not in v2:
            raise RegistrationTextError(f"operator {oid}: no row in wp1_operator_checks_v2.json")
        if sorted(r_["placement"] for r_ in v3.get(oid, ())) != sorted(op["placements"]):
            raise RegistrationTextError(f"operator {oid}: the rows of wp1_operator_checks_v3.json are not its "
                                        "placements")
    for oid, row in v2.items():
        if oid not in ops:
            raise RegistrationTextError(f"wp1_operator_checks_v2.json: operator {oid} is not in wp1_operators.json")
        for cid in row["eval_v4"]:
            if cid.split("@")[0] not in ids:
                raise RegistrationTextError(f"operator {oid}: eval_v4 id {cid} is not in eval_v4_check_ids_v2.json")
        for cid in row["augmented_wp2"]:
            if cid not in owner:
                raise RegistrationTextError(f"operator {oid}: augmented id {cid} belongs to no WP2 check "
                                            "(wp2_membership)")
    for check in membership:
        if check not in wp2.cells:
            raise RegistrationTextError(f"wp2_membership: {check} has no row in the WP2-checks-v1 §2 table")
    for check, cells in wp2.cells.items():
        if not set(cells) <= set(class_ids):
            raise RegistrationTextError(f"WP2-checks-v1 §2: {check} names a class that is not F1-F13 or X: {cells}")
    return OperatorMappings(ops, v3, v2, membership, owner)


@dataclass(frozen=True)
class ClassCheck:
    check: str
    registered: bool  # the check's matrix cell (WP2-checks-v1 §2) holds the class
    from_operators: bool  # listed for an operator of the class
    tested: bool  # listed for an applicable operator of the class, so a mutant could exercise it

    @property
    def not_applicable_only(self) -> bool:
        """Given only through operators that are not applicable: neither registered for the class nor tested."""
        return self.from_operators and not self.tested and not self.registered


def class_added_checks(class_id: str, cells: dict[str, tuple[str, ...]] | dict[str, list[str]],
                       operator_checks: dict[str, list[str]], operators_of_class: list[str],
                       not_applicable: set[str] | frozenset[str]) -> list[ClassCheck]:
    """The added checks of one class: those whose registered matrix cell holds it (in §2 table order), then those
    listed for its operators (sorted), each once, with where it comes from."""
    registered = [check for check, classes in cells.items() if class_id in classes]
    listed = {c for oid in operators_of_class for c in operator_checks[oid]}
    tested = {c for oid in operators_of_class if oid not in not_applicable for c in operator_checks[oid]}
    order = list(dict.fromkeys([*registered, *sorted(listed)]))
    return [ClassCheck(c, c in registered, c in listed, c in tested) for c in order]
