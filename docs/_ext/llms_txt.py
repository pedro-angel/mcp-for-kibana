"""Sphinx extension: emit llms.txt and llms-full.txt from the docs' navigation.

The navigation is the hidden toctrees at the end of index.md, read from the
built doctree, so the page list has one source. Links are relative to
llms.txt itself, which sits at the site root, so they resolve under any host
and any path prefix (Read the Docs serves the site under /en/latest/).
llms-full.txt is each page's raw Markdown source, verbatim, rather than a
round trip through rendered HTML. No dependency beyond Sphinx itself.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sphinx import addnodes
from sphinx.application import Sphinx
from sphinx.util import logging

log = logging.getLogger(__name__)

_SITE_TITLE = "mcp-for-kibana"
_SITE_BLURB = (
    "MCP server for Kibana: composable toolboxes over a hexagonal core, "
    "powered by kibana-py. Lets an LLM go from a plain-English request to a "
    "real Kibana dashboard through a small, reliable tool surface."
)

# One-liners for the curated llms.txt index, keyed by docname. Hand-maintained,
# since the page set is small and stable; pages without one get a bare link.
_ONE_LINERS: dict[str, str] = {
    "index": "What mcp-for-kibana is, the design pillars, and status.",
    "user-guide": "Zero to your first talked-into-existence dashboard in ~10 minutes.",
    "tools": "Every MCP tool: tiers, inputs, return shapes, error behavior.",
    "configuration": "Every environment variable, tier semantics, toolbox selection.",
    "deployment": "stdio vs streamable HTTP, docker run, the per-request auth model.",
    "architecture": "Hexagonal layers, toolbox concept, VizSpec-to-Lens translation.",
    "e2e-setup": "Live-model tiers, run on demand: Claude via claude -p, and LM Studio.",
}


def _url(docname: str) -> str:
    # dirhtml: every page is <docname>/index.html, served as <docname>/.
    return "./" if docname == "index" else f"{docname}/"


def _build_finished(app: Sphinx, exception: Exception | None) -> None:
    if exception is not None or app.builder.format != "html":
        return
    env = app.env
    root = env.config.root_doc
    sections: list[tuple[str, list[tuple[str | None, str]]]] = [("Home", [(None, root)])]
    for node in env.get_doctree(root).findall(addnodes.toctree):
        sections.append((node.get("caption") or "Docs", list(node["entries"])))

    index_sections: list[str] = []
    full_parts: list[str] = []
    for caption, entries in sections:
        bullets: list[str] = []
        for explicit_title, docname in entries:
            if docname not in env.titles:  # "self" or an external URL: no page source
                continue
            title = explicit_title or env.titles[docname].astext()
            one_liner = _ONE_LINERS.get(docname, "")
            suffix = f": {one_liner}" if one_liner else ""
            bullets.append(f"- [{title}]({_url(docname)}){suffix}")
            source = Path(env.doc2path(docname))
            text = source.read_text(encoding="utf-8").rstrip()
            rel = source.relative_to(app.srcdir).as_posix()
            full_parts.append(f"<!-- source: {rel} -->\n\n{text}\n")
        index_sections.append(f"## {caption}\n\n" + "\n".join(bullets))

    if len(full_parts) < 2:
        # Fails a -W build: an llms.txt with only the home page means the
        # toctrees in index.md were not found.
        log.warning("llms_txt: found no pages in the toctrees of %s", root)
        return
    outdir = Path(app.outdir)
    llms_txt = f"# {_SITE_TITLE}\n\n> {_SITE_BLURB}\n\n" + "\n\n".join(index_sections) + "\n"
    (outdir / "llms.txt").write_text(llms_txt, encoding="utf-8")
    (outdir / "llms-full.txt").write_text("\n\n---\n\n".join(full_parts) + "\n", encoding="utf-8")
    log.info("llms_txt: wrote llms.txt and llms-full.txt to %s", outdir)


def setup(app: Sphinx) -> dict[str, Any]:
    app.connect("build-finished", _build_finished)
    return {"version": "1", "parallel_read_safe": True, "parallel_write_safe": True}
