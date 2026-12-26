#!/usr/bin/env python3
"""Archive a block of recorded live-model runs that is too large to review file by file.

    uv run python scripts/experiment/recordings.py pack <block folder> <archive folder>
    uv run python scripts/experiment/recordings.py check [--archive <file>] <recording.json>
    uv run python scripts/experiment/recordings.py check [--changed-since <commit>]
    uv run python scripts/experiment/recordings.py rewrite [--archive <file>] <recording.json>
    uv run python scripts/experiment/recordings.py fold <block folder>

A pull request holds at most 10 recorded runs, because the review reads every changed file
in full. A larger block (`make test-e2e` with CLAUDE_E2E_OUT outside the repository) is one
`.tar.gz` file on a GitHub release instead. The repository holds what a reviewer reads,
under scripts/experiment/runs/claude-e2e/<block>/ and nowhere else:

- `recording.json`, the manifest: where the archive is, its SHA-256, and what is in it;
- `SUMMARY.md`, which claude_e2e_report.py writes from the archived records.

Nobody reads the archived runs themselves, so `pack` refuses, and `check` refuses again:

- a file the harness does not write, or a JSON key that is not in recording_keys.json,
  also in a string that is JSON itself, as tool results are, and text under a key that
  is not listed there as one that holds text. An id is a key only under the keys that the
  file lists under `ids`; `user` holds only a count and `owner` only `cases`, or null;
- text that looks like a credential, an e-mail address or a home folder; `pack` also looks
  for the values themselves: the Kibana key of the runs and every credential in the shell;
- a record whose numbers are not the ones its transcript gives or whose `valid` does not
  follow from them, a row of runs.jsonl that is not its record, and a manifest or a summary
  that the archive does not reproduce.

A published archive never changes, but this script does. A metric that `parse_stream` gains
later is asked of new blocks only (METRICS), and `rewrite` writes the manifest and the summary
again when their format changes.

The reviewer's tool may not show a very long line in full, so run data that a change adds has
lines of at most 2,000 characters. `fold` does that for a block of up to 10 runs that a pull
request holds as text, and loses nothing: the readers of these files join the parts again.

This shows that the published numbers follow from the archived runs. It does not show that
the runs took place: whether a run passed was scored against a live Kibana, and only the
record says so. The steps around it are in docs/e2e-setup.md (D73).

The archive is untrusted input: its size is limited before and while it is unpacked, it is
unpacked with tarfile's "data" filter into a temporary folder, and nothing in it runs.
"""

import argparse
import base64
import binascii
import contextlib
import gzip
import hashlib
import http.client
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# The folder tests/ itself: an installed package named `tests` would win over ROOT/tests, which
# is not a package.
sys.path[:0] = [str(HERE), str(ROOT / "tests")]

import claude_e2e_report  # noqa: E402
from _claude_cli import (  # noqa: E402
    MAX_LINE,
    fold,
    is_valid,
    line_length,
    parse_stream,
    unfold,
)

REPOSITORY = "pedro-angel/mcp-for-kibana"
RUNS = HERE / "runs" / "claude-e2e"
KEYS = HERE / "recording_keys.json"
MANIFEST, SUMMARY = "recording.json", "SUMMARY.md"
# A change to one of these can change what every archive is checked for.
CHECKER = (
    "scripts/experiment/recordings.py",
    "scripts/experiment/recording_keys.json",
    "scripts/experiment/claude_e2e_report.py",
    "tests/_claude_cli.py",
)

# What every record has. `parse_stream` may give more: a block has to have all of it when it is
# packed, and an archive from before a metric existed stays good. So a metric keeps its meaning,
# and one that would change gets a new name instead.
METRICS = frozenset({
    "init_model", "permission_mode", "mcp_servers", "offered_tools", "non_server_tools",
    "tool_calls", "n_tool_calls", "num_turns", "total_cost_usd", "duration_ms",
    "duration_api_ms", "input_tokens", "output_tokens", "cache_read_input_tokens",
    "cache_creation_input_tokens", "models_reported", "permission_denials", "is_error",
    "terminal_reason", "final_text", "has_result",
})

MAX_ARCHIVE = 25_000_000
MAX_UNPACKED = 250_000_000
MAX_FILES = 3_000
MAX_TEXT_RUNS = 10  # what a review reads in full

