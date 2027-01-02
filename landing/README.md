# mcp-for-kibana site

GitHub Pages serves the `gh-pages` branch at
<https://pedro-angel.github.io/mcp-for-kibana/>.

| Path | What it is | Changed where |
|---|---|---|
| [`index.html`](index.html) | The landing page about the server, written by hand | `landing/` on `main` |
| [`check_facts.py`](check_facts.py) | Checks the landing page's version, Kibana versions, toolboxes and measured numbers against the server source at its release tag and the study data (`python3 check_facts.py`; `--self-test` shows it catches a wrong fact) | `landing/` on `main` |
| `README.md` | This file | `landing/` on `main` |
| [`studies/mcp-savings/`](https://github.com/pedro-angel/mcp-for-kibana/tree/gh-pages/studies/mcp-savings) | The MCP savings study: results page, data, frozen harness and analysis | `gh-pages` only |

Never edit the files of `landing/` on `gh-pages`: after each release, `scripts/site.sh publish`
copies them there from the release tag, byte for byte, and touches nothing else ("Releases" in
`AGENTS.md`). The studies and their data live on `gh-pages` alone. Each study has its own folder
under `studies/` and is linked from the landing page's studies list.
