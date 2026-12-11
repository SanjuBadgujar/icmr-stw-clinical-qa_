import json

import streamlit as st

from icmr_qa.ui.pagination import paginated_items


def graphviz_for_facts(facts):
    """Build a question-focused Graphviz diagram from retrieved graph facts."""
    colors = {
        "Symptom": "#f3a712", "Investigation": "#29b6f6", "Drug": "#43a047",
        "Procedure": "#8e24aa", "Complication": "#6d4c41", "RiskFactor": "#546e7a",
        "CareLevel": "#00897b",
    }
    dot = [
        "digraph ICMR {",
        'graph [rankdir=LR, bgcolor="transparent", pad="0.25", nodesep="0.45", ranksep="0.8"];',
        'node [shape=box, style="rounded,filled", fontname="Arial", fontsize=10, margin="0.14,0.09"];',
        'edge [fontname="Arial", fontsize=9, color="#718894", fontcolor="#48616d", arrowsize=0.75];',
    ]
    node_ids = {}

    def add_node(name, kind):
        key = (str(name), str(kind))
        if key not in node_ids:
            node_id = f"n{len(node_ids)}"
            node_ids[key] = node_id
            is_condition = kind == "Condition"
            fill = "#0b6f75" if is_condition else colors.get(kind, "#8295a0")
            font = "#ffffff" if is_condition else "#102b3a"
            label = f"{name}\n({kind})"
            dot.append(
                f"{node_id} [label={json.dumps(label, ensure_ascii=False)}, "
                f"fillcolor={json.dumps(fill)}, fontcolor={json.dumps(font)}, color={json.dumps(fill)}];"
            )
        return node_ids[key]

    for fact in facts:
        condition = add_node(fact.get("condition", "Condition"), "Condition")
        entity = add_node(fact.get("entity", "Entity"), fact.get("entity_type", "Entity"))
        source, target = (condition, entity) if fact.get("outgoing", True) else (entity, condition)
        relation = str(fact.get("relation", "RELATED_TO"))
        title = f"{fact.get('source', 'ICMR source')} p.{fact.get('page', '—')}"
        dot.append(
            f"{source} -> {target} [label={json.dumps(relation)}, "
            f"tooltip={json.dumps(title, ensure_ascii=False)}];"
        )
    dot.append("}")
    return "\n".join(dot)


def render_graph_view(facts):
    if not facts:
        st.info("No graph facts were retrieved. Enable ‘Include knowledge graph’ in the sidebar and try a related question.")
        return

    st.caption(f"Explore {len(facts)} facts. Conditions are teal; arrows show relationship direction.")
    page_facts = paginated_items(facts, key="graph_facts", page_size=10)
    st.graphviz_chart(graphviz_for_facts(page_facts), use_container_width=True)
    with st.expander("View these graph facts as a table"):
        st.dataframe(page_facts, use_container_width=True, hide_index=True)
