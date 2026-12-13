"""An in-place update of the source files must not leave old modules behind new pages."""
import inspect
import os
import time

from ofa import freshness


def test_changed_sources_reload_stale_modules():
    from ofa.ai import drafter
    from ofa.knowledge import equipment
    real = drafter.draft_project
    # simulate a server that still holds an older module: an old function and old process families
    drafter.draft_project = lambda industry, product, capacity_value, capacity_unit, location_id, reg: None
    equipment.FAMILIES.pop("agro_dry_formulation", None)
    f = freshness.ROOT / "ai" / "drafter.py"
    st = f.stat()
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))       # the file "changed" on disk
    try:
        done = freshness.refresh_if_changed()
        assert "ofa.ai.drafter" in done and "ofa.knowledge.equipment" in done
        from ofa.ai import drafter as d2
        from ofa.knowledge import equipment as e2
        assert "family" in inspect.signature(d2.draft_project).parameters
        assert "agro_dry_formulation" in e2.FAMILIES
        assert e2.recognize("Sulfur 80 WDG", "Other")["family"] == "agro_dry_formulation"
        assert freshness.refresh_if_changed() == []                    # nothing changed since
    finally:
        os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
        freshness._LOADED = freshness.stamp()
        if "family" not in inspect.signature(drafter.draft_project).parameters:
            drafter.draft_project = real
