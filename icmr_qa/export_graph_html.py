"""Reusable export of an interactive HTML graph view."""
import json
import os

from icmr_qa.config import DATA_DIR, GRAPH_FILE

COLORS = {
    "Condition": "#e4572e", "Symptom": "#f3a712", "Investigation": "#29b6f6",
    "Drug": "#43a047", "Procedure": "#8e24aa", "Complication": "#6d4c41",
    "RiskFactor": "#546e7a", "CareLevel": "#00897b",
}


def export_graph_html(term=""):
    with open(GRAPH_FILE, encoding="utf-8") as source:
        data = json.load(source)
    nodes = {node["key"]: node for node in data["nodes"]}
    degree = {}
    for edge in data["edges"]:
        for key in (edge["head"], edge["tail"]):
            degree[key] = degree.get(key, 0) + 1

    term = term.casefold()
    conditions = [key for key, node in nodes.items() if node["type"] == "Condition"]
    matched = [key for key in conditions if term and term in nodes[key]["name"].casefold()]
    selected = matched or sorted(conditions, key=lambda key: -degree.get(key, 0))[:4]
    selected = set(selected)

    view_nodes, view_edges, used = [], [], set()
    for edge in data["edges"]:
        if edge["head"] in selected or edge["tail"] in selected:
            used.update((edge["head"], edge["tail"]))
            view_edges.append({
                "from": edge["head"], "to": edge["tail"], "label": edge["rel"], "arrows": "to",
                "title": f"{edge.get('evidence')} ({edge.get('source')} p.{edge.get('page')})",
            })
    for key in used | selected:
        node = nodes[key]
        view_nodes.append({
            "id": key, "label": node["name"], "color": COLORS.get(node["type"], "#999"),
            "title": node["type"], "font": {"color": "#fff"},
        })

    html = f"""<!doctype html><html><head><meta charset="utf-8"><title>ICMR graph</title>
<script src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>
<style>body{{margin:0;font-family:sans-serif}}#g{{height:100vh}}</style></head><body><div id="g"></div>
<script>new vis.Network(document.getElementById('g'),
{{nodes:new vis.DataSet({json.dumps(view_nodes)}),edges:new vis.DataSet({json.dumps(view_edges)})}},
{{physics:{{stabilization:true}},edges:{{font:{{size:10}},smooth:true}},nodes:{{shape:'dot',size:16}}}});</script>
</body></html>"""
    os.makedirs(DATA_DIR, exist_ok=True)
    output = os.path.join(DATA_DIR, "graph_view.html")
    with open(output, "w", encoding="utf-8") as target:
        target.write(html)
    print(f"wrote {output}: {len(view_nodes)} nodes, {len(view_edges)} edges")
    return output