_BLOCK = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_RUN = re.compile(r"\d{8}T\d{6}Z-[a-z0-9_]+-\d+-[0-9a-f]{6}")
_RUN_FILES = {"prompt.txt", "record.json", "transcript.jsonl"}
# Keys that are values, by the name recording_keys.json gives them under `ids`: the whole key, and
# its start where the time limit cut a line off.
_ID_FORMS = {
    "model": (
        re.compile(r"claude-[a-z0-9.-]+(\[1m\])?"),
        re.compile(r"c(l(a(u(d(e(-[a-z0-9.-]*(\[1?m?)?)?)?)?)?)?)?"),
    ),
    "object": (
        re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}"),
        re.compile(r"[0-9a-f-]{1,36}"),
    ),
    "tool_call": (
        re.compile(r"toolu_[A-Za-z0-9]+"),
        re.compile(r"t(o(o(l(u(_[A-Za-z0-9]*)?)?)?)?)?"),
    ),
}
# {the key that holds them: the form of its ids}
_IDS_UNDER = {
    key: _ID_FORMS[form] for form, keys in json.loads(KEYS.read_text())["ids"].items() for key in keys
}
# A key written in a string that is not JSON as a whole: cut off, or with words before it.
_QUOTED_KEY = re.compile(r'"([A-Za-z0-9_][A-Za-z0-9_.-]*(?:\[1m\])?)\\*"\s*:')
# The CLI works in a temporary folder of the harness; any other path could name a person.
_WORK_FOLDERS = {"cwd", "original_cwd"}
_WORK_FOLDER = re.compile(r"/(?:[A-Za-z0-9_.+-]+/)*claude-e2e-[A-Za-z0-9_]+/work")
# Keys whose name fits a person or an account too, with what the recordings hold there (how many
# subagents the user stopped, and the Kibana app that owns a case) or null, and how that reads
# after the key in a string that is not JSON as a whole, which can also end before or inside it.
_NEXT = r"(?=\s*(?:[,}\\]|\Z))"
_NULL = rf"null{_NEXT}|(?:n(?:ul?)?)?\Z"
_ONLY = {
    "user": (
        "a count",
        lambda value: type(value) is int and value >= 0,
        re.compile(rf"\s*(?:\d+{_NEXT}|{_NULL})"),
    ),
    "owner": (
        '"cases"',
        lambda value: value == "cases",
        re.compile(rf'\s*(?:(\\*)"cases\1"{_NEXT}|\\*(?:"(?:c(?:a(?:s(?:e(?:s\\*)?)?)?)?)?)?\Z|{_NULL})'),
    ),
}
_FORMS = {
    "an Authorization value": re.compile(
        r"\b(?:ApiKey|Bearer|Basic)\s+[A-Za-z0-9+/_.=-]{20,}", re.IGNORECASE
    ),
    "an Anthropic key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    "a GitHub token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})"),
    "a Honeycomb key": re.compile(r"\bhc[a-z]{1,3}k_[A-Za-z0-9]{30,}"),
    "an Elastic Cloud key": re.compile(r"\bessu_[A-Za-z0-9+/=]{20,}"),
    "an AWS key": re.compile(r"\bA(?:KIA|SIA)[A-Z0-9]{16}\b"),
    "a JSON web token": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\."),
    "a private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY"),
    "an e-mail address": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
    "a home folder": re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+"),
}
_BASE64 = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{40,}={0,2}")
_KIBANA_KEY = re.compile(rb"[A-Za-z0-9_-]{20}:[A-Za-z0-9_-]{22}")
_CREDENTIAL_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL|HEADERS", re.IGNORECASE)


class Refused(Exception):
    """The block, the archive or the manifest is not one this script accepts."""


# --- JSON ---------------------------------------------------------------------


def _no_key_twice(pairs):
    # The last of two equal keys wins in json.loads, so the first would never be checked.
    found = dict(pairs)
    if len(found) != len(pairs):
        raise Refused("a JSON object has the same key twice")
    return found


def parse(text, where):
    try:
        return json.loads(text, object_pairs_hook=_no_key_twice)
    except Refused as e:
        raise Refused(f"{where}: {e}") from None
    except RecursionError:
        raise Refused(f"{where}: the JSON is nested too deeply") from None
    except ValueError:
        raise Refused(f"{where}: a line or file is not JSON") from None


