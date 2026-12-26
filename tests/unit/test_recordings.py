"""Archived recordings (scripts/experiment/recordings.py, D73): a block of live-model
runs too large to review file by file is one release archive plus a manifest and a
summary in the repository. These tests pack real committed runs and then try what an
archive, a manifest or a recording must not get past the script.
"""

import base64
import gzip
import http.client
import importlib.util
import io
import json
import shutil
import socket
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

import pytest

from tests import _claude_cli as cli
from tests import _secret_scan

_ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "recordings", _ROOT / "scripts" / "experiment" / "recordings.py"
)
rec = importlib.util.module_from_spec(_SPEC)
sys.modules["recordings"] = rec
_SPEC.loader.exec_module(rec)

_REAL_RUNS = _ROOT / "scripts/experiment/runs/claude-e2e"
_SOURCE = _REAL_RUNS / "counted-2026-10-27-toolboxes"
report = rec.claude_e2e_report
_KEY = base64.b64encode(b"aBcDeFgHiJkLmNoPqRsT:uVwXyZ0123456789AbCdEf").decode()
_ENV = {"KIBANA_TEST_API_KEY": _KEY}


@pytest.fixture(autouse=True)
def _the_real_runs_stay_as_they_are(tmp_path, monkeypatch):
    """`pack` and `rewrite` write to RUNS, and a file left there looks like a recording."""
    before = sorted(p.name for p in _REAL_RUNS.iterdir())
    monkeypatch.setattr(rec, "RUNS", tmp_path / "no-runs")
    yield
    assert sorted(p.name for p in _REAL_RUNS.iterdir()) == before, (
        f"the test wrote to {_REAL_RUNS}: delete what it left there"
    )


@pytest.fixture
def block(tmp_path):
    """Two committed runs as a block of their own, outside the repository."""
    target = tmp_path / "block-a"
    target.mkdir()
    rows = []
    for run in sorted(p for p in _SOURCE.iterdir() if p.is_dir())[:2]:
        shutil.copytree(run, target / run.name)
        rows.append(_edit_record(target / run.name, block="block-a"))
    _write_rows(target, rows)
    return target


def _write_rows(block, rows):
    (block / "runs.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))


def _edit_record(run_dir, **changes):
    path = run_dir / "record.json"
    record = json.loads(path.read_text()) | changes
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def _change_first(block, **changes):
    """Change a record and its row in runs.jsonl alike, so only the change can be refused."""
    first = _runs(block)[0]
    _edit_record(first, **changes)
    _write_rows(block, [json.loads((d / "record.json").read_text()) for d in _runs(block)])


def _runs(block):
    return sorted(p for p in block.iterdir() if p.is_dir())


def _add_event(block, event):
    path = _runs(block)[0] / "transcript.jsonl"
    path.write_text(path.read_text() + (event if isinstance(event, str) else json.dumps(event)) + "\n")


def _pack(block, tmp_path, environ=_ENV):
    return rec.pack(block, tmp_path / "out", tmp_path / "repo", environ=environ, env_files=())


def _refused(block, tmp_path, *words, environ=_ENV):
    with pytest.raises(rec.Refused) as e:
        _pack(block, tmp_path, environ)
    for word in words:
        assert word in str(e.value)
    assert not (tmp_path / "out").exists(), "a refused block leaves no archive to upload"
    assert not (tmp_path / "repo").exists()
    return str(e.value)


# --- pack, then check -------------------------------------------------------


def test_a_packed_block_checks_and_leaves_only_two_text_files_in_the_repository(block, tmp_path):
    archive, manifest = _pack(block, tmp_path)
    folder = manifest.parent
    assert sorted(p.name for p in folder.iterdir()) == ["SUMMARY.md", "recording.json"]
    data = json.loads(manifest.read_text())
    assert data["runs"] == 2 and data["tag"] == "recording-block-a"
    assert (data["valid"], data["passed"], data["files"]) == (2, 2, 7)
    records = [json.loads((d / "record.json").read_text()) for d in _runs(block)]
    assert data["models"] == ["claude-haiku-5-5"]
    assert data["tasks"] == sorted({r["task"] for r in records})
    assert data["first_start"] == records[0]["ts_start"] and data["last_end"] == records[1]["ts_end"]
    assert data["url"] == (
        "https://github.com/pedro-angel/mcp-for-kibana/releases/download/"
        "recording-block-a/block-a.tar.gz"
    )
    rec.check(manifest, archive)


def test_the_summary_says_where_the_records_are(block, tmp_path):
    _, manifest = _pack(block, tmp_path)
    text = (manifest.parent / "SUMMARY.md").read_text()
    assert "https://github.com/pedro-angel/mcp-for-kibana/releases/download/" in text
    assert "in this directory" not in text
    assert "not read by a reviewer" in text
    assert "the pre-registration is" not in text, "a full block has tasks that were not registered"
    assert "which of them were pre-registered" in text


def test_packing_the_same_block_twice_gives_the_same_bytes(block, tmp_path):
    one, _ = _pack(block, tmp_path)
    for path in block.rglob("*"):
        path.touch()
    two, _ = rec.pack(block, tmp_path / "out2", tmp_path / "repo2", environ=_ENV, env_files=())
    assert one.read_bytes() == two.read_bytes()


def test_every_committed_block_of_today_would_be_accepted():
    """What the refusals cost: none of the runs recorded so far is refused, not even those
    recorded before `parse_stream` gave `tool_inputs`."""
    listed = subprocess.run(  # git, because a local `make test-e2e` writes to this folder too
        ["git", "-C", str(_ROOT), "ls-files", "scripts/experiment/runs/claude-e2e/*/record.json"],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    allowed, runs = rec.allowed_keys(), [(_ROOT / path).parent for path in listed]
    assert len({run.parent for run in runs}) >= 10
    for run in runs:
        rec._check_run(run, allowed, {}, new=False)


def test_no_allowed_key_is_one_that_holds_a_credential():
    whole, text = _secret_scan.seeded_secret_keys()
    named = _secret_scan._KNOWN_SECRET_KEYS | _secret_scan._KNOWN_TEXT_KEYS | whole | text
    assert not {k.lower() for k in rec.allowed_keys()} & named


def test_a_failed_task_and_a_failed_tool_call_are_no_reason_to_refuse_a_block(block, tmp_path):
    """No run recorded so far has either, so the committed blocks do not show it."""
    _change_first(block, passed=False, first_missing="s2_panel")
    _add_event(block, {"type": "user", "tool_use_result": "Error: no such panel"})
    data = json.loads(_pack(block, tmp_path)[1].read_text())
    assert (data["valid"], data["passed"]) == (2, 1)


def test_the_key_list_is_sorted_and_names_a_key_once():
    listed = json.loads(rec.KEYS.read_text())
    assert set(listed) == {"text", "no_text", "ids"}
    assert all(keys == sorted(set(keys)) for keys in (listed["text"], listed["no_text"]))
    parents = [key for keys in listed["ids"].values() for key in keys]
    assert len(parents) == len(set(parents)) and set(parents) <= set(listed["no_text"])
    assert not set(listed["text"]) & set(listed["no_text"])


# --- what pack refuses ------------------------------------------------------


@pytest.mark.parametrize(
    "event",
    [
        {"type": "system", "account_mail": "x"},
        {"type": "user", "message": {"content": [{"content": json.dumps({"account_mail": 1})}]}},
        {"type": "user", "message": {"content": [{"content": [{"text": '  {"account_mail": 1}'}]}]}},
    ],
    ids=["event", "json in a string", "deeper, after a space"],
)
def test_a_key_outside_the_allowlist_is_refused(block, tmp_path, event):
    _add_event(block, event)
    _refused(block, tmp_path, "account_mail", "recording_keys.json")


@pytest.mark.parametrize(
    "event",
    [
        {"type": "user", "result": '{"id": "x", "account_mail": "some'},
        {"type": "user", "result": 'The answer was {"id": "x", "account_mail": 1}'},
        {"type": "user", "result": json.dumps(json.dumps({"account_mail": 1}) + " cut")},
    ],
    ids=["cut off", "after text", "quoted twice"],
)
def test_a_key_in_quoted_json_that_does_not_parse_is_refused(block, tmp_path, event):
    _add_event(block, event)
    _refused(block, tmp_path, "account_mail")


@pytest.mark.parametrize("key", ["user", "runs_remaining", "input_tokens", "toolu_01ABC"])
def test_text_under_a_key_that_is_not_listed_for_text_is_refused(block, tmp_path, key):
    _add_event(block, {"type": "system", key: ["some name"]})
    message = _refused(block, tmp_path, key)
    assert "some name" not in message


_IDS = {
    "wire_tool_inputs": "toolu_01SepVRSp8kMJLNjgj53eMsH",
    "panels_before": "7adfa750-4c81-11e8-b3d7-01146121b73d",
    "modelUsage": "claude-haiku-5-5[1m]",
    "model_usage_since_last_result": "claude-haiku-5-5",
}


def test_an_id_is_a_key_only_under_the_keys_listed_for_that_kind_of_id(block, tmp_path):
    _add_event(block, {"type": "user", **{key: {name: {}} for key, name in _IDS.items()}})
    _pack(block, tmp_path)


@pytest.mark.parametrize("name", sorted(set(_IDS.values())))
@pytest.mark.parametrize(
    "event",
    [
        lambda name: {name: 1},
        lambda name: {"usage": {name: 1}},
        lambda name: {"result": json.dumps({name: 1})},
        lambda name: {"result": f'The answer was {{"{name}": 1}}'},
        lambda name: {key: {name: {}} for key, other in _IDS.items() if other[:4] != name[:4]},
    ],
    ids=["event", "object", "json in a string", "after text", "under the key of another kind"],
)
def test_an_id_as_a_key_anywhere_else_is_refused(block, tmp_path, name, event):
    _add_event(block, {"type": "user"} | event(name))
    _refused(block, tmp_path, name, "recording_keys.json")


@pytest.mark.parametrize(
    "members",
    [{"user": 0, "owner": "cases"}, {"user": None, "owner": None}],
    ids=["a count and the Cases app", "null"],
)
def test_user_is_a_count_and_owner_is_the_cases_app(block, tmp_path, members):
    _add_event(block, {"type": "user", "message": members, "result": json.dumps(members)})
    _pack(block, tmp_path)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("user", {"name": "some name"}),
        ("user", [{"name": "some name"}]),
        ("user", {}),
        ("user", True),
        ("user", -1),
        ("user", 1.5),
        ("user", "3"),
        ("owner", ""),
        ("owner", "case"),
        ("owner", "some name"),
        ("owner", "cases of some name"),
        ("owner", ["cases"]),
        ("owner", {"name": "some name"}),
        ("owner", 7),
    ],
)
@pytest.mark.parametrize(
    "event",
    [
        lambda member: member,
        lambda member: {"result": json.dumps(member)},
        lambda member: {"result": f"The answer was {json.dumps(member)}"},
        lambda member: {"result": json.dumps(member | {"title": "x"})[:-4]},
        lambda member: {"result": json.dumps(json.dumps(member)) + " cut"},
    ],
    ids=["event", "json in a string", "after text", "cut off later", "quoted twice"],
)
def test_any_other_value_of_user_or_owner_is_refused(block, tmp_path, key, value, event):
    _add_event(block, {"type": "user"} | event({key: value}))
    message = _refused(block, tmp_path, key, "transcript.jsonl")
    assert "some name" not in message


