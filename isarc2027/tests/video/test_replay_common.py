"""replay_common: the environment a Unity child gets (R17) and the shared workspace listing.

Stdlib only, so these run in every environment.
"""

from video import replay_common
from video.replay_common import entries, is_credential, scrubbed_environment

KEPT = {
    "DISPLAY": ":0",
    "XAUTHORITY": "/home/someone/.Xauthority",
    "PATH": "/usr/bin:/bin",
    "HOME": "/home/someone",
    "LANG": "en_AU.UTF-8",
    "HTTPS_PROXY_NOTE": "https://proxy.example.invalid:8080",  # a URL without userinfo
}


def test_scrubbed_environment_drops_every_credential_and_keeps_the_display(planted_secrets):
    SECRETS = planted_secrets
    env = {**SECRETS, **KEPT, "TMPDIR": "/x", "TMP": "/x", "TEMP": "/x"}
    env |= {"SCENELAB_HOME": "/x", "SCENELAB_VAR_DIR": "/x"}
    child, dropped = scrubbed_environment(env)
    assert not set(SECRETS) & set(child)
    assert not {"TMPDIR", "TMP", "TEMP", "SCENELAB_HOME", "SCENELAB_VAR_DIR"} & set(child)
    assert child["DISPLAY"] == ":2" and child["XAUTHORITY"].endswith("/.Xauthority")
    assert child["PATH"] == KEPT["PATH"] and child["HOME"] == KEPT["HOME"]
    assert child["LANG"] == KEPT["LANG"] and "HTTPS_PROXY_NOTE" in child
    assert dropped == sorted(
        set(SECRETS) | {"TMPDIR", "TMP", "TEMP", "SCENELAB_HOME", "SCENELAB_VAR_DIR"}
    )
    assert not any(value in " ".join(dropped) for value in SECRETS.values())  # names, never values
    assert env["ANTHROPIC_API_KEY"] == "sk-fake"  # the input is not changed


def test_is_credential_matches_the_words_anywhere_the_prefixes_and_userinfo_urls():
    for name in (
        "OPENAI_API_KEY",
        "my_api_key",
        "KEYRING_DIR",
        "SCENELAB_OPERATOR_TOKEN",
        "GITHUB_TOKEN_FILE",
        "SEARXNG_SECRET",
        "SMTP_PASSWORD",
        "LDAP_PASSWD",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "POSTGRES_USER",
        "PGHOST",
        "pgpass_file",
        "DATABASE_URL",
        "ANTHROPIC_BASE_URL",  # model endpoints, as before
    ):
        assert is_credential(name, "harmless"), name
    assert is_credential("NOTE", "see ftp://anon:pw@files.example.invalid/x for it")
    for name, value in (("PATH", "/usr/bin"), ("HOME", "/home/x"), ("DISPLAY", ":2")):
        assert not is_credential(name, value)
    assert not is_credential(
        "SITE", "https://example.invalid/a@b"
    )  # an @ after the host is no userinfo
    assert not is_credential("MAILTO", "someone@example.invalid")


def test_scrubbed_environment_keeps_the_worker_lock_holders_variable(planted_secrets):
    # WP10 (Task 2c): the lockrun holds the worker lock and says so; the suite must still see it
    held = {"SCENELAB_WORKER_LOCK_HELD": "isarc27-video:video-wp10-wp1-parent-s31-c7-s11-a1"}
    child, dropped = scrubbed_environment({**planted_secrets, **KEPT, **held})
    assert child["SCENELAB_WORKER_LOCK_HELD"] == held["SCENELAB_WORKER_LOCK_HELD"]
    assert "SCENELAB_WORKER_LOCK_HELD" not in dropped
    assert not is_credential("SCENELAB_WORKER_LOCK_HELD", held["SCENELAB_WORKER_LOCK_HELD"])


def test_entries_lists_a_directory_or_nothing(tmp_path):
    assert entries(tmp_path / "missing") == set()
    (tmp_path / "a").mkdir()
    (tmp_path / "b.txt").write_text("x", encoding="utf-8")
    assert entries(tmp_path) == {"a", "b.txt"}
    assert replay_common.entries is entries