def parse_cut_off(line, where, allowed):
    """The JSON object that `line` starts, as far as it goes: the time limit can stop the CLI in
    the middle of a line. A key that is cut off itself is left out when it can become an
    allowed one, or an id where one may be."""
    closers, start, quoted, escaped = [], 0, False, False
    # The last string and the last character outside one, and the key of each object that is open.
    string, before, parents = "", "", []
    for at, char in enumerate(line):
        if escaped:
            escaped = False
        elif quoted:
            escaped, quoted = char == "\\", char != '"'
            if not quoted:
                string = line[start + 1 : at]
        elif char == '"':
            start, quoted = at, True
        elif char in "{[":
            closers.append("}" if char == "{" else "]")
            parents.append(string if char == "{" and before == ":" else None)
        elif char in "}]" and closers:
            closers.pop()
            parents.pop()
        if not quoted and not char.isspace():
            before = char
    end = "".join(reversed(closers))
    tries = []
    if line.startswith("{") and closers:
        # At most five characters are half a token: an escape, or a word such as `false`.
        for cut in range(6):
            kept = line[: len(line) - cut] + '"' * quoted
            tries += [kept + end, kept + "null" + end]
        name = line[start + 1 :]
        if quoted and before == ":" and string == "owner" and "cases".startswith(name):
            tries.insert(0, line[:start] + "null" + end)
        _, id_cut_off = _IDS_UNDER.get(parents[-1], (None, None))
        if quoted and (
            any(k.startswith(name) for k in allowed) or (id_cut_off and id_cut_off.fullmatch(name))
        ):
            tries.append(line[:start].rstrip().rstrip(",") + end)
        tries.append(line + '"' * quoted + ":null" + end)
    for text in tries:
        try:
            return json.loads(text, object_pairs_hook=_no_key_twice)
        except Refused as e:
            raise Refused(f"{where}: {e}") from None
        except RecursionError:
            raise Refused(f"{where}: the JSON is nested too deeply") from None
        except ValueError:
            continue
    raise Refused(f"{where}: a line or file is not JSON")


def _contents(value):
    """(every (the key around it, key, value), every (its key, string value)) in a JSON value,
    those of JSON quoted in a string too. In a string that only holds a part of some JSON, the
    keys that can be seen, each with the value None, or with the string when the value there is
    not one that _ONLY allows."""
    members, texts, todo = [], [], [(None, value)]
    while todo:
        key, item = todo.pop()
        if isinstance(item, dict):
            members += [(key, inner, part) for inner, part in item.items()]
            todo += item.items()
        elif isinstance(item, list):
            todo += [(key, part) for part in item]
        elif isinstance(item, str):
            texts.append((key, item))
            if item.lstrip()[:1] in ("{", "["):
                try:
                    todo.append((key, json.loads(item, object_pairs_hook=_no_key_twice)))
                    continue
                except ValueError:
                    pass  # not JSON after all, or cut off
                except RecursionError:
                    raise Refused("JSON quoted in a string is nested too deeply") from None
            for found in _QUOTED_KEY.finditer(item):
                inner = found[1]
                fits = inner not in _ONLY or _ONLY[inner][2].match(item, found.end())
                members.append((None, inner, None if fits else item))
    return members, texts


def allowed_keys():
    """{key: whether its value may be text}"""
    listed = json.loads(KEYS.read_text())
    return dict.fromkeys(listed["no_text"], False) | dict.fromkeys(listed["text"], True)


def _unknown(members, allowed):
    return sorted({
        key for parent, key, _ in members
        if key not in allowed
        and not (parent in _IDS_UNDER and _IDS_UNDER[parent][0].fullmatch(key))
    })


def _same(one, other):
    """Equal as JSON: Python also calls 1, 1.0 and true equal."""
    return json.dumps(one, sort_keys=True) == json.dumps(other, sort_keys=True)


# --- secrets --------------------------------------------------------------------


def known_secrets(environ=None, env_files=None):
    """{value: the name of its variable} for the credentials of this machine's shell and
    stack. The runs' own Kibana key has to be among them, or nothing could find it."""
    environ = os.environ if environ is None else environ
    if env_files is None:
        stack = ROOT / "elastic-start-local"
        env_files = (stack / ".env", stack / ".env.seed", ROOT / ".env.local")
    variables = []
    for path in env_files:
        if path.is_file():
            for line in path.read_text().splitlines():
                name, eq, value = line.partition("=")
                if eq and not name.startswith("#"):
                    variables.append((name.strip(), value.strip().strip("'\"")))
    variables += environ.items()
    found, names = {}, set()
    for name, value in variables:
        if not _CREDENTIAL_NAME.search(name):
            continue
        parts = [value]
        if "HEADERS" in name.upper():
            parts += re.split(r"[=,]", value)
        try:
            parts += base64.b64decode(value, validate=True).decode().split(":")
        except (binascii.Error, ValueError):
            pass  # not an encoded id:secret pair
        parts = [part for part in parts if len(part) >= 8]
        if parts:
            names.add(name)
        found |= dict.fromkeys(parts, name)
    if "KIBANA_TEST_API_KEY" not in names:
        raise Refused(
            "the Kibana key of the runs is not known (KIBANA_TEST_API_KEY in the shell or in "
            "elastic-start-local/.env.seed), so nothing can look for it: pack the block before "
            "you revoke the key and destroy the stack, on the machine that recorded it"
        )
    return found


def _scan(text, where, secrets):
    for value, name in secrets.items():
        if value in text:
            raise Refused(f"{where}: holds the value of {name}")
    for what, pattern in _FORMS.items():
        if pattern.search(text):
            raise Refused(f"{where}: holds what looks like {what}")
    for found in _BASE64.findall(text):
        try:
            if _KIBANA_KEY.fullmatch(base64.b64decode(found + "=" * (-len(found) % 4))):
                raise Refused(f"{where}: holds what looks like an Elasticsearch API key")
        except binascii.Error:
            continue