@pytest.mark.parametrize("quotes", [0, 1, 2])
@pytest.mark.parametrize("member", [{"user": 12}, {"user": None}, {"owner": "cases"}, {"owner": None}])
def test_a_text_may_be_cut_off_anywhere_in_a_good_value_of_user_or_owner(member, quotes):
    allowed = rec.allowed_keys()
    text = json.dumps(member | {"title": "x"}, indent=1)
    for _ in range(quotes):
        text = json.dumps(text)
    start = text.index(next(iter(member)))
    for end in range(start, len(text) + 1):
        rec._check_json({"result": "It was " + text[:end]}, "x", allowed, {})


@pytest.mark.parametrize("line", ['{"owner": "some na', '{"owner": "casesx', '{"result": "{\\"owner\\": \\"some na',
                                  '{"result": "{\\"owner\\": \\"some name\\", \\"ti',
                                  '{"owner": "case", "type": "us', '{"type": ["owner", "x"], "user": "c'])
def test_a_cut_off_line_keeps_the_check_of_user_and_owner(line):
    allowed = rec.allowed_keys()
    with pytest.raises(rec.Refused, match="something other than"):
        value = rec.parse_cut_off(line, "x", allowed)
        rec._check_json(value, "x", allowed | {"user": True}, {})


@pytest.mark.parametrize("key", ["cwd", "original_cwd"])
def test_a_working_folder_that_is_not_the_temporary_one_is_refused(block, tmp_path, key):
    _add_event(block, {"type": "system", key: "/srv/someone/work"})
    _refused(block, tmp_path, key, "temporary")


def test_a_transcript_line_that_is_not_an_object_is_refused(block, tmp_path):
    _add_event(block, '"some words"')
    _refused(block, tmp_path, "object")


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\x85"])
def test_a_line_separator_inside_a_json_string_does_not_end_the_line(block, tmp_path, separator):
    """The CLI writes these characters as they are, and str.splitlines() splits at them."""
    _add_event(block, json.dumps({"type": "user", "result": f"a{separator}b"}, ensure_ascii=False))
    _pack(block, tmp_path)


def test_a_key_given_twice_is_refused(block, tmp_path):
    _add_event(block, '{"type": "system", "type": "user"}')
    _refused(block, tmp_path, "twice")


@pytest.mark.parametrize(
    "secret",
    [
        base64.b64encode(b"zzzzzzzzzzzzzzzzzzzz:yyyyyyyyyyyyyyyyyyyyyy").decode(),
        "Authorization: ApiKey c29tZXRoaW5nLXRoYXQtaXMtYS1rZXk6eA",
        "sk-ant-api03-" + "a" * 40,
        "ghp_" + "a" * 36,
        "github_pat_" + "a" * 40,
        "hcaik_" + "a" * 58,
        "hcxmk_" + "a" * 58,
        "-----BEGIN RSA PRIVATE " + "KEY-----",
        "someone@example.org",
        "/Users/someone/projects",
        "/home/someone/projects",
    ],
)
def test_a_known_form_of_secret_or_identity_is_refused_without_printing_it(block, tmp_path, secret):
    _add_event(block, {"type": "user", "result": f"see {secret} here"})
    assert secret not in _refused(block, tmp_path, "transcript.jsonl")


def test_letters_that_cannot_be_base64_are_no_key(block, tmp_path):
    _add_event(block, {"type": "user", "result": "a" * 41})
    _pack(block, tmp_path)


def test_a_secret_hidden_by_json_escapes_is_refused(block, tmp_path):
    escaped = "".join(f"\\u{ord(c):04x}" for c in "ghp_" + "a" * 36)
    _add_event(block, f'{{"type": "user", "result": "{escaped}"}}')
    _refused(block, tmp_path, "transcript.jsonl")


@pytest.mark.parametrize("value", [_KEY, "uVwXyZ0123456789AbCdEf"], ids=["key", "its secret half"])
def test_the_key_of_the_runs_is_refused(block, tmp_path, value):
    _add_event(block, {"type": "user", "result": f"x{value}x"})
    assert value not in _refused(block, tmp_path, "KIBANA_TEST_API_KEY")


def test_any_credential_of_the_shell_is_refused(block, tmp_path):
    _add_event(block, {"type": "user", "result": "the plain-looking-value"})
    env = _ENV | {"SOME_API_TOKEN": "plain-looking-value"}
    _refused(block, tmp_path, "SOME_API_TOKEN", environ=env)


