"""An app updated in place (Streamlit Community Cloud pulls the new files under the running server) must not mix old and
new modules. Run in a process of its own, because refreshing replaces the modules the other tests hold."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = '''
import importlib, inspect, pkgutil
import ofa
from ofa import freshness, models
for m in pkgutil.walk_packages(ofa.__path__, "ofa."):
    importlib.import_module(m.name)
from ofa.ai import drafter
from ofa.costing import correlations, equipment_list
from ofa.knowledge import equipment

assert freshness.refresh_if_changed() == []                 # nothing changed
# a server that still holds older modules: an old function, a short machine table and the shapes taken from it
drafter.draft_project = lambda industry, product: None
for cid in list(correlations.CORRELATIONS)[20:]:
    del correlations.CORRELATIONS[cid]
equipment.SHAPES = ["pump"]
freshness._LOADED = ()                                       # the files changed on disk
done = freshness.refresh_if_changed()
assert {"ofa.ai.drafter", "ofa.knowledge.equipment", "ofa.costing.correlations"} <= set(done)

from ofa.ai import drafter as d2
from ofa.costing import correlations as c2, equipment_list as l2
from ofa.knowledge import equipment as e2
from ofa import models as m2
assert "family" in inspect.signature(d2.draft_project).parameters
assert len(c2.CORRELATIONS) > 300 and l2.CORRELATIONS is c2.CORRELATIONS
assert {c.kind for c in c2.CORRELATIONS.values()} <= set(e2.SHAPES)       # every machine keeps its own shape
assert m2 is models                                          # projects held in the session stay valid
assert freshness.refresh_if_changed() == []
'''


def test_changed_sources_replace_every_stale_module():
    r = subprocess.run([sys.executable, "-c", SCRIPT], cwd=ROOT, capture_output=True, text=True, timeout=100)
    assert r.returncode == 0, r.stderr[-2000:]