# --- a block of runs --------------------------------------------------------------


@contextlib.contextmanager
def _shape(where):
    """The harness and the summary trust the shape of a record; a downloaded one may have any."""
    try:
        yield
    except (AttributeError, KeyError, TypeError) as e:
        raise Refused(f"{where}: a field is missing or of another type than expected ({e})") from None


def _files(block_dir):
    """The files of a block, or Refused when it holds anything else."""
    files = []
    for path in sorted(block_dir.rglob("*")):
        name = path.relative_to(block_dir).as_posix()
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise Refused(f"{name}: not a regular file")
        run, _, file = name.partition("/")
        if _RUN.fullmatch(run) and file == "stderr.txt":
            raise Refused(
                f"{name}: error output of the CLI is not archived: read it, delete the file if "
                "the run is good without it, and pack again"
            )
        if path.is_dir():
            ok = _RUN.fullmatch(name)
        else:
            ok = name == "runs.jsonl" or (_RUN.fullmatch(run) and file in _RUN_FILES)
        if name == SUMMARY:
            raise Refused(
                f"{name}: written from the runs, and not checked here: delete it, and after `fold` "
                "write it again with claude_e2e_report.py (`pack` writes it itself)"
            )
        if not ok:
            raise Refused(f"{name}: not a file `make test-e2e` writes")
        if path.is_file():
            files.append(path)
    return files


def _check_json(value, where, allowed, secrets):
    """The object `value`, once its keys and strings are checked."""
    if not isinstance(value, dict):
        raise Refused(f"{where}: is not a JSON object")
    try:
        members, texts = _contents(value)
    except Refused as e:
        raise Refused(f"{where}: {e}") from None
    unknown = _unknown(members, allowed)
    if unknown:
        raise Refused(
            f"{where}: keys that are not in scripts/experiment/recording_keys.json: "
            f"{', '.join(k[:60] for k in unknown[:10])}. AGENTS.md, \"Archived recordings\", says "
            "when a key may be added there"
        )
    no_text = sorted({key for key, _ in texts if not allowed.get(key)})
    if no_text:
        raise Refused(
            f"{where}: text under keys that scripts/experiment/recording_keys.json does not list "
            f"under \"text\": {', '.join(k[:60] for k in no_text[:10])}"
        )
    for _, key, held in members:
        if key in _ONLY and held is not None and not _ONLY[key][1](held):
            raise Refused(f"{where}: {key} holds something other than {_ONLY[key][0]}")
    for key, text in texts:
        if key in _WORK_FOLDERS and not _WORK_FOLDER.fullmatch(text):
            raise Refused(f"{where}: {key} is not the temporary folder of the harness")
    # The decoded strings, not only the file: JSON can write any letter as an escape.
    _scan("\n".join([*{key for _, key, _ in members}, *(text for _, text in texts)]), where, secrets)
    return value


def _check_content(run_dir, allowed, secrets):
    """(the record, the transcript) of a run, once nothing in its files may not be published."""
    name = run_dir.name
    missing = _RUN_FILES - {p.name for p in run_dir.iterdir()}
    if missing:
        raise Refused(f"{name}: has no {', '.join(sorted(missing))}")
    text = {p.name: p.read_text(encoding="utf-8") for p in run_dir.iterdir()}
    for file in ("record.json", "transcript.jsonl"):
        text[file] = unfold(text[file])
    for file, content in text.items():
        _scan(content, f"{name}/{file}", secrets)
    where = f"{name}/record.json"
    record = _check_json(parse(text["record.json"], where), where, allowed, secrets)
    transcript = text["transcript.jsonl"]
    # Not splitlines(), which also splits at characters that JSON allows inside a string.
    lines = transcript.removesuffix("\n").split("\n") if transcript else []
    for number, line in enumerate(lines, 1):
        where = f"{name}/transcript.jsonl line {number}"
        try:
            value = parse(line, where)
        except Refused:
            if number < len(lines) or record.get("timed_out") is not True:
                raise
            value = parse_cut_off(line, where, allowed)
        _check_json(value, where, allowed, secrets)
    if text["prompt.txt"] != f"{record.get('prompt')}\n":
        raise Refused(f"{name}/prompt.txt: is not the prompt in record.json")
    return record, transcript


