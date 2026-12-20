"""scripts/fleet_stack.sh names each agent's status when the online wait times out.

Contract on 9.5.7 (PR 55) once failed with only "only 1/2 fleet agents online after
wait", which says nothing about which agent or why. On timeout the script now
prints the status counts and one line per agent from `agent_lines`.
"""

import json
import re
import subprocess
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "fleet_stack.sh"


def _agent_lines(stdin: str) -> str:
    text = _SCRIPT.read_text(encoding="utf-8")
    function = re.search(r"^agent_lines\(\) \{\n.*?^\}\n", text, re.MULTILINE | re.DOTALL)
    assert function, "fleet_stack.sh has no agent_lines function"
    result = subprocess.run(
        ["sh", "-c", function.group(0) + "agent_lines"],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return result.stdout


def test_agent_lines_names_each_agents_status_and_last_check_in():
    agents = {
        "items": [
            {
                "id": "a1",
                "policy_id": "fleet-agent-policy",
                "status": "updating",
                "last_checkin": "2026-12-20T14:24:16Z",
                "last_checkin_status": "degraded",
                "last_checkin_message": "policy not applied",
                "local_metadata": {
                    "host": {"hostname": "h1"},
                    "elastic": {"agent": {"version": "9.5.7"}},
                },
            },
            {"id": "a2", "policy_id": "fleet-server-policy", "status": "online"},
        ]
    }
    out = _agent_lines(json.dumps(agents)).splitlines()
    assert len(out) == 2, out
    assert "agent a1 host=h1 policy=fleet-agent-policy status=updating" in out[0]
    assert "last_checkin_status=degraded message='policy not applied' version=9.5.7" in out[0]
    assert "agent a2 " in out[1] and "status=online" in out[1]


def test_agent_lines_says_so_when_there_is_nothing_to_show():
    assert _agent_lines('{"items": []}').strip() == "(no agents listed)"
    assert _agent_lines("<html>502</html>").strip() == "(agent list unreadable)"


def test_agent_lines_shows_a_fleet_error_instead_of_an_empty_list():
    body = {"statusCode": 500, "error": "Internal Server Error", "message": "boom"}
    assert _agent_lines(json.dumps(body)).strip() == "(Fleet API error: 500 boom)"


def test_agent_lines_survives_null_fields():
    assert _agent_lines('{"items": null}').strip() == "(no agents listed)"
    out = _agent_lines('{"items": [{"id": "a1", "local_metadata": null}, {"id": "a2"}]}')
    assert out.splitlines()[0].startswith("  agent a1 host=None")
    assert "agent a2 " in out


def test_the_online_timeout_prints_the_report():
    text = _SCRIPT.read_text(encoding="utf-8")
    branch = text.split('if [ "${on:-0}" -lt 2 ]; then', 1)[1].split("\nfi\n", 1)[0]
    assert "/api/fleet/agent_status" in branch
    assert '/api/fleet/agents?showInactive=true" | agent_lines' in branch
    assert "exit 1" in branch
