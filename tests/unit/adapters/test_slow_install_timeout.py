"""Calls that install a package inside one Kibana request get a longer timeout (D68).

`install_package`, and an agent policy create or update with monitoring on (Kibana
installs or upgrades elastic_agent first), took up to 10.9 s against the client's
10 s default. These tests drive a real kibana-py client whose transport records
each request's timeout, so they prove what reaches the wire, not a call on a fake.
"""

from types import SimpleNamespace

import kibana
import pytest
from elastic_transport import ApiResponseMeta, HttpHeaders, NodeConfig, ObjectApiResponse

from kibana_mcp.adapters.kibana.gateway import SLOW_INSTALL_TIMEOUT_S, KibanaPyGateway

_POLICY = {"id": "p1", "name": "P", "namespace": "default", "monitoring_enabled": []}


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

    def timeout_of(self, method, part):
        (call,) = [c for c in self.calls if c.method == method and part in c.target]
        return getattr(call, "request_timeout", None)


def _gateway(answers):
    client = kibana.Kibana("http://127.0.0.1:9", api_key="unit")
    recorder = _Recorder(answers)
    client._transport = recorder  # options() clones share it
    return KibanaPyGateway(client), recorder


def test_the_slow_install_timeout_exceeds_every_install_seen():
    assert SLOW_INSTALL_TIMEOUT_S >= 5 * 10.9


def test_install_package_sends_the_slow_install_timeout():
    gw, rec = _gateway(
        {
            ("GET", "/epm/packages/tcp"): {
                "item": {
                    "name": "tcp",
                    "status": "not_installed",
                    "version": "2.3.1",
                    "latestVersion": "2.3.1",
                }
            },
            ("POST", "/epm/packages/tcp"): {"items": []},
        }
    )
    gw.install_package(name="tcp")
    assert rec.timeout_of("POST", "/epm/packages/tcp") == SLOW_INSTALL_TIMEOUT_S
    # The reads keep the client's default: only the install is slow.
    assert all(getattr(c, "request_timeout", None) is None for c in rec.calls if c.method == "GET")


@pytest.mark.parametrize(
    ("monitoring", "expected"), [(["logs"], SLOW_INSTALL_TIMEOUT_S), (None, None)]
)
def test_create_agent_policy_is_slow_only_with_monitoring(monitoring, expected):
    gw, rec = _gateway({("POST", "/agent_policies"): {"item": _POLICY}})
    gw.create_agent_policy(name="P", namespace="default", monitoring_enabled=monitoring)
    assert rec.timeout_of("POST", "/agent_policies") == expected


@pytest.mark.parametrize(
    ("monitoring", "expected"), [(["metrics"], SLOW_INSTALL_TIMEOUT_S), ([], None)]
)
def test_update_agent_policy_is_slow_only_with_monitoring(monitoring, expected):
    stored = {**_POLICY, "monitoring_enabled": monitoring}
    gw, rec = _gateway(
        {
            ("GET", "/agent_policies/p1"): {"item": stored},
            ("PUT", "/agent_policies/p1"): {"item": stored},
        }
    )
    gw.update_agent_policy("p1", {"description": "d"})
    assert rec.timeout_of("PUT", "/agent_policies/p1") == expected
