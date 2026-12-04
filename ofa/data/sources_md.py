"""Render the Oman database as a Markdown reference table (docs/DATA_SOURCES.md)."""
from .registry import STATUS_LABEL, Registry


def render(reg: Registry) -> str:
    out = ["# Oman Economic and Regulatory Data Sources", "",
           "Generated from `ofa/data/seed/oman_parameters.json`. Status legend: " +
           "; ".join(f"**{k}** = {v}" for k, v in STATUS_LABEL.items()), "",
           "| Parameter | Value | Unit | Location | Source | Retrieved | Effective | Status | Conditions / limitations |",
           "|---|---|---|---|---|---|---|---|---|"]
    for p in reg.parameters():
        v = "—" if p["value"] is None else f"{p['value']:g}"
        src = f"[{p['source_org']}]({p['source_url']})" if p["source_url"] else p["source_org"]
        cond = " ".join(x for x in [p["conditions"], p["limitations"]] if x).replace("|", "/")
        out.append(f"| {p['name']} | {v} | {p['unit']} | {p['location']} | {src} | "
                   f"{p['date_retrieved']} | {p['effective']} | {p['status']} | {cond} |")
    out += ["", "## Locations and incentives", ""]
    for loc in reg.locations():
        out.append(f"### {loc['name']} ({loc['kind']}, {loc['governorate']}; port: {loc['nearest_port']})")
        for i in loc["incentives"]:
            out.append(f"- **{i['name']}**: {i['value']} {i['unit']}. {i['conditions']} "
                       f"Source: [{i['source_org']}]({i['source_url']}), retrieved {i['date_retrieved']}.")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    print(render(Registry(":memory:")))