# --- git: one place that runs it (small environment, no optional locks, errors with git's words) ---

import pytest  # noqa: E402


def test_git_environment_is_small_and_takes_no_optional_locks(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-fake")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:fake@h/db")
    monkeypatch.setenv("SOME_OTHER", "x")
    env = replay_common.git_environment()
    assert env["GIT_OPTIONAL_LOCKS"] == "0" and "PATH" in env
    assert not {"ANTHROPIC_API_KEY", "DATABASE_URL", "SOME_OTHER"} & set(env)


def test_run_git_returns_text_or_bytes(tmp_path, make_repo):
    repo = make_repo(tmp_path / "r")
    assert len(replay_common.run_git(repo, "rev-parse", "HEAD")) == 40
    assert replay_common.run_git(repo, "show", "HEAD:a.txt", binary=True) == b"one\n"


def test_run_git_failure_carries_gits_own_message(tmp_path, make_repo):
    repo = make_repo(tmp_path / "r")
    with pytest.raises(replay_common.GitError) as caught:
        replay_common.run_git(repo, "show", "origin/main:data/missing.json")
    message = str(caught.value)
    assert "exit 128" in message and "origin/main" in message
    assert "unknown revision" in message or "bad revision" in message or "invalid object" in message
    assert str(repo) in message


def test_git_head_keeps_its_keys_and_adds_branch_and_remote_on_request(tmp_path, make_repo):
    repo = make_repo(tmp_path / "r")
    plain = replay_common.git_head(repo)
    assert set(plain) == {"repo", "commit", "describe", "dirty"} and plain["dirty"] is False
    assert plain["repo"] == str(repo) and len(plain["commit"]) == 40
    detailed = replay_common.git_head(repo, detail=True)
    assert detailed["branch"] == "main" and detailed["remote_url"] == "git@example.invalid:o/r.git"
    assert {k: detailed[k] for k in plain} == plain


def test_git_head_dirty_counts_untracked_files_only_on_request(tmp_path, make_repo):
    repo = make_repo(tmp_path / "r")
    (repo / "new.py").write_text("x\n", encoding="utf-8")  # code that is in play but not committed
    assert replay_common.git_head(repo)["dirty"] is False  # the replay tools' long-standing meaning
    assert replay_common.git_head(repo, untracked=True)["dirty"] is True
    (repo / "a.txt").write_text("two\n", encoding="utf-8")
    assert replay_common.git_head(repo)["dirty"] is True


def test_git_head_of_a_directory_that_is_not_a_repo_is_empty_not_an_error(tmp_path):
    head = replay_common.git_head(tmp_path, detail=True)
    assert head["commit"] == "" and head["dirty"] is False and head["remote_url"] == ""


def test_write_json_creates_missing_parent_directories(tmp_path, monkeypatch):
    import video.preflight as preflight

    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(tmp_path))
    target = tmp_path / "clips" / "x" / "doc.json"
    replay_common.write_json(target, {"b": 1, "a": [1, 2]})
    assert target.read_text(encoding="utf-8") == '{\n  "a": [\n    1,\n    2\n  ],\n  "b": 1\n}\n'
    assert [p.name for p in target.parent.iterdir()] == ["doc.json"]  # no temporary file left


# --- Lane D's hazard ordinal -> the record's execution index (V3a) ------------------------------

import glob  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

from video.replay_common import (  # noqa: E402
    Refused,
    hazard_record_index,
    require_hazard_execution,
)

RECORDS = Path(__file__).resolve().parents[2] / "data"


def real_record(family, unit):
    return json.loads((RECORDS / family / "records" / f"{unit}.json").read_text(encoding="utf-8"))


