"""Calls that can wait for the Elastic Package Registry get a longer timeout (D77).

Kibana asks the registry inside some requests and sets no time limit on it, so those
requests can outlast the client's 10 s default. These tests drive a real kibana-py
client whose transport records each request's timeout, so they prove what reaches the
wire, not a call on a fake.
"""

from types import SimpleNamespace

import kibana
import pytest
from elastic_transport import ApiResponseMeta, HttpHeaders, NodeConfig, ObjectApiResponse

from kibana_mcp.adapters.kibana.gateway import REGISTRY_TIMEOUT_S, KibanaPyGateway

_AGENT_POLICY = {"id": "p1", "name": "P", "namespace": "default", "monitoring_enabled": []}
_MONITORED_POLICY = {**_AGENT_POLICY, "monitoring_enabled": ["logs"]}
_PACKAGE_POLICY = {
    "id": "pp1",
    "name": "PP",
    "policy_ids": ["p1"],
    "package": {"name": "tcp", "version": "2.3.1"},
    "inputs": [],
}
_MONITOR = {"id": "m1", "name": "M", "type": "http"}
_LOCATION = {"id": "l1", "label": "L", "agentPolicyId": "p1"}
_NOT_INSTALLED = {
    "name": "tcp",
    "status": "not_installed",
    "version": "2.3.1",
    "latestVersion": "2.3.1",
}
_INSTALLED = {**_NOT_INSTALLED, "status": "installed", "installationInfo": {"version": "2.3.1"}}


