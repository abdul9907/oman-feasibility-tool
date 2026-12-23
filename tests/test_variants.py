"""Products that share a plant type show only the machines they use."""
import pytest

from ofa.knowledge import catalog, equipment, plant, variants
from ofa.knowledge.routes import routes

P = catalog.processes()


def machines(name):
    return {e[1] for e in variants.route_for(catalog.find(name).id).equipment}


def test_every_variant_fits_its_plant_type():
    from ofa.costing.correlations import CORRELATIONS
    assert len(variants.changes()) > 250
    for pid in P:
        r = variants.route_for(pid)                         # raises when a name in variants.txt does not exist
        names = [e[1] for e in r.equipment]
        assert len(names) == len(set(names)), pid
        assert len(names) >= 3 and 3 <= len(r.steps) <= 6, (pid, names, r.steps)
        assert all(e[2] in CORRELATIONS and 0 <= e[0] < len(r.steps) for e in r.equipment), pid
        assert all(m["step"] < len(r.steps) for m in plant.template(pid)["materials"]), pid


@pytest.mark.parametrize("product, absent, present", [
    ("Chlorobenzene", "Cracking furnace", "Chlorination reactors"),
    ("Vinyl chloride monomer", "Hydrocarbon feed storage", "Cracking furnace"),
    ("Iced tea and coffee drinks", "Fruit washing and sorting line", "Brewing and extraction tanks"),
    ("Rose water and floral waters", "Capsule and tablet machine", "Steam distillation stills"),
    ("Laminate flooring and melamine boards", "Veneer dryer", "Multi-opening hot press"),
    ("Baker's yeast", "Crystalliser", "Main fermenters"),
    ("Green steel", "Gas reformer", "Hydrogen gas heater"),
    ("General-purpose and high-impact polystyrene", "Crystalliser / solid-state reactor", "Falling-strand devolatilisers"),
    ("Mancozeb 80 WP", "Extruder / pan granulators", "Final ribbon blender"),
    ("Clinker for export", "Cement mill", "Rotary kiln")])
def test_machines_follow_the_product(product, absent, present):
    names = machines(product)
    assert absent not in names and present in names


def test_the_shared_plant_type_is_not_changed():
    before = [list(r.equipment) for r in routes().values()]
    for pid in P:
        variants.route_for(pid)
    assert before == [list(r.equipment) for r in routes().values()]
    assert "Cracking furnace" in {e[1] for e in routes()["chlorination"].equipment}


def test_a_wrong_name_is_reported():
    with pytest.raises(ValueError, match="no machine"):
        variants.apply(routes()["chlorination"], [("-", "Tablet press")])
    with pytest.raises(ValueError, match="no step"):
        variants.apply(routes()["chlorination"], [(">", "9 Drying")])


def test_drawing_uses_the_steps_of_the_product():
    q = catalog.find("Iced tea and coffee drinks")
    assert "Brewing & filtering" in equipment.steps_of(dict(family=q.route, process=q.id))
    assert equipment.steps_of(dict(family="juice")) == routes()["juice"].steps