def test_the_ordinal_of_a_record_whose_replay_comes_after_the_hazards_is_the_index():
    # two hazards then the replay of the second (the selection's replay_index is 2)
    record = real_record("stage31", "s31-8d523aa7eee1c7374de6")
    assert [e["purpose"] for e in record["executions"]] == ["hazard", "hazard", "replay"]
    assert hazard_record_index(record, 0) == 0 and hazard_record_index(record, 1) == 1
    assert record["selection"]["replay_index"] == 2
    with pytest.raises(Refused, match="2 hazard execution.*no hazard ordinal 2"):
        hazard_record_index(record, 2)  # index 2 is the replay: the third hazard does not exist


def test_the_ordinal_of_four_hazards_and_of_a_site_record():
    four = real_record("stage31", "s31-1d4d71be4274eb2932d2")
    assert [hazard_record_index(four, k) for k in range(4)] == [0, 1, 2, 3]
    with pytest.raises(Refused, match="no hazard ordinal 4"):
        hazard_record_index(four, 4)
    site = real_record("site", "s31-ca9d95d8b280d9877704")
    assert [e["purpose"] for e in site["executions"]] == ["hazard", "replay"]
    assert hazard_record_index(site, 0) == 0
    with pytest.raises(Refused, match="1 hazard execution.*no hazard ordinal 1"):
        hazard_record_index(site, 1)


def test_an_ordinal_out_of_range_names_the_record_and_what_it_holds():
    record = real_record("stage31", "s31-2e823d012c095684ce6c")
    with pytest.raises(Refused, match=r"s31-2e823d012c095684ce6c has 1 hazard execution\(s\) among \['hazard'\]"):
        hazard_record_index(record, 1)
    with pytest.raises(Refused, match="no hazard ordinal 0"):
        hazard_record_index({"run_id": "empty", "executions": []}, 0)
    with pytest.raises(Refused, match="no hazard ordinal 0"):
        hazard_record_index({"run_id": "none"}, 0)


@pytest.mark.parametrize("k", [-1, True, 1.0, "0", None])
def test_an_ordinal_that_is_not_a_non_negative_int_is_refused(k):
    record = real_record("stage31", "s31-8d523aa7eee1c7374de6")
    with pytest.raises(Refused, match="not a non-negative integer"):
        hazard_record_index(record, k)


def test_a_hazard_that_does_not_come_first_is_found_by_ordinal_not_by_position():
    record = {"run_id": "r", "executions": [{"purpose": "replay"}, {"purpose": "hazard"}, {"purpose": "hazard"}]}
    assert hazard_record_index(record, 0) == 1 and hazard_record_index(record, 1) == 2
    with pytest.raises(Refused, match="no hazard ordinal 2"):
        hazard_record_index(record, 2)


def test_an_index_that_is_not_a_hazard_is_refused():
    record = real_record("stage31", "s31-8d523aa7eee1c7374de6")
    assert require_hazard_execution(record, 0) == 0 and require_hazard_execution(record, 1) == 1
    with pytest.raises(Refused, match="execution 2 has purpose 'replay', not 'hazard'"):
        require_hazard_execution(record, 2)
    for bad in (3, -1, True, "0", None):
        with pytest.raises(Refused, match="has no execution"):
            require_hazard_execution(record, bad)
    odd = {"run_id": "r", "executions": [{"purpose": None}, {}, "x"]}
    for index in (0, 1, 2):
        with pytest.raises(Refused, match="not 'hazard'"):
            require_hazard_execution(odd, index)


def test_every_real_record_maps_each_ordinal_to_a_hazard_in_record_order():
    paths = sorted(glob.glob(str(RECORDS / "stage31" / "records" / "*.json")) + glob.glob(str(RECORDS / "site" / "records" / "*.json")))
    assert len(paths) >= 100
    for path in paths:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
        purposes = [e.get("purpose") for e in record["executions"]]
        mapped = [hazard_record_index(record, k) for k in range(purposes.count("hazard"))]
        assert mapped == [i for i, p in enumerate(purposes) if p == "hazard"], path
        with pytest.raises(Refused):
            hazard_record_index(record, purposes.count("hazard"))