class _Recorder:
    """Stands in for the transport: answers per path and records each request."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def perform_request(self, *, method, target, **kwargs):
        self.calls.append(SimpleNamespace(method=method, target=target, **kwargs))
        body = next(b for (m, part), b in self.answers.items() if m == method and part in target)
        meta = ApiResponseMeta(
            status=200,
            http_version="1.1",
            headers=HttpHeaders(),
            duration=0.0,
            node=NodeConfig("http", "127.0.0.1", 9),
        )
        return ObjectApiResponse(body=body, meta=meta)

    def timeouts(self):
        return [(c.method, getattr(c, "request_timeout", None)) for c in self.calls]


def _gateway(answers):
    client = kibana.Kibana("http://127.0.0.1:9", api_key="unit")
    recorder = _Recorder(answers)
    client._transport = recorder  # options() clones share it
    return KibanaPyGateway(client), recorder


def _item(value):
    return {"item": value}


# One row per gateway method: its call, Kibana's answers, and the timeout each of its
# requests must send, in order. None is no override, so the client's 10 s default holds.
_LONG = REGISTRY_TIMEOUT_S
_WAITS_FOR_THE_REGISTRY = {
    "list_packages": (
        lambda gw: gw.list_packages(),
        {("GET", "/epm/packages"): {"items": []}},
        [("GET", _LONG)],
    ),
    "list_package_categories": (
        lambda gw: gw.list_package_categories(),
        {("GET", "/epm/categories"): {"items": []}},
        [("GET", _LONG)],
    ),
    "get_package": (
        lambda gw: gw.get_package("tcp"),
        {("GET", "/epm/packages/tcp"): _item(_NOT_INSTALLED)},
        [("GET", _LONG)],
    ),
    "install_package": (
        lambda gw: gw.install_package(name="tcp"),
        {
            ("GET", "/epm/packages/tcp"): _item(_NOT_INSTALLED),
            ("POST", "/epm/packages/tcp"): {"items": []},
        },
        [("GET", _LONG), ("POST", _LONG), ("GET", _LONG)],
    ),
    # Between the package lookup and the uninstall, the settings and package policies are read.
    "uninstall_package": (
        lambda gw: gw.uninstall_package(name="tcp"),
        {
            ("GET", "/epm/packages/tcp"): _item(_INSTALLED),
            ("GET", "/fleet/settings"): _item({}),
            ("GET", "/package_policies"): {"items": [], "total": 0},
            ("DELETE", "/epm/packages/tcp"): {"items": []},
        },
        [("GET", _LONG), ("GET", None), ("GET", None), ("DELETE", _LONG)],
    ),
    "create_agent_policy with monitoring": (
        lambda gw: gw.create_agent_policy(
            name="P", namespace="default", monitoring_enabled=["logs"]
        ),
        {("POST", "/agent_policies"): _item(_MONITORED_POLICY)},
        [("POST", _LONG)],
    ),
    "create_agent_policy without monitoring": (
        lambda gw: gw.create_agent_policy(name="P", namespace="default"),
        {("POST", "/agent_policies"): _item(_AGENT_POLICY)},
        [("POST", _LONG)],
    ),
    "update_agent_policy with monitoring": (
        lambda gw: gw.update_agent_policy("p1", {"description": "d"}),
        {
            ("GET", "/agent_policies/p1"): _item(_MONITORED_POLICY),
            ("PUT", "/agent_policies/p1"): _item(_MONITORED_POLICY),
        },
        [("GET", None), ("PUT", _LONG)],
    ),
    "update_agent_policy without monitoring": (
        lambda gw: gw.update_agent_policy("p1", {"description": "d"}),
        {
            ("GET", "/agent_policies/p1"): _item(_AGENT_POLICY),
            ("PUT", "/agent_policies/p1"): _item(_AGENT_POLICY),
        },
        [("GET", None), ("PUT", _LONG)],
    ),
    "create_package_policy": (
        lambda gw: gw.create_package_policy(
            name="PP", package={"name": "tcp", "version": "2.3.1"}, agent_policy_id="p1"
        ),
        {("POST", "/package_policies"): _item(_PACKAGE_POLICY)},
        [("POST", _LONG)],
    ),
    "update_package_policy": (
        lambda gw: gw.update_package_policy(package_policy_id="pp1", changes={"name": "Q"}),
        {
            ("GET", "/package_policies/pp1"): _item(_PACKAGE_POLICY),
            ("PUT", "/package_policies/pp1"): _item(_PACKAGE_POLICY),
        },
        [("GET", None), ("PUT", _LONG)],
    ),
    "delete_package_policy": (
        lambda gw: gw.delete_package_policy(package_policy_id="pp1"),
        {("DELETE", "/package_policies/pp1"): {"id": "pp1"}},
        [("DELETE", _LONG)],
    ),
    "create_synthetic_monitor": (
        lambda gw: gw.create_synthetic_monitor(
            type="http",
            name="M",
            private_locations=["L"],
            url="http://example.test",
            host=None,
            inline_script=None,
            schedule=None,
            enabled=False,
            tags=None,
        ),
        {("POST", "/synthetics/monitors"): _MONITOR},
        [("POST", _LONG)],
    ),
    "update_synthetic_monitor": (
        lambda gw: gw.update_synthetic_monitor("m1", name="M"),
        {("PUT", "/synthetics/monitors/m1"): _MONITOR},
        [("PUT", _LONG)],
    ),
    "test_synthetic_monitor": (
        lambda gw: gw.test_synthetic_monitor("m1"),
        {("POST", "m1"): {"testRunId": "r1"}},
        [("POST", _LONG)],
    ),
    "delete_synthetic_monitor": (
        lambda gw: gw.delete_synthetic_monitor("m1"),
        {("DELETE", "/synthetics/monitors"): [{"id": "m1", "deleted": True}]},
        [("DELETE", _LONG)],
    ),
    "update_synthetic_private_location": (
        lambda gw: gw.update_synthetic_private_location("l1", "L"),
        {("PUT", "/private_locations/l1"): _LOCATION},
        [("PUT", _LONG)],
    ),
}

_KEEPS_THE_DEFAULT = {
    "list_installed_packages": (
        lambda gw: gw.list_installed_packages(),
        {("GET", "/epm/packages/installed"): {"items": [], "total": 0}},
        [("GET", None)],
    ),
    "list_agent_policies": (
        lambda gw: gw.list_agent_policies(),
        {("GET", "/agent_policies"): {"items": [], "total": 0}},
        [("GET", None)],
    ),
    "list_outputs": (
        lambda gw: gw.list_outputs(),
        {("GET", "/outputs"): {"items": []}},
        [("GET", None)],
    ),
    "delete_agent_policy": (
        lambda gw: gw.delete_agent_policy("p1"),
        {
            ("GET", "/agent_policies/p1"): _item(_AGENT_POLICY),
            ("POST", "/agent_policies/delete"): {"id": "p1"},
        },
        [("GET", None), ("POST", None)],
    ),
    "upgrade_agent": (
        lambda gw: gw.upgrade_agent(agent_id="a1", version="9.6.0"),
        {("POST", "/agents/a1/upgrade"): {}},
        [("POST", None)],
    ),
    "reassign_agent": (
        lambda gw: gw.reassign_agent(agent_id="a1", policy_id="p1"),
        {
            ("GET", "/agent_policies/p1"): _item(_AGENT_POLICY),
            ("POST", "/agents/a1/reassign"): {},
        },
        [("GET", None), ("POST", None)],
    ),
    "unenroll_agent": (
        lambda gw: gw.unenroll_agent(agent_id="a1"),
        {("POST", "/agents/a1/unenroll"): {}},
        [("POST", None)],
    ),
    "get_synthetic_monitor": (
        lambda gw: gw.get_synthetic_monitor("m1"),
        {("GET", "/synthetics/monitors/m1"): _MONITOR},
        [("GET", None)],
    ),
    "create_synthetic_private_location": (
        lambda gw: gw.create_synthetic_private_location("L", "p1", None),
        {("POST", "/private_locations"): _LOCATION},
        [("POST", None)],
    ),
    "delete_synthetic_private_location": (
        lambda gw: gw.delete_synthetic_private_location("l1"),
        {("DELETE", "/private_locations/l1"): {}},
        [("DELETE", None)],
    ),
}


def test_the_registry_timeout_exceeds_every_install_seen():
    assert REGISTRY_TIMEOUT_S >= 5 * 10.9


@pytest.mark.parametrize(
    ("call", "answers", "expected"),
    _WAITS_FOR_THE_REGISTRY.values(),
    ids=_WAITS_FOR_THE_REGISTRY,
)
def test_a_call_that_can_wait_for_the_registry_sends_the_longer_timeout(call, answers, expected):
    gw, rec = _gateway(answers)
    call(gw)
    assert rec.timeouts() == expected


@pytest.mark.parametrize(
    ("call", "answers", "expected"), _KEEPS_THE_DEFAULT.values(), ids=_KEEPS_THE_DEFAULT
)
def test_every_other_call_keeps_the_client_default(call, answers, expected):
    gw, rec = _gateway(answers)
    call(gw)
    assert rec.timeouts() == expected
