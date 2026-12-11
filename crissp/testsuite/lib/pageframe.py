"""The page around a session page's content, in the shared look (crissp/look): its stylesheet, the type and the water
built in (so a page also works alone, loading nothing), and the shared top bar with the product's name. Used by the
session pages (lib/sessionview.py) and the measured work (lib/measure.py). Standard library only."""

import base64
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project

ROOT = project.root()  # the project whose pages these are (CRISSP_ROOT, or the current directory)
LOOK = Path(__file__).resolve().parents[2] / "look"  # the shared look, beside this engine
DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"  # the pages' stylesheets (F-94)

STYLE = (DASHBOARD / "sessions.css").read_text(encoding="utf-8")  # F-94: a file linters read

# The water of the shared look (crissp/look/water.js, plain WebGL), built into these pages so they also work alone.
WATER_JS = LOOK / "water.js"


def water() -> str:
    return WATER_JS.read_text(encoding="utf-8") if WATER_JS.is_file() else ""


# The shared look's type, Figtree (OFL-1.1, crissp/look/LICENSE-figtree.txt), inside the page: it loads nothing.
FONT = LOOK / "figtree-latin-variable.woff2"


def product() -> tuple[str, str]:
    """The product's name and monogram, as the dashboard has them (crissp/testsuite/suites.json)."""
    try:
        conf = json.loads((ROOT / "crissp" / "testsuite" / "suites.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        conf = {}
    name = conf.get("product", ROOT.name)
    return name, conf.get("monogram", name[:1].upper())


def top_bar(title: str) -> str:
    """The shared top bar (E3-F1-01): the brand, and the sections nav that the shared look fills (Sessions open)."""
    name, mono = product()
    return (
        f"<header class=top><div class=brand><span class=logo>{html.escape(mono)}</span><div><h1>{html.escape(name)} "
        f"· Sessions</h1><p>{html.escape(title)}</p></div></div>"
        f'<nav class="sections" aria-label="Sections" data-current="sessions"></nav><button id=theme class=ghost '
        f'title="Light / dark" aria-label="Light or dark">◐</button></header>'
    )


def font_face() -> str:
    data = base64.b64encode(FONT.read_bytes()).decode() if FONT.is_file() else ""
    return (
        f'@font-face{{font-family:"Figtree";font-style:normal;font-display:swap;font-weight:300 900;'
        f'src:url(data:font/woff2;base64,{data}) format("woff2")}}'
        if data
        else ""
    )


def page(title: str, body: str) -> str:
    """A page in the shared look under its top bar: dark by default (light when chosen, remembered), water underneath."""
    return (
        f'<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,'
        f'initial-scale=1"><title>{html.escape(title)}</title><script src=../../look/look.js></script><style>{font_face()}{STYLE}'
        f"</style><div class=water aria-hidden=true><canvas></canvas><i></i></div>{top_bar(title)}<main>{body}</main>"
        f"<script>{water()}</script></html>"
    )
