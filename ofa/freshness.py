"""Load again the tool's own modules after its source files change under a running server.

Streamlit re-runs the page scripts on every interaction, but Python keeps the ``ofa`` modules it imported
earlier. When the app is updated in place (a ``git pull`` on Streamlit Community Cloud, or files copied over a
running local copy), a new page could call an old function, e.g. ``draft_project() got an unexpected keyword
argument``. ``refresh_if_changed`` (called by ``Home.py`` on every run) compares a stamp of the source files
with the stamp taken when the modules were loaded and, if it differs, forgets every loaded ``ofa`` module, so that
the page imports them all afresh. ``ofa.models`` and ``ofa.units`` are kept, so projects held in the session stay valid.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WATCHED = (".py", ".txt", ".csv", ".json")      # code and the data files that modules read once and keep
KEEP = {"ofa", "ofa.models", "ofa.units", "ofa.freshness"}


def stamp() -> tuple:
    out = []
    for f in sorted(x for x in ROOT.rglob("*") if x.suffix in WATCHED):
        try:
            st = f.stat()
        except OSError:
            continue
        out.append((str(f.relative_to(ROOT)), st.st_size, st.st_mtime_ns))
    return tuple(out)


_LOADED = stamp()


def refresh_if_changed() -> list[str]:
    """Forget the loaded ``ofa`` modules if a source file changed, so that the next import reads all of them again.

    Reloading them one by one is not enough: a module reloaded before the one it takes a table from keeps the old
    table (after the update of 23 Dec 2026 most machines were drawn as plain boxes for that reason).
    Returns the names forgotten (empty if nothing changed).
    """
    global _LOADED
    now = stamp()
    if now == _LOADED:
        return []
    names = [n for n in list(sys.modules) if n.startswith("ofa.") and n not in KEEP]
    for n in names:
        sys.modules.pop(n, None)
        parent, _, child = n.rpartition(".")
        if parent in KEEP and hasattr(sys.modules.get(parent), child):
            delattr(sys.modules[parent], child)        # "from ofa import x" would find the old module here
    importlib.invalidate_caches()
    _LOADED = now
    return names