def test_the_value_of_a_header_is_looked_for_on_its_own(block, tmp_path):
    _add_event(block, {"type": "user", "result": "the plain-looking-value"})
    env = _ENV | {"OTEL_EXPORTER_OTLP_HEADERS": "x-one=1,x-team=plain-looking-value"}
    _refused(block, tmp_path, "OTEL_EXPORTER_OTLP_HEADERS", environ=env)


def test_the_key_of_the_runs_is_known_when_another_variable_holds_it_too(block, tmp_path):
    archive, _ = _pack(block, tmp_path, _ENV | {"OTHER_API_KEY": _KEY})
    assert archive.exists()


def test_a_key_of_the_runs_too_short_to_look_for_is_not_known(block, tmp_path):
    _refused(block, tmp_path, "is not known", environ={"KIBANA_TEST_API_KEY": "short"})


def test_packing_needs_the_key_of_the_runs(block, tmp_path):
    _refused(block, tmp_path, "KIBANA_TEST_API_KEY", "before", environ={})


def test_the_key_is_read_from_the_seed_file(block, tmp_path):
    seed = tmp_path / "seed"
    seed.write_text(
        "# KIBANA_TEST_API_KEY=not-this-one\n\nKIBANA_URL=http://localhost:5601\n"
        f"KIBANA_TEST_API_KEY='{_KEY}'\n"
    )
    found = rec.known_secrets({"SHORT_KEY": "short"}, (tmp_path / "no such file", seed))
    assert found == dict.fromkeys(
        [_KEY, "aBcDeFgHiJkLmNoPqRsT", "uVwXyZ0123456789AbCdEf"], "KIBANA_TEST_API_KEY"
    )


def test_a_number_that_the_transcript_does_not_give_is_refused(block, tmp_path):
    _change_first(block, total_cost_usd=0.0001)
    _refused(block, tmp_path, "total_cost_usd", "transcript")


@pytest.mark.parametrize(
    "changes",
    [{"valid": False}, {"timed_out": True, "has_result": True, "valid": "yes"}, {"passed": 1},
     {"passed": None}],
    ids=["a valid run", "not a boolean", "passed as a number", "no score"],
)
def test_a_result_that_does_not_follow_from_the_record_is_refused(block, tmp_path, changes):
    _change_first(block, **changes)
    _refused(block, tmp_path, "valid" if "valid" in changes else "passed")


# A run the harness could not finish: the CLI never started, or its score failed.
_NEVER_STARTED = {"harness_error": "FileNotFoundError('claude')", "valid": False, "passed": False}


def _never_started(block, **changes):
    first = _runs(block)[0]
    path = first / "record.json"
    record = json.loads(path.read_text())
    for key in [*cli.parse_stream(""), "key_in_transcript", "timed_out", "session_cost_usd"]:
        record.pop(key, None)
    path.write_text(json.dumps(record | _NEVER_STARTED | changes, indent=2, sort_keys=True) + "\n")
    (first / "transcript.jsonl").write_text("")
    _change_first(block)


def test_a_run_that_never_started_is_packed_and_counts_for_nothing(block, tmp_path):
    _never_started(block)
    data = json.loads(_pack(block, tmp_path)[1].read_text())
    assert (data["runs"], data["valid"], data["passed"]) == (2, 1, 1)


@pytest.mark.parametrize(
    "changes",
    [{"valid": True}, {"valid": True, "passed": True}, {"passed": True}, {"total_cost_usd": 0.0001},
     {"n_tool_calls": 3}, {"key_in_transcript": True}],
    ids=lambda c: "+".join(c),
)
def test_a_run_that_never_started_can_claim_no_result(block, tmp_path, changes):
    _never_started(block, **changes)
    _refused(block, tmp_path, list(changes)[-1] if "valid" not in changes else "valid")


def test_a_run_without_a_transcript_needs_a_harness_error(block, tmp_path):
    _never_started(block, harness_error=None)
    _refused(block, tmp_path, "key_in_transcript")


def test_a_run_that_does_not_count_does_not_count_as_passed(block, tmp_path):
    """The CLI ended without a result, and the objects it left in Kibana were right."""
    first = _runs(block)[0]
    path = first / "transcript.jsonl"
    kept = [x for x in path.read_text().split("\n") if '"type":"result"' not in x]
    path.write_text("\n".join(kept))
    _change_first(block, **cli.parse_stream(path.read_text()), valid=False, passed=True)
    data = json.loads(_pack(block, tmp_path)[1].read_text())
    assert (data["valid"], data["passed"]) == (1, 1)


def test_a_run_whose_score_failed_is_packed_with_its_numbers(block, tmp_path):
    _change_first(block, **_NEVER_STARTED)
    data = json.loads(_pack(block, tmp_path)[1].read_text())
    assert (data["runs"], data["valid"], data["passed"]) == (2, 1, 1)


@pytest.mark.parametrize(
    "changes",
    [{"valid": True}, {"passed": True}, {"total_cost_usd": 0.0001}, {"key_in_transcript": True},
     {"key_in_transcript": None}],
    ids=lambda c: next(iter(c)),
)
def test_a_run_whose_score_failed_keeps_every_check(block, tmp_path, changes):
    _change_first(block, **(_NEVER_STARTED | changes))
    _refused(block, tmp_path, next(iter(changes)))


@pytest.mark.parametrize("key", ["total_cost_usd", "key_in_transcript"])
def test_a_harness_error_is_no_reason_to_leave_out_a_number_of_a_recorded_run(block, tmp_path, key):
    first = _runs(block)[0]
    record = json.loads((first / "record.json").read_text()) | _NEVER_STARTED
    del record[key]
    (first / "record.json").write_text(json.dumps(record))
    _change_first(block)
    _refused(block, tmp_path, key)


def test_a_record_of_another_run_is_refused(block, tmp_path):
    _edit_record(_runs(block)[0], run_id=_runs(block)[1].name)
    _refused(block, tmp_path, "not the record of this run")


def test_a_record_of_another_block_is_refused(block, tmp_path):
    _edit_record(_runs(block)[0], block="block-b")
    _change_first(block)
    _refused(block, tmp_path, "not recorded as part of block")


@pytest.mark.parametrize(
    "changes", [{"task": {}}, {"model_requested": None}, {"wall_s": [1]}], ids=["task", "model", "time"]
)
def test_a_record_the_summary_cannot_be_written_from_is_refused(block, tmp_path, changes):
    _change_first(block, **changes)
    _refused(block, tmp_path, "missing or of another type")


def test_a_record_without_its_task_is_refused(block, tmp_path):
    path = _runs(block)[0] / "record.json"
    record = json.loads(path.read_text())
    del record["task"]
    path.write_text(json.dumps(record))
    _change_first(block)
    _refused(block, tmp_path, "'task'", "missing or of another type")


def test_an_event_of_another_shape_is_refused(block, tmp_path):
    _add_event(block, {"type": "assistant", "message": "text"})
    _refused(block, tmp_path, "missing or of another type")


def test_a_run_without_its_prompt_is_refused(block, tmp_path):
    (_runs(block)[0] / "prompt.txt").unlink()
    _refused(block, tmp_path, "has no prompt.txt")


def test_a_file_that_is_not_text_is_refused(block, tmp_path):
    (_runs(block)[0] / "prompt.txt").write_bytes(b"\xff\xfe")
    _refused(block, tmp_path, "UTF-8")


def test_a_folder_the_harness_does_not_write_is_refused(block, tmp_path):
    (block / "notes").mkdir()
    _refused(block, tmp_path, "notes")


@pytest.mark.parametrize("text", [None, "", "[]\n"], ids=["none", "empty", "not a record"])
def test_a_block_without_its_index_is_refused(block, tmp_path, text):
    if text is None:
        (block / "runs.jsonl").unlink()
    else:
        (block / "runs.jsonl").write_text(text)
    _refused(block, tmp_path, "runs.jsonl does not list")


