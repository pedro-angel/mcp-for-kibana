#!/bin/sh
# Install a published release from PyPI into a fresh venv, start its server over
# stdio and list its tools: what a user who runs `pip install mcp-for-kibana` gets,
# checked after the release workflow publishes it. PyPI can take a minute to
# serve a new file, so the install is retried.
# usage: scripts/checks/pypi-smoke.sh <version>
set -eu
VERSION="${1:?usage: pypi-smoke.sh <version>}"
ATTEMPTS="${PYPI_SMOKE_ATTEMPTS:-10}"
venv=$(mktemp -d)
trap 'rm -rf "$venv"' EXIT
python3 -m venv "$venv"

i=1
until "$venv/bin/pip" install --quiet --no-cache-dir --index-url https://pypi.org/simple/ \
  "mcp-for-kibana==$VERSION"; do
  if [ "$i" -ge "$ATTEMPTS" ]; then
    echo "FAIL: mcp-for-kibana==$VERSION did not install from PyPI after $ATTEMPTS attempts" >&2
    exit 1
  fi
  echo "mcp-for-kibana==$VERSION not installable yet (attempt $i of $ATTEMPTS); retrying in 30 s"
  i=$((i + 1))
  sleep 30
done

cd /  # off any checkout, so only the installed package can answer
# The server needs a Kibana URL and key to start; listing tools never calls Kibana.
KIBANA_URL=http://127.0.0.1:9 KIBANA_API_KEY=pypi-smoke "$venv/bin/python" - "$venv/bin/mcp-for-kibana" "$VERSION" <<'PY'
import asyncio
import os
import sys
from importlib.metadata import version

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

server, expected = sys.argv[1], sys.argv[2]
installed = version("mcp-for-kibana")
assert installed == expected, f"installed {installed}, expected {expected}"


async def main() -> None:
    env = {k: os.environ[k] for k in ("PATH", "KIBANA_URL", "KIBANA_API_KEY")}
    async with Client(StdioTransport(command=server, args=[], env=env)) as client:
        tools = await client.list_tools()
    assert tools, "the installed server lists no tools"
    print(f"pypi-smoke: OK: mcp-for-kibana {installed} from PyPI lists {len(tools)} tools")


asyncio.run(main())
PY