def _check_run(run_dir, allowed, secrets, new):
    """The record of a run, once its results follow from its transcript. What only the record
    can say is whether the task passed and whether the time limit or the harness stopped it."""
    name = run_dir.name
    record, transcript = _check_content(run_dir, allowed, secrets)
    if record.get("run_id") != name:
        raise Refused(f"{name}/record.json: is not the record of this run")
    # Without a transcript the CLI may never have started: then the record may have no numbers,
    # but one that it has is checked like any other.
    never_ran = bool(record.get("harness_error")) and not transcript
    if record.get("key_in_transcript", False if never_ran else None) is not False:
        raise Refused(f"{name}: key_in_transcript is not false, so the block is not published")
    with _shape(f"{name}/transcript.jsonl"):
        metrics = parse_stream(transcript)
    for key, value in metrics.items():
        if key not in record and (never_ran or not (new or key in METRICS)):
            continue
        if key not in record or not _same(record[key], value):
            raise Refused(f"{name}/record.json: {key} is not what the transcript gives")
    if record.get("valid") is not is_valid(record):
        raise Refused(f"{name}/record.json: valid does not follow from the rest of the record")
    if type(record.get("passed")) is not bool or (record.get("harness_error") and record["passed"]):
        raise Refused(f"{name}/record.json: passed is not the score of a run like this")
    return record


def check_block(block_dir, secrets, new):
    """Everything a block has to be, whether it is about to be packed (`new`) or was downloaded.
    Returns its records in the order of runs.jsonl."""
    files = _files(block_dir)
    allowed = allowed_keys()
    try:
        records = {d.name: _check_run(d, allowed, secrets, new)
                   for d in sorted({p.parent for p in files} - {block_dir})}
        index = block_dir / "runs.jsonl"
        text = unfold(index.read_text(encoding="utf-8")) if index.is_file() else ""
    except UnicodeDecodeError:
        raise Refused("a file is not UTF-8 text") from None
    rows = [parse(line, "runs.jsonl") for line in text.splitlines()]
    ids = [row.get("run_id") if isinstance(row, dict) else None for row in rows]
    if not rows or sorted(map(str, ids)) != sorted(records):
        raise Refused("runs.jsonl does not list exactly the runs in the block, once each")
    if any(not _same(row, records[run_id]) for row, run_id in zip(rows, ids, strict=True)):
        raise Refused("runs.jsonl: a row is not the record.json of its run")
    if any(row.get("block") != block_dir.name for row in rows):
        raise Refused(f"runs.jsonl: a run was not recorded as part of block {block_dir.name}")
    return rows


# --- the manifest and the summary ---------------------------------------------------


def _tag(block):
    return f"recording-{block}"


def _url(block):
    return f"https://github.com/{REPOSITORY}/releases/download/{_tag(block)}/{block}.tar.gz"


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def describe(block_dir, archive, records):
    """The manifest: all of it follows from the archive, so `check` writes it again and
    compares."""

    def every(key):
        return sorted({str(r.get(key)) for r in records})

    files = _files(block_dir)
    return {
        "block": block_dir.name,
        "tag": _tag(block_dir.name),
        "url": _url(block_dir.name),
        "sha256": sha256(archive),
        "size": archive.stat().st_size,
        "unpacked_size": sum(p.stat().st_size for p in files),
        "files": len(files),
        "runs": len(records),
        "valid": sum(1 for r in records if r.get("valid")),
        "passed": sum(1 for r in records if r.get("valid") and r.get("passed")),
        "tasks": every("task"),
        "models": sorted({m for r in records for m in r.get("models_reported") or []}),
        "claude_cli": every("claude_cli"),
        "kibana_version": every("kibana_version"),
        "server_commits": every("git_sha"),
        "first_start": min(str(r.get("ts_start")) for r in records),
        "last_end": max(str(r.get("ts_end")) for r in records),
    }


def _short_lines(text, where, folds=False):
    """`folds`: is this a file that `fold` can break?"""
    for number, line in enumerate(text.split("\n"), 1):
        if line_length(line) > MAX_LINE:
            if folds:
                fix = (
                    f"`recordings.py fold <block folder>` for up to {MAX_TEXT_RUNS} runs as text, "
                    "or `pack` for more"
                )
            else:
                fix = "change the program that writes it, so that it breaks its lines"
            raise Refused(
                f"{where} line {number} is longer than {MAX_LINE} characters, which a reviewer's "
                f"tool may not show in full: {fix}"
            )


def _derive(block_dir, archive, records):
    """(the manifest, the text of the summary) that an archive gives."""
    block = block_dir.name
    with _shape(f"the records of {block}"):
        manifest = describe(block_dir, Path(archive), records)
        summary = claude_e2e_report.render(records, block, archive_url=_url(block))
    _short_lines(json.dumps(manifest, indent=2), f"{block}/{MANIFEST}")
    return manifest, summary


# --- the archive ----------------------------------------------------------------------