def test_an_empty_block_is_refused(tmp_path):
    (tmp_path / "block-a").mkdir()
    (tmp_path / "block-a" / "runs.jsonl").write_text("")
    _refused(tmp_path / "block-a", tmp_path, "runs.jsonl")


def test_a_prompt_that_is_not_the_recorded_one_is_refused(block, tmp_path):
    (_runs(block)[0] / "prompt.txt").write_text("another prompt\n")
    _refused(block, tmp_path, "prompt.txt")


def test_a_row_that_is_not_its_record_is_refused(block, tmp_path):
    _edit_record(_runs(block)[0], passed=False)
    _refused(block, tmp_path, "runs.jsonl")


def test_a_run_left_out_of_the_index_is_refused(block, tmp_path):
    _write_rows(block, [json.loads((_runs(block)[0] / "record.json").read_text())])
    _refused(block, tmp_path, "runs.jsonl")


def test_a_run_whose_output_held_the_key_is_refused(block, tmp_path):
    _change_first(block, key_in_transcript=True, valid=False)
    _refused(block, tmp_path, "key_in_transcript")


def test_error_output_of_the_cli_is_refused_with_the_way_out(block, tmp_path):
    """It is free text that no key describes, and no run recorded so far has any."""
    (_runs(block)[0] / "stderr.txt").write_text("a warning\n")
    _refused(block, tmp_path, "stderr.txt", "delete")


def test_a_value_of_another_json_type_is_not_the_same(block, tmp_path):
    _change_first(block, has_result=1)
    _refused(block, tmp_path, "has_result")


def test_a_row_with_another_json_type_is_not_its_record(block, tmp_path):
    rows = [json.loads((d / "record.json").read_text()) for d in _runs(block)]
    rows[0]["passed"] = 1
    _write_rows(block, rows)
    _refused(block, tmp_path, "runs.jsonl")


@pytest.mark.parametrize("name", ["notes.md", "telemetry.jsonl.gz", "run.sh"])
def test_a_file_the_harness_does_not_write_is_refused(block, tmp_path, name):
    (_runs(block)[0] / name).write_text("x")
    _refused(block, tmp_path, name)


def test_a_symlink_is_refused(block, tmp_path):
    prompt = _runs(block)[0] / "prompt.txt"
    prompt.rename(tmp_path / "prompt.txt")
    prompt.symlink_to(tmp_path / "prompt.txt")
    _refused(block, tmp_path, "prompt.txt", "regular file")


_EVENT = '{"type": "user", "message": {"content": [{"text": "a \\u00e9 \\"b\\"", "is_error": false}]}, "owner": "cases", "user": 10, "uuid": "x"}'


def test_a_line_cut_off_anywhere_is_accepted_when_the_time_limit_stopped_the_run(block, tmp_path):
    json.loads(_EVENT)
    allowed = rec.allowed_keys()
    for end in range(1, len(_EVENT)):
        rec._check_json(rec.parse_cut_off(_EVENT[:end], "x", allowed), "x", allowed, {})
    _add_event(block, _EVENT[:40])
    _refused(block, tmp_path, "not JSON")
    _change_first(block, timed_out=True)
    _pack(block, tmp_path)


@pytest.mark.parametrize(
    ("line", "word"),
    [
        ("some words", "not JSON"),
        ('{"type": "user"} some words', "not JSON"),
        ('{"type": "user"} abc', "not JSON"),
        ('{"type": "user"}}', "not JSON"),
        ('{"type": some words', "not JSON"),
        ('["some words', "not JSON"),
        ('{"account_mail": "x', "account_mail"),
        ('{"type": "user", "account_mail', "account_mail"),
        ('{"type": "user", "result": "{\\"account_mail\\": 1', "account_mail"),
        ('{"user": "some words', "user"),
    ],
)
def test_the_last_line_of_a_run_that_timed_out_keeps_the_key_check(block, tmp_path, line, word):
    _change_first(block, timed_out=True)
    _add_event(block, line)
    _refused(block, tmp_path, word)


@pytest.mark.parametrize(("parent", "key"), _IDS.items())
def test_a_line_may_be_cut_off_inside_a_key_that_is_an_id(parent, key):
    allowed = rec.allowed_keys()
    line = json.dumps({"type": "user", parent: {key: {}}})
    for end in range(line.index(key) + 1, len(line)):
        rec._check_json(rec.parse_cut_off(line[:end], "x", allowed), "x", allowed, {})


@pytest.mark.parametrize(
    "line",
    [
        '{"type": "user", "claude-some-na',
        '{"type": "user", "usage": {"claude-some-na',
        '{"type": "user", "modelUsage": {}, "claude-some-na',
        '{"type": "user", "modelUsage": {"claude-haiku-5-5": {"claude-some-na',
        '{"type": "user", "result": ["modelUsage", {"claude-some-na',
        '{"type": "user", "wire_tool_inputs": {"claude-some-na',
    ],
)
def test_a_cut_off_id_is_refused_where_a_whole_one_is(line):
    allowed = rec.allowed_keys()
    with pytest.raises(rec.Refused, match=r"claude-some-na.*recording_keys\.json|recording_keys\.json.*claude-some-na"):
        rec._check_json(rec.parse_cut_off(line, "x", allowed), "x", allowed, {})


@pytest.mark.parametrize(
    ("line", "word"),
    [('{"type": "user", "type": "use', "twice"), ('{"type": ' + "[" * 200_000, "nested")],
    ids=["a key twice", "too deep"],
)
def test_a_cut_off_line_is_refused_for_what_a_whole_one_is(line, word):
    with pytest.raises(rec.Refused, match=word):
        rec.parse_cut_off(line, "x", rec.allowed_keys())


def test_only_the_last_line_may_be_cut_off(block, tmp_path):
    _change_first(block, timed_out=True)
    _add_event(block, _EVENT[:40])
    _add_event(block, {"type": "system"})
    _refused(block, tmp_path, "not JSON")


def test_a_socket_is_refused(block, tmp_path, monkeypatch):
    (_runs(block)[0] / "prompt.txt").unlink()
    monkeypatch.chdir(_runs(block)[0])  # a socket's address has to be short
    with socket.socket(socket.AF_UNIX) as made:
        made.bind("prompt.txt")
        _refused(block, tmp_path, "prompt.txt", "regular file")


def test_a_block_inside_the_repository_is_refused(tmp_path):
    with pytest.raises(rec.Refused, match="CLAUDE_E2E_OUT"):
        rec.pack(_SOURCE, tmp_path / "out", tmp_path / "repo", environ=_ENV, env_files=())


def test_an_archive_folder_inside_the_repository_or_the_block_is_refused(block, tmp_path):
    for out in (_ROOT / "build" / "x", block / "out", block):
        with pytest.raises(rec.Refused, match="outside the repository"):
            rec.pack(block, out, tmp_path / "repo", environ=_ENV, env_files=())
        assert not (out / "block-a.tar.gz").exists()


def test_an_archive_folder_that_cannot_be_made_leaves_nothing_behind(
    block, tmp_path, monkeypatch, capsys
):
    (tmp_path / "file").write_text("")
    monkeypatch.setattr(rec, "known_secrets", lambda *a: {})
    assert _main(monkeypatch, "pack", block, tmp_path / "file" / "out") == 1
    assert "refused: " in capsys.readouterr().err
    assert not rec.RUNS.exists(), "an empty block folder would refuse the next pack"


@pytest.mark.parametrize("again", ["archive", "manifest"])
def test_nothing_that_was_packed_before_is_overwritten(block, tmp_path, again):
    archive, manifest = _pack(block, tmp_path)
    before = archive.read_bytes(), manifest.read_text()
    out, runs = ("out", "repo2") if again == "archive" else ("out2", "repo")
    with pytest.raises(rec.Refused, match="exists already"):
        rec.pack(block, tmp_path / out, tmp_path / runs, environ=_ENV, env_files=())
    assert (archive.read_bytes(), manifest.read_text()) == before
    assert not (tmp_path / "out2").exists() and not (tmp_path / "repo2").exists()


