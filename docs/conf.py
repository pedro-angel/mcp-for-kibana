"""Sphinx configuration for the mcp-for-kibana docs.

Same stack as kibana-py: Sphinx with the Furo theme, Markdown pages read by
MyST, and Mermaid diagrams. The pages stay plain Markdown under docs/, because
the server also serves some of them verbatim as docs:// resources
(src/kibana_mcp/adapters/mcp/docs_resources.py). Navigation lives in the
hidden toctrees at the end of index.md.

Build: `make docs` (strict: any warning fails), preview: `make docs-serve`.
The dirhtml builder keeps the /page/ URLs the earlier MkDocs site published.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "_ext"))

project = "mcp-for-kibana"
author = "mcp-for-kibana contributors"
copyright = "2026, mcp-for-kibana contributors"

extensions = [
    "myst_parser",
    "sphinx_copybutton",
    "sphinxcontrib.mermaid",
    "llms_txt",
]

source_suffix = {".md": "markdown"}
root_doc = "index"
exclude_patterns = ["_build", "_ext", "examples", "conf.py"]

# ```mermaid fences render as diagrams, as they did under MkDocs.
myst_fence_as_directive = ["mermaid"]
# Size each diagram to its content; the extension's fixed 500px box left wide
# diagrams small inside blank space.
mermaid_height = "auto"
# Slug anchors for headings, so links such as tools.md#tiers-and-annotations resolve.
myst_heading_anchors = 6

html_theme = "furo"
html_title = "mcp-for-kibana"
html_theme_options = {
    "source_repository": "https://github.com/pedro-angel/mcp-for-kibana/",
    "source_branch": "main",
    "source_directory": "docs/",
    "navigation_with_keys": True,
}


def setup(app):  # noqa: ANN001, ANN201 - Sphinx's extension hook
    # tools.md marks JSON-with-comments examples as ```jsonc, which Pygments
    # has no lexer for; the JavaScript lexer reads comments and object literals.
    from pygments.lexers import JavascriptLexer

    app.add_lexer("jsonc", JavascriptLexer)