def _tar(block_dir):
    """The same files give the same bytes: no times, owners or folder order."""
    made = io.BytesIO()
    with tarfile.open(fileobj=made, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in _files(block_dir):
            info = tarfile.TarInfo(f"{block_dir.name}/{path.relative_to(block_dir).as_posix()}")
            info.size, info.mode = path.stat().st_size, 0o644
            with open(path, "rb") as f:
                tar.addfile(info, f)
    return made.getvalue()


def unpack(archive, block, folder):
    """Unpack an untrusted archive below `folder`; returns the block's folder."""
    try:
        raw = Path(archive).read_bytes()
        gz = zlib.decompressobj(wbits=31)  # one gzip part, and no more bytes than the limit
        data = gz.decompress(raw, MAX_UNPACKED + 1)
        if len(data) > MAX_UNPACKED:
            raise Refused(f"the archive unpacks to more than {MAX_UNPACKED} bytes")
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            seen = set()
            for member in tar:
                if len(seen) >= MAX_FILES:
                    raise Refused(f"the archive holds more than {MAX_FILES} files")
                if not member.isreg() or member.issparse():
                    raise Refused(f"{member.name[:200]!r} in the archive is not a regular file")
                parts = member.name.split("/")
                if parts[0] != block or not {"", ".", ".."}.isdisjoint(parts):
                    raise Refused(f"{member.name[:200]!r} is a path outside the block {block}")
                if member.name in seen:
                    raise Refused(f"{member.name[:200]!r} is in the archive twice")
                seen.add(member.name)
            tar.extractall(folder, filter="data")
    except (tarfile.TarError, OSError, EOFError, zlib.error) as e:
        raise Refused(f"the archive cannot be unpacked: {type(e).__name__}") from None
    block_dir = Path(folder) / block
    # The checks read the unpacked files. A header or the space after the last file could hold
    # text they never see, so the archive has to be the one `pack` makes of those files (byte 3
    # is the gzip header's flags: a file name or a comment).
    if raw[3] or not gz.eof or gz.unused_data or data != _tar(block_dir):
        raise Refused("the archive holds something besides the files `pack` puts in it")
    return block_dir


def _whole(headers, data):
    """Did a body that read() returned arrive as the server sent it? Asking again would only give
    the same file. Without either header nobody can tell."""
    if headers.get("Transfer-Encoding", "").lower() == "chunked":
        return True  # else read() had raised
    return headers.get("Content-Length") == str(len(data))


def _download(url, size, target):
    """At most `size` bytes. Only ever called with an address `check` wrote itself. A smaller file
    that arrived whole is not refused here: the caller compares its size and hash."""
    for wait in (2, 8, None):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                data = response.read(size + 1)
            # A dropped connection is an error of read() only when the body is sent in chunks: a
            # body shorter than its Content-Length comes back without one, so this catches it.
            if len(data) < size and not _whole(response.headers, data):
                raise OSError(f"only {len(data)} of {size} bytes arrived")
            break
        # URLError, a time-out or a dropped connection; HTTPException for a cut-off chunk
        except (OSError, http.client.HTTPException) as e:
            if wait is None:
                raise Refused(
                    f"{url} cannot be downloaded ({e}): if it is not there yet, publish the "
                    "release first, as docs/e2e-setup.md says. Before that, name a local copy with "
                    "--archive, or for `make dod` its folder in KIBANA_MCP_DOD_RECORDINGS"
                ) from None
            time.sleep(wait)
    if len(data) > size:
        raise Refused(f"{url} is larger than the {size} bytes the manifest says")
    target.write_bytes(data)


# --- pack and check ---------------------------------------------------------------------


def _valid_block_name(block):
    if not _BLOCK.fullmatch(block) or len(block) > 80:
        raise Refused(
            f"block name {block!r}: use lower-case letters, digits and single hyphens (it "
            "becomes a release tag); it is the name of the folder in CLAUDE_E2E_OUT"
        )


def pack(source, out, runs=None, environ=None, env_files=None):
    """Check a recorded block and write its archive, manifest and summary."""
    runs = runs or RUNS
    _valid_block_name(Path(source).name)
    source, out = Path(source).resolve(), Path(out).resolve()
    block = source.name
    if source.is_relative_to(ROOT):
        raise Refused(
            f"{source} is in the repository, where its runs would be committed: record the "
            "block with CLAUDE_E2E_OUT set to a folder outside it"
        )
    if out.is_relative_to(ROOT) or out.is_relative_to(source):
        raise Refused(f"{out}: the archive goes to a folder outside the repository and the block")
    archive, target = out / f"{block}.tar.gz", runs / block
    for path in (archive, target):
        if path.exists():
            raise Refused(f"{path} exists already: a block is packed once, under a name of its own")
    records = check_block(source, known_secrets(environ, env_files), new=True)
    with tempfile.TemporaryDirectory(prefix="recordings-") as tmp:
        made = Path(tmp) / archive.name
        made.write_bytes(gzip.compress(_tar(source), mtime=0))
        folder = Path(tmp) / block
        folder.mkdir()
        manifest, summary = _derive(source, made, records)
        (folder / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
        (folder / SUMMARY).write_text(summary)
        check(folder / MANIFEST, made)  # what CI will do with it, limits included
        out.mkdir(parents=True, exist_ok=True)
        target.mkdir(parents=True)
        archive.write_bytes(made.read_bytes())
        for name in (MANIFEST, SUMMARY):
            (target / name).write_text((folder / name).read_text())
    return archive, target / MANIFEST


def _examine(manifest, archive):
    """(the manifest, the manifest and the summary that its archive gives), once the archive is
    the one the manifest names and passes every check of `pack` but the search for known values
    and for metrics newer than it."""
    block = manifest.parent.name
    _valid_block_name(block)
    data = parse(manifest.read_text(encoding="utf-8"), manifest.name)
    if not isinstance(data, dict) or data.get("block") != block:
        raise Refused(f"{manifest.name}: its block is not the name of its folder, {block}")
    if data.get("url") != _url(block):
        raise Refused(f"{manifest.name}: url is not {_url(block)}")
    size = data.get("size")
    if type(size) is not int or not 0 < size <= MAX_ARCHIVE:
        raise Refused(f"{manifest.name}: size is not a number of bytes up to {MAX_ARCHIVE}")
    if not re.fullmatch(r"[0-9a-f]{64}", str(data.get("sha256"))):
        raise Refused(f"{manifest.name}: sha256 is not a SHA-256")
    with tempfile.TemporaryDirectory(prefix="recordings-") as tmp:
        if archive is None:
            archive = Path(tmp) / f"{block}.tar.gz"
            _download(_url(block), size, archive)
        if Path(archive).stat().st_size != size or sha256(archive) != data["sha256"]:
            raise Refused(f"{block}: the archive does not have the SHA-256 and size of the manifest")
        unpacked = Path(tmp) / "unpacked"
        unpacked.mkdir()
        block_dir = unpack(archive, block, unpacked)
        records = check_block(block_dir, {}, new=False)
        return data, *_derive(block_dir, archive, records)


def check(manifest, archive=None):
    """Refused unless the archive gives exactly this manifest and the summary beside it."""
    manifest = Path(manifest).resolve()
    data, expected, summary = _examine(manifest, archive)
    fix = "(`recordings.py rewrite` writes both files again, for a format that changed)"
    differ = sorted(k for k in expected.keys() | data.keys()
                    if k not in expected or k not in data or not _same(data[k], expected[k]))
    if differ:
        raise Refused(f"{manifest.name}: not what the archive gives: {', '.join(differ)} {fix}")
    if (manifest.parent / SUMMARY).read_text(encoding="utf-8") != summary:
        raise Refused(f"{data['block']}/{SUMMARY}: not what the archive gives {fix}")
    return data


def rewrite(manifest, archive=None):
    """Write the manifest and the summary again from the archive that the manifest names."""
    manifest = Path(manifest).resolve()
    _, expected, summary = _examine(manifest, archive)
    manifest.write_text(json.dumps(expected, indent=2) + "\n")
    (manifest.parent / SUMMARY).write_text(summary)
    return expected


def fold_block(source, environ=None, env_files=None):
    """Cut the long lines of a block that a pull request holds as text, once it is checked like
    one to be packed. Checked first, because a cut could hide a credential from other scans."""
    source = Path(source).resolve()
    records = check_block(source, known_secrets(environ, env_files), new=True)
    if len(records) > MAX_TEXT_RUNS:
        raise Refused(f"{source}: more than {MAX_TEXT_RUNS} runs are not reviewed as text: `pack` them")
    try:
        folded = {p: fold(unfold(p.read_text(encoding="utf-8")))
                  for p in _files(source) if p.suffix in (".json", ".jsonl")}
    except ValueError as e:
        raise Refused(f"{source}: {e}") from None
    for path, text in folded.items():
        path.write_text(text, encoding="utf-8")
    return source


def _check_changed_lines(changed):
    """Refused when a changed file of run data cannot be read in full by a reviewer."""
    for name in changed:
        path = ROOT / name
        if name.startswith("scripts/experiment/runs/") and path.is_file():
            folds = (
                name.startswith("scripts/experiment/runs/claude-e2e/")
                and path.suffix in (".json", ".jsonl")
                and path.name != MANIFEST
            )
            try:
                _short_lines(path.read_text(encoding="utf-8"), name, folds)
            except UnicodeDecodeError:
                raise Refused(f"{name}: not text, so a review cannot read it") from None


def release_commands(archive, block):
    """Publishing is a person's step: no workflow and no session has the right to do it."""
    tag, repo = _tag(block), f"--repo {REPOSITORY}"
    notes = f"Recorded runs of block {block}, described in its {MANIFEST} in the repository."
    return (
        f"gh release create {tag} {shlex.quote(str(archive))} {repo} --draft --latest=false "
        f"--title {tag} --notes {shlex.quote(notes)}\n"
        f"gh release edit {tag} {repo} --draft=false --latest=false"
    )


def selected(manifests, changed):
    """The manifests that a change touches; all of them when it changes the checker."""
    if set(changed) & set(CHECKER):
        return list(manifests)
    folders = {str(Path(p).parent) for p in changed}
    return [m for m in manifests if str(Path(m).parent) in folders]


def _misplaced(changed):
    """The manifests that no check would read, because they are not in the folder of a block."""
    found = {*RUNS.rglob(MANIFEST), *(ROOT / p for p in changed if Path(p).name == MANIFEST)}
    return sorted(p for p in found if p.is_file() and p.parent.parent != RUNS)


def _changed_since(commit):
    done = subprocess.run(
        ["git", "-C", str(ROOT), "diff", "--name-only", "--no-renames", "-z", commit, "HEAD", "--"],
        capture_output=True, text=True, check=False,
    )
    if done.returncode:
        raise Refused(f"git does not know the commit {commit!r}: run `git fetch origin main` first")
    return [p for p in done.stdout.split("\0") if p]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("pack", help="check a block and write its archive, manifest and summary")
    p.add_argument("block", type=Path)
    p.add_argument("out", type=Path)
    c = sub.add_parser("check", help="check archives against the manifests in the repository")
    c.add_argument("manifests", nargs="*", type=Path, metavar=MANIFEST)
    c.add_argument("--archive", type=Path, help="a local copy, instead of the published file")
    c.add_argument("--archives", metavar="FOLDER",
                   help="where local copies are: one that is there is used, others are downloaded")
    c.add_argument("--changed-since", metavar="COMMIT", help="only what changed since this commit")
    w = sub.add_parser("rewrite", help="write manifests and summaries again after a format change")
    w.add_argument("manifests", nargs="+", type=Path, metavar=MANIFEST)
    w.add_argument("--archive", type=Path, help="a local copy, instead of the published file")
    w.set_defaults(changed_since=None, archives=None)
    f = sub.add_parser("fold", help="cut the long lines of a block that is committed as text")
    f.add_argument("block", type=Path)
    args = ap.parse_args()
    if args.command == "fold":
        try:
            print(f"folded: {fold_block(args.block)}")
        except (Refused, OSError) as e:
            print(f"refused: {e}", file=sys.stderr)
            return 1
        return 0
    if args.command == "pack":
        try:
            archive, manifest = pack(args.block, args.out)
        except (Refused, OSError) as e:
            print(f"refused: {e}", file=sys.stderr)
            return 1
        print(f"archive:  {archive}\nmanifest: {manifest}\n\nTo publish the archive, once the "
              f"review is CLEAR:\n\n{release_commands(archive, manifest.parent.name)}")
        return 0
    if args.archive and len(args.manifests) != 1:
        ap.error("--archive goes with exactly one manifest")
    manifests = args.manifests or sorted(RUNS.glob(f"*/{MANIFEST}"))
    changed = []
    if args.changed_since is not None:
        outside = [p for p in manifests if not p.resolve().is_relative_to(ROOT)]
        if outside:
            print(f"refused: {outside[0]}: --changed-since is for manifests in the repository",
                  file=sys.stderr)
            return 1
        names = [p.resolve().relative_to(ROOT).as_posix() for p in manifests]
        try:
            changed = _changed_since(args.changed_since)
            _check_changed_lines(changed)
        except Refused as e:
            print(f"refused: {e}", file=sys.stderr)
            return 1
        manifests = [ROOT / n for n in selected(names, changed)]
    failed = False
    # A folder holds its runs or a manifest. With neither, nothing would check its summary.
    for summary in sorted(RUNS.glob(f"*/{SUMMARY}")):
        if not any((summary.parent / name).exists() for name in ("runs.jsonl", MANIFEST)):
            failed = True
            print(f"refused: {summary}: has neither runs.jsonl nor {MANIFEST} beside it",
                  file=sys.stderr)
    for manifest in _misplaced(changed):
        failed = True
        print(f"refused: {manifest}: a manifest is checked only in the folder of its block, "
              "scripts/experiment/runs/claude-e2e/<block>/: move it and its summary there",
              file=sys.stderr)
    for manifest in manifests:
        archive, note = args.archive, ""
        if args.archives:
            copy = Path(args.archives) / f"{manifest.resolve().parent.name}.tar.gz"
            if copy.is_file():
                archive, note = copy, " (local copy: publish it before the push)"
        try:
            data = (rewrite if args.command == "rewrite" else check)(manifest, archive)
            print(f"ok: {data['block']}, {data['runs']} runs{note}")
        except (Refused, OSError, UnicodeDecodeError) as e:
            failed = True
            print(f"refused: {manifest}: {e}", file=sys.stderr)
    if not manifests:
        print("no archived recording to check")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