@pytest.mark.parametrize("name", ["v1.2.3", "a b", "..", "A", "x;y", "a" * 81])
def test_a_block_name_that_does_not_fit_a_tag_is_refused(block, tmp_path, name):
    renamed = block.rename(block.parent / name) if name != ".." else Path("..")
    with pytest.raises(rec.Refused, match="block name"):
        rec.pack(renamed, tmp_path / "out", tmp_path / "repo", environ=_ENV, env_files=())


def _main(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["recordings.py", *map(str, args)])
    return rec.main()


def test_the_pack_command_reads_the_stack_key_and_prints_the_next_step(
    block, tmp_path, monkeypatch, capsys
):
    """All of it as the maintainer runs it, in a repository of its own."""
    root = tmp_path / "root"
    (root / "elastic-start-local").mkdir(parents=True)
    monkeypatch.setattr(rec, "ROOT", root)
    monkeypatch.setattr(rec, "RUNS", root / "runs")
    monkeypatch.setattr(rec.os, "environ", {})
    assert _main(monkeypatch, "pack", block, tmp_path / "out") == 1
    assert "refused: the Kibana key" in capsys.readouterr().err
    (root / "elastic-start-local" / ".env.seed").write_text(f"KIBANA_TEST_API_KEY={_KEY}\n")
    assert _main(monkeypatch, "pack", block, tmp_path / "out") == 0
    out = capsys.readouterr().out
    assert rec.release_commands(tmp_path / "out" / "block-a.tar.gz", "block-a") in out
    assert _KEY not in out
    assert sorted(p.name for p in (root / "runs" / "block-a").iterdir()) == [
        "SUMMARY.md", "recording.json"
    ]


# --- lines a reviewer can read ------------------------------------------------


def _longest(text):
    return max(len(line.encode("utf-16-le")) // 2 for line in text.split("\n"))


def _fold(monkeypatch, block):
    monkeypatch.setattr(rec, "known_secrets", lambda *a: {})
    return _main(monkeypatch, "fold", block)


@pytest.mark.parametrize(
    "text",
    ["", "{}", "x" * 1000, "x" * 1001, "x" * 5000 + "\n" + "y" * 1999 + "\n", "\U0001f600" * 3000,
     "a\n\n" + "\u2028" * 1500 + "\n"],
)
def test_folding_gives_short_lines_and_loses_nothing(text):
    folded = cli.fold(text)
    assert cli.unfold(folded) == text
    assert _longest(folded) <= cli.MAX_LINE
    assert cli.fold(folded) == folded


def test_text_that_could_not_be_unfolded_is_not_folded():
    with pytest.raises(ValueError, match="tab"):
        cli.fold("{}\n\t" + "x" * 3000)


def test_a_folded_block_is_the_same_recording(block, tmp_path, monkeypatch, capsys):
    before = {p: p.read_text() for p in block.rglob("*") if p.is_file()}
    records = report.load(block)
    assert max(map(_longest, before.values())) > cli.MAX_LINE
    assert _fold(monkeypatch, block) == 0
    assert str(block) in capsys.readouterr().out
    for path, text in before.items():
        folded = path.read_text()
        assert _longest(folded) <= cli.MAX_LINE and cli.unfold(folded) == text, path
    assert report.load(block) == records
    for run in _runs(block):
        rec._check_run(run, rec.allowed_keys(), {}, new=True)
    after = {p: p.read_text() for p in before}
    assert _fold(monkeypatch, block) == 0
    assert {p: p.read_text() for p in before} == after, "folding twice changes nothing"


def test_an_event_that_starts_with_a_tab_is_refused(block, monkeypatch, capsys):
    """JSON allows it, but the tab marks a cut: the event would be joined to the one before."""
    path = _runs(block)[0] / "transcript.jsonl"
    before = path.read_text().replace("\n{", "\n\t{", 1)
    path.write_text(before)
    assert _fold(monkeypatch, block) == 1
    assert "transcript" in capsys.readouterr().err
    assert path.read_text() == before


def test_a_block_is_checked_before_it_is_folded(block, monkeypatch, capsys):
    """Afterwards a credential could be split over two lines, where no other scan finds it."""
    _add_event(block, {"type": "user", "result": "x" * 960 + " ghp_" + "a" * 36})
    before = (_runs(block)[0] / "transcript.jsonl").read_text()
    assert _fold(monkeypatch, block) == 1
    assert "GitHub token" in capsys.readouterr().err
    assert (_runs(block)[0] / "transcript.jsonl").read_text() == before


def test_a_credential_split_by_folding_is_found(block):
    path = _runs(block)[0] / "transcript.jsonl"
    event = json.dumps({"type": "user", "result": "x" * 960 + " ghp_" + "a" * 36 + " y" * 999})
    path.write_text(cli.fold(path.read_text() + event + "\n"))
    assert "ghp_" + "a" * 36 not in path.read_text()
    with pytest.raises(rec.Refused, match="GitHub token"):
        rec._check_run(path.parent, rec.allowed_keys(), {}, new=True)


def test_a_block_with_its_summary_is_refused_with_the_fix(block, monkeypatch, capsys):
    """`fold` does not check the summary, so it is written after it, from the checked runs."""
    (block / "SUMMARY.md").write_text("# block\n")
    before = (_runs(block)[0] / "transcript.jsonl").read_text()
    assert _fold(monkeypatch, block) == 1
    err = capsys.readouterr().err
    assert "SUMMARY.md" in err and "delete" in err and "claude_e2e_report.py" in err
    assert (_runs(block)[0] / "transcript.jsonl").read_text() == before


def test_text_that_still_looks_cut_after_joining_is_refused(block, monkeypatch, capsys):
    path = _runs(block)[0] / "transcript.jsonl"
    before = path.read_text().replace("\n{", "\n\n\t\t{", 1)
    path.write_text(before)
    assert _fold(monkeypatch, block) == 1
    assert "tab" in capsys.readouterr().err
    assert path.read_text() == before


def test_a_block_too_large_to_review_as_text_is_not_folded(block, monkeypatch, capsys):
    monkeypatch.setattr(rec, "MAX_TEXT_RUNS", 1)
    assert _fold(monkeypatch, block) == 1
    assert "pack" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "data", "word"),
    [
        ("runs/claude-e2e/x/r/transcript.jsonl", b"{}\n" + b"x" * 2001, "fold"),
        ("runs/efficiency/x/record.json", "\U0001f600".encode() * 1001, "2000"),
        ("runs/claude-e2e/x/telemetry.jsonl.gz", gzip.compress(b"x"), "not text"),
        ("runs/claude-e2e/x/SUMMARY.md", b"x" * 2000 + b"\n" + b"y" * 2000, None),
        ("runs/claude-e2e/x/deleted.json", None, None),
        ("local_run.py", b"x" * 3000, None),
    ],
    ids=["long", "counted as the reviewer's tool does", "binary", "short", "deleted", "no run data"],
)
def test_changed_run_data_has_lines_a_reviewer_can_read(
    tmp_path, monkeypatch, capsys, name, data, word
):
    """Only what a change touches: the runs committed before this rule have longer lines."""
    monkeypatch.setattr(rec, "ROOT", tmp_path)
    path = f"scripts/experiment/{name}"
    (tmp_path / path).parent.mkdir(parents=True)
    if data is not None:
        (tmp_path / path).write_bytes(data)
    monkeypatch.setattr(rec, "_changed_since", lambda commit: [path])
    assert _main(monkeypatch, "check", "--changed-since", "x") == (1 if word else 0)
    err = capsys.readouterr().err
    assert (word in err and path in err) if word else not err


