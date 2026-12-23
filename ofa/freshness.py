"""Reload the tool's own modules after its source files change under a running server.

Streamlit re-runs the page scripts on every interaction, but Python keeps the ``ofa`` modules it imported
earlier. When the app is updated in place (a ``git pull`` on Streamlit Community Cloud, or files copied over a
running local copy), a new page could call an old function, e.g. ``draft_project() got an unexpected keyword
argument``. ``refresh_if_changed`` (called by ``Home.py`` on every run) compares a stamp of the source files
with the stamp taken when the modules were loaded and, if it differs, reloads every loaded ``ofa`` module,
dependencies first. ``ofa.models`` and ``ofa.units`` are kept, so projects held in the session stay valid.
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
    """Reload changed-source ``ofa`` modules; returns the names reloaded (empty if nothing changed)."""
    global _LOADED
    now = stamp()
    if now == _LOADED:
        return []
    # sys.modules keeps import-start order (a module is listed before the modules it imports), so the
    # reverse order reloads dependencies before the modules that bind names from them
    names = [n for n in list(sys.modules) if (n == "ofa" or n.startswith("ofa.")) and n not in KEEP]
    done = []
    for n in reversed(names):
        mod = sys.modules.get(n)
        if mod is None:
            continue
        try:
            importlib.reload(mod)
            done.append(n)
        except Exception:  # noqa: BLE001 - a module that cannot reload is dropped and imported fresh on next use
            sys.modules.pop(n, None)
    _LOADED = now
    return done