@pytest.mark.parametrize(
    ("name", "folds"),
    [
        ("claude-e2e/x/r/transcript.jsonl", True),
        ("claude-e2e/x/runs.jsonl", True),
        ("claude-e2e/x/r/prompt.txt", False),
        ("claude-e2e/x/recording.json", False),
        ("claude-e2e/x/SUMMARY.md", False),
        ("efficiency/x/record.json", False),
    ],
)
def test_a_long_line_names_only_a_fix_that_works(tmp_path, monkeypatch, name, folds):
    monkeypatch.setattr(rec, "ROOT", tmp_path)
    path = f"scripts/experiment/runs/{name}"
    (tmp_path / path).parent.mkdir(parents=True)
    (tmp_path / path).write_text("x" * 2001)
    with pytest.raises(rec.Refused) as refused:
        rec._check_changed_lines([path])
    assert ("fold <block folder>" in str(refused.value)) == folds
    assert ("the program that writes it" in str(refused.value)) != folds


def test_the_summary_and_the_manifest_have_short_lines(block, tmp_path):
    _never_started(block, harness_error="E" * 5000)
    folder = _pack(block, tmp_path)[1].parent
    text = (folder / "SUMMARY.md").read_text()
    assert text.count("E") > 5000 and _longest(text) <= cli.MAX_LINE
    assert _longest((folder / "recording.json").read_text()) <= cli.MAX_LINE


def test_a_manifest_with_a_long_line_is_refused(block, tmp_path):
    _change_first(block, kibana_version="9" * 2000)
    _refused(block, tmp_path, "longer than 2000")


# --- what check refuses -----------------------------------------------------


@pytest.fixture
def packed(block, tmp_path):
    return _pack(block, tmp_path)


def _tar(path, members):
    """An archive of (TarInfo or name, bytes) members, with its manifest's hash and size."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for info, data in members:
            if isinstance(info, str):
                info = tarfile.TarInfo(info)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    path.write_bytes(gzip.compress(raw.getvalue()))
    return path


def _members(archive):
    with tarfile.open(archive) as tar:
        return [(m.name, tar.extractfile(m).read()) for m in tar.getmembers()]


def _retarget(manifest, archive):
    """The manifest an author could write for a changed archive: right hash and size."""
    data = json.loads(manifest.read_text())
    data |= {"sha256": rec.sha256(archive), "size": archive.stat().st_size}
    manifest.write_text(json.dumps(data, indent=2) + "\n")


def _check_refuses(packed, members, *words):
    archive, manifest = packed
    _tar(archive, members)
    _retarget(manifest, archive)
    with pytest.raises(rec.Refused) as e:
        rec.check(manifest, archive)
    for word in words:
        assert word in str(e.value)


def test_an_archive_with_another_hash_is_refused_before_it_is_opened(packed):
    archive, manifest = packed
    data = bytearray(archive.read_bytes())
    data[-1] ^= 1
    archive.write_bytes(data)
    with pytest.raises(rec.Refused, match="SHA-256"):
        rec.check(manifest, archive)


@pytest.mark.parametrize("name", ["../evil", "/evil", "block-a/../../evil", "other/x/record.json"])
def test_a_path_outside_the_block_is_refused(packed, tmp_path, name):
    _check_refuses(packed, [*_members(packed[0]), (name, b"{}")], "path")
    assert not list(tmp_path.rglob("evil"))


@pytest.mark.parametrize("kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.GNUTYPE_SPARSE])
def test_a_member_that_is_not_a_file_is_refused(packed, kind):
    info = tarfile.TarInfo("block-a/runs2.jsonl")
    info.type, info.linkname = kind, "block-a/runs.jsonl"
    _check_refuses(packed, [*_members(packed[0]), (info, b"")], "regular file")


def test_a_file_given_twice_is_refused(packed):
    members = _members(packed[0])
    _check_refuses(packed, [*members, members[0]], "twice")


def _owner(tar):
    info = tarfile.TarInfo("block-a/runs.jsonl")
    info.uname = "someone"
    return info


def test_bytes_that_no_file_holds_are_refused(packed):
    """The scan reads the unpacked files, so nothing may be in the archive beside them."""
    archive, manifest = packed
    good = archive.read_bytes()
    tar = gzip.decompress(good)
    named = io.BytesIO()
    with gzip.GzipFile("someone.tar", "wb", mtime=0, fileobj=named) as gz:
        gz.write(tar)
    owner = [(n, d) if n != "block-a/runs.jsonl" else (_owner(tar), d) for n, d in _members(archive)]
    variants = {
        "after the tar": gzip.compress(tar + b"hidden" * 2000, mtime=0),
        "a second gzip part": good + gzip.compress(b"", mtime=0),
        "after the gzip": good + b"hidden",
        "in the gzip header": named.getvalue(),
        "in a tar header": _tar(archive, owner).read_bytes(),
    }
    for where, data in variants.items():
        archive.write_bytes(data)
        _retarget(manifest, archive)
        with pytest.raises(rec.Refused, match="besides the files"):
            rec.check(manifest, archive)
            pytest.fail(where)


def test_an_archive_that_unpacks_to_too_much_is_refused(packed, monkeypatch):
    monkeypatch.setattr(rec, "MAX_UNPACKED", 10_000)
    with pytest.raises(rec.Refused, match="unpacks to more than"):
        rec.check(packed[1], packed[0])


def test_an_archive_with_too_many_files_is_refused(packed, monkeypatch):
    monkeypatch.setattr(rec, "MAX_FILES", 3)
    with pytest.raises(rec.Refused, match="more than 3 files"):
        rec.check(packed[1], packed[0])


@pytest.mark.parametrize("data", [b"not gzip", gzip.compress(b"not tar" * 200)])
def test_a_file_that_is_no_archive_is_refused(packed, data):
    archive, manifest = packed
    archive.write_bytes(data)
    _retarget(manifest, archive)
    with pytest.raises(rec.Refused):
        rec.check(manifest, archive)


def test_deeply_nested_json_in_a_string_is_refused_not_a_crash(block, tmp_path):
    _add_event(block, {"type": "user", "result": "[" * 200_000 + "]" * 200_000})
    _refused(block, tmp_path, "nested")


def test_a_gzip_file_that_ends_too_early_is_refused(packed):
    archive, manifest = packed
    archive.write_bytes(archive.read_bytes()[:-4])
    _retarget(manifest, archive)
    with pytest.raises(rec.Refused, match="besides the files"):
        rec.check(manifest, archive)


def test_a_repository_without_an_archived_recording_passes(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rec, "RUNS", tmp_path)
    assert _main(monkeypatch, "check") == 0
    assert "no archived recording" in capsys.readouterr().out


def test_one_bad_recording_does_not_stop_the_check_of_the_next(packed, monkeypatch, capsys):
    archive, manifest = packed
    bad = manifest.parent.parent / "a-bad-one"
    bad.mkdir()
    (bad / "recording.json").write_text("{")
    (bad / "SUMMARY.md").write_text("x")
    monkeypatch.setattr(rec, "RUNS", manifest.parent.parent)
    _serve(monkeypatch, archive.read_bytes())
    assert _main(monkeypatch, "check") == 1
    printed = capsys.readouterr()
    assert "a-bad-one" in printed.err and "ok: block-a, 2 runs" in printed.out
    assert "no archived recording" not in printed.out


@pytest.mark.parametrize("command", ["check", "rewrite"])
def test_a_local_archive_goes_with_exactly_one_manifest(packed, monkeypatch, capsys, command):
    archive, manifest = packed
    others = [[manifest, manifest]] + ([[]] if command == "check" else [])
    for manifests in others:
        with pytest.raises(SystemExit) as e:
            _main(monkeypatch, command, "--archive", archive, *manifests)
        assert e.value.code == 2 and "exactly one manifest" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("change", "word"),
    [('"text"', "block"), ("{}", "block"), ({"sha256": "0" * 64}, "SHA-256"), ({"sha256": "0"}, "sha256"),
     ({"size": 1}, "SHA-256")],
    ids=["not an object", "empty", "another hash", "not a hash", "another size"],
)
def test_a_manifest_that_names_another_file_is_refused(packed, change, word):
    archive, manifest = packed
    text = change if isinstance(change, str) else json.dumps(json.loads(manifest.read_text()) | change)
    manifest.write_text(text)
    with pytest.raises(rec.Refused, match=word):
        rec.check(manifest, archive)


def test_deeply_nested_json_is_refused_not_a_crash(packed):
    deep = b'{"type": ' + b"[" * 200_000 + b"]" * 200_000 + b"}\n"
    members = [(n, d + deep if n.endswith("transcript.jsonl") else d) for n, d in _members(packed[0])]
    _check_refuses(packed, members, "nested")


def test_a_secret_in_the_archive_is_refused_by_the_check_too(packed):
    leak = json.dumps({"type": "user", "result": "ghp_" + "a" * 36}).encode() + b"\n"
    members = [(n, d + leak if n.endswith("transcript.jsonl") else d) for n, d in _members(packed[0])]
    _check_refuses(packed, members, "GitHub token")


@pytest.mark.parametrize(
    "change",
    [{"runs": 3}, {"passed": 99}, {"url": "https://example.org/block-a.tar.gz"}, {"note": "x"},
     {"tag": "v9.9.9"}],
    ids=lambda c: next(iter(c)),
)
def test_a_manifest_that_does_not_describe_its_archive_is_refused(packed, change):
    archive, manifest = packed
    manifest.write_text(json.dumps(json.loads(manifest.read_text()) | change))
    with pytest.raises(rec.Refused, match=next(iter(change))):
        rec.check(manifest, archive)


def test_a_summary_without_a_manifest_is_refused(packed, monkeypatch, capsys):
    """Nothing would check it, and it says that its archive was checked."""
    _, manifest = packed
    monkeypatch.setattr(rec, "RUNS", manifest.parent.parent)
    monkeypatch.setattr(sys, "argv", ["recordings.py", "check", "--changed-since", "HEAD"])
    manifest.unlink()
    assert rec.main() == 1
    assert "block-a" in capsys.readouterr().err
    (manifest.parent / "runs.jsonl").write_text("{}\n")
    assert rec.main() == 0, "the summary of runs that are in the repository"


# --- a published archive and a later version of the script ------------------


def test_an_archive_from_before_a_new_metric_still_checks_but_a_new_block_needs_it(
    packed, block, tmp_path, monkeypatch
):
    archive, manifest = packed
    parse_stream = rec.parse_stream
    monkeypatch.setattr(rec, "parse_stream", lambda text: parse_stream(text) | {"n_retries": 0})
    rec.check(manifest, archive)
    with pytest.raises(rec.Refused, match="n_retries"):
        rec.pack(block, tmp_path / "out2", tmp_path / "repo2", environ=_ENV, env_files=())


def test_a_published_archive_may_not_lack_a_metric_of_today(packed):
    archive, manifest = packed
    members = []
    for name, data in _members(archive):
        if name.endswith("record.json"):
            record = json.loads(data)
            del record["total_cost_usd"]
            data = json.dumps(record).encode()
        members.append((name, data))
    _check_refuses(packed, members, "total_cost_usd")


def test_the_metrics_an_archive_must_have_are_those_of_parse_stream():
    assert set(cli.parse_stream("")) >= rec.METRICS


def test_the_two_files_can_be_written_again_when_their_format_changes(packed, monkeypatch, capsys):
    archive, manifest = packed
    summary = manifest.parent / "SUMMARY.md"
    before = json.loads(manifest.read_text())
    render, describe = rec.claude_e2e_report.render, rec.describe
    monkeypatch.setattr(rec.claude_e2e_report, "render", lambda *a, **k: render(*a, **k) + "New.\n")
    monkeypatch.setattr(rec, "describe", lambda *a: describe(*a) | {"new": 1})
    with pytest.raises(rec.Refused, match="rewrite"):
        rec.check(manifest, archive)
    monkeypatch.setattr(sys, "argv", ["recordings.py", "rewrite", "--archive", str(archive), str(manifest)])
    assert rec.main() == 0
    assert summary.read_text().endswith("New.\n")
    assert json.loads(manifest.read_text()) == before | {"new": 1}
    rec.check(manifest, archive)
    archive.write_bytes(archive.read_bytes() + b"x")
    assert rec.main() == 1, "only for the archive the manifest names"
    assert "SHA-256" in capsys.readouterr().err


def test_an_edited_summary_is_refused(packed):
    archive, manifest = packed
    summary = manifest.parent / "SUMMARY.md"
    summary.write_text(summary.read_text().replace("Runs: 2", "Runs: 20"))
    with pytest.raises(rec.Refused, match=r"SUMMARY\.md"):
        rec.check(manifest, archive)


def test_a_manifest_in_the_folder_of_another_block_is_refused(packed):
    archive, manifest = packed
    moved = manifest.parent.rename(manifest.parent.parent / "block-b")
    with pytest.raises(rec.Refused, match="folder"):
        rec.check(moved / manifest.name, archive)


# --- the download -----------------------------------------------------------


def _serve(monkeypatch, payload):
    asked = []

    def urlopen(url, timeout):
        asked.append(url)
        return io.BytesIO(payload)

    monkeypatch.setattr(rec.urllib.request, "urlopen", urlopen)
    return asked


def test_the_check_downloads_the_release_file(packed, monkeypatch):
    archive, manifest = packed
    asked = _serve(monkeypatch, archive.read_bytes())
    rec.check(manifest)
    assert asked == [json.loads(manifest.read_text())["url"]]


def test_a_download_larger_than_the_manifest_says_is_cut_off(packed, monkeypatch):
    archive, manifest = packed
    _serve(monkeypatch, archive.read_bytes() + b"x")
    with pytest.raises(rec.Refused, match="larger than"):
        rec.check(manifest)


def test_no_download_starts_for_another_address_or_size(packed, monkeypatch):
    archive, manifest = packed
    good = json.loads(manifest.read_text())
    for change in ({"url": "file:///etc/passwd"}, {"size": rec.MAX_ARCHIVE + 1}, {"size": True},
                   {"size": -1}, {"sha256": 1}):
        asked = _serve(monkeypatch, b"")
        manifest.write_text(json.dumps(good | change))
        with pytest.raises(rec.Refused):
            rec.check(manifest)
        assert not asked, change


def test_a_download_that_fails_once_is_tried_again(packed, monkeypatch):
    archive, manifest = packed
    answers = [OSError("dropped"), io.BytesIO(archive.read_bytes())]

    def urlopen(url, timeout):
        answer = answers.pop(0)
        if isinstance(answer, OSError):
            raise answer
        return answer

    monkeypatch.setattr(rec.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(rec.time, "sleep", lambda s: None)
    rec.check(manifest)
    assert not answers


def _answers(monkeypatch, *payloads):
    """A real response for each payload: (the body as sent, its headers)."""
    left = list(payloads)

    class Connection:
        def __init__(self, sent):
            self.sent = sent

        def makefile(self, mode):
            return io.BytesIO(self.sent)

    def urlopen(url, timeout):
        body, header = left.pop(0)
        response = http.client.HTTPResponse(Connection(b"HTTP/1.1 200 OK\r\n" + header + b"\r\n\r\n" + body))
        response.begin()
        return response

    monkeypatch.setattr(rec.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(rec.time, "sleep", lambda s: None)
    return left


def _cut_off(data, chunked):
    """What arrives of `data` when the connection drops before its last byte."""
    if chunked:
        return b"%x\r\n" % len(data) + data[:-1], b"Transfer-Encoding: chunked"
    return data[:-1], b"Content-Length: %d" % len(data)


@pytest.mark.parametrize("chunked", [False, True])
def test_a_download_that_is_cut_off_is_tried_again(packed, monkeypatch, chunked):
    data = packed[0].read_bytes()
    left = _answers(
        monkeypatch, _cut_off(data, chunked), (data, b"Content-Length: %d" % len(data))
    )
    rec.check(packed[1])
    assert not left


@pytest.mark.parametrize("chunked", [False, True])
def test_a_download_that_is_always_cut_off_is_refused(packed, monkeypatch, chunked):
    left = _answers(monkeypatch, *[_cut_off(packed[0].read_bytes(), chunked)] * 3)
    with pytest.raises(rec.Refused, match="cannot be downloaded"):
        rec.check(packed[1])
    assert not left


@pytest.mark.parametrize("chunked", [False, True])
def test_a_smaller_file_that_arrives_whole_is_another_file_and_no_failed_download(
    packed, monkeypatch, chunked
):
    data = packed[0].read_bytes()[:-1]
    if chunked:
        answer = b"%x\r\n" % len(data) + data + b"\r\n0\r\n\r\n", b"Transfer-Encoding: chunked"
    else:
        answer = data, b"Content-Length: %d" % len(data)
    left = _answers(monkeypatch, answer, answer)
    with pytest.raises(rec.Refused, match="SHA-256 and size of the manifest"):
        rec.check(packed[1])
    assert len(left) == 1, "asking again gives the same file"


def test_a_short_answer_that_does_not_say_its_length_is_tried_again(packed, monkeypatch):
    data = packed[0].read_bytes()
    left = _answers(monkeypatch, (data[:-1], b"Connection: close"), (data, b"Connection: close"))
    rec.check(packed[1])
    assert not left


def test_a_failed_download_names_the_fix(packed, monkeypatch):
    def urlopen(url, timeout):
        raise rec.urllib.error.URLError("gone")

    monkeypatch.setattr(rec.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(rec.time, "sleep", lambda s: None)
    with pytest.raises(rec.Refused, match="publish the release"):
        rec.check(packed[1])


# --- which manifests a run checks -------------------------------------------


def test_only_changed_manifests_are_checked_unless_the_checker_changed():
    manifests = ["runs/a/recording.json", "runs/b/recording.json"]
    assert rec.selected(manifests, ["runs/a/recording.json", "README.md"]) == manifests[:1]
    assert rec.selected(manifests, ["runs/b/SUMMARY.md"]) == manifests[1:]
    assert rec.selected(manifests, ["README.md"]) == []
    for checker in rec.CHECKER:
        assert (_ROOT / checker).is_file(), checker
        assert rec.selected(manifests, [checker]) == manifests


@pytest.mark.parametrize(
    "name",
    [
        "scripts/experiment/runs/claude-e2e/recording.json",
        "scripts/experiment/runs/claude-e2e/group/block-a/recording.json",
        "scripts/experiment/runs/efficiency/block-a/recording.json",
        "docs/recording.json",
    ],
)
def test_a_changed_manifest_that_is_not_in_the_folder_of_a_block_is_refused(
    tmp_path, monkeypatch, capsys, name
):
    monkeypatch.setattr(rec, "ROOT", tmp_path)
    monkeypatch.setattr(rec, "RUNS", tmp_path / "scripts/experiment/runs/claude-e2e")
    monkeypatch.setattr(rec, "_changed_since", lambda commit: [name])
    assert _main(monkeypatch, "check", "--changed-since", "x") == 0, "a manifest that was deleted"
    (tmp_path / name).parent.mkdir(parents=True)
    (tmp_path / name).write_text("{}\n")
    capsys.readouterr()
    assert _main(monkeypatch, "check", "--changed-since", "x") == 1
    err = capsys.readouterr().err
    assert name in err and "scripts/experiment/runs/claude-e2e/<block>/" in err


def test_a_check_of_everything_refuses_a_manifest_below_the_folder_of_a_block(
    packed, monkeypatch, capsys
):
    archive, manifest = packed
    monkeypatch.setattr(rec, "RUNS", manifest.parent.parent)
    _serve(monkeypatch, archive.read_bytes())
    assert _main(monkeypatch, "check") == 0
    below = manifest.parent / "more" / "recording.json"
    below.parent.mkdir()
    below.write_text(manifest.read_text())
    capsys.readouterr()
    assert _main(monkeypatch, "check") == 1
    printed = capsys.readouterr()
    assert str(below) in printed.err and "ok: block-a, 2 runs" in printed.out


def test_a_manifest_outside_the_repository_gives_a_message_not_a_crash(packed, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["recordings.py", "check", "--changed-since", "HEAD", str(packed[1])])
    assert rec.main() == 1
    assert "refused: " in capsys.readouterr().err


def _gone(monkeypatch):
    def urlopen(url, timeout):
        raise rec.urllib.error.URLError("404")

    monkeypatch.setattr(rec.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(rec.time, "sleep", lambda s: None)


def test_before_the_release_a_local_copy_stands_in_for_the_published_file(
    packed, monkeypatch, capsys
):
    """What the gate runs: the review, and so its GO, comes before the maintainer publishes."""
    archive, manifest = packed
    _gone(monkeypatch)
    assert _main(monkeypatch, "check", "--archives", archive.parent, manifest) == 0
    out = capsys.readouterr().out
    assert "ok: block-a, 2 runs" in out and "local copy" in out and "publish" in out


@pytest.mark.parametrize("where", ["", "an empty folder"])
def test_a_manifest_with_neither_a_release_nor_a_local_copy_is_refused(
    packed, tmp_path, monkeypatch, capsys, where
):
    """Such as the output of a test that was committed by mistake."""
    _gone(monkeypatch)
    folder = tmp_path / where if where else ""
    assert _main(monkeypatch, "check", "--archives", folder, packed[1]) == 1
    printed = capsys.readouterr()
    assert "block-a" in printed.err and "KIBANA_MCP_DOD_RECORDINGS" in printed.err
    assert "ok:" not in printed.out


def test_a_published_file_is_used_when_there_is_no_local_copy(packed, tmp_path, monkeypatch, capsys):
    archive, manifest = packed
    asked = _serve(monkeypatch, archive.read_bytes())
    assert _main(monkeypatch, "check", "--archives", tmp_path / "none", manifest) == 0
    assert len(asked) == 1 and "local copy" not in capsys.readouterr().out


def test_a_local_copy_that_is_another_archive_is_refused(packed, monkeypatch, capsys):
    archive, manifest = packed
    archive.write_bytes(archive.read_bytes() + b"x")
    assert _main(monkeypatch, "check", "--archives", archive.parent, manifest) == 1
    assert "SHA-256" in capsys.readouterr().err


@pytest.mark.parametrize("commit", ["", "no-such-commit"])
def test_a_commit_git_does_not_know_is_refused(monkeypatch, capsys, commit):
    """Without origin/main, `git merge-base` gives the make target an empty name."""
    assert _main(monkeypatch, "check", "--changed-since", commit) == 1
    assert "git fetch origin main" in capsys.readouterr().err


# --- the commands for the maintainer ----------------------------------------


def test_the_release_commands_can_be_pasted_and_start_no_workflow(packed):
    lines = rec.release_commands(packed[0], "block-a").splitlines()
    assert lines[0].startswith("gh release create recording-block-a ")
    assert " --draft " in lines[0] and str(packed[0]) in lines[0]
    assert lines[1].startswith("gh release edit recording-block-a ")
    assert "--draft=false" in lines[1] and "--latest=false" in lines[1]
    assert len(lines) == 2 and not any("#" in line for line in lines)


def test_the_experiments_and_the_tests_stay_out_of_the_source_package():
    config = tomllib.loads((_ROOT / "pyproject.toml").read_text())
    excluded = config["tool"]["hatch"]["build"]["targets"]["sdist"]["exclude"]
    assert "/scripts/experiment" in excluded, "its scripts import files of tests"
    assert "/tests" in excluded, (
        "tests read the runs, some only through a path in another file, so no list of "
        "single tests stays right"
    )


def test_the_check_imports_this_repository_whatever_is_installed(tmp_path):
    """CI runs it with the runner's own Python, where a package `tests` may be installed."""
    other = tmp_path / "tests"
    other.mkdir()
    (other / "__init__.py").write_text("")
    done = subprocess.run(
        [sys.executable, "-S", str(_ROOT / "scripts/experiment/recordings.py"), "check", "--help"],
        env={"PYTHONPATH": str(tmp_path)}, capture_output=True, text=True, check=False,
    )
    assert done.returncode == 0 and "--changed-since" in done.stdout, done.stderr
