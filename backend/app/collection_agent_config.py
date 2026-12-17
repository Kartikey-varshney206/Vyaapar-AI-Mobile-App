"""Pure, regression-tested Collection agent configuration helpers."""
import copy

DIALOGUE_INSTRUCTION = """Follow the root system prompt as one continuous Collection dialogue. The configured identity first message has already been spoken: never add another greeting, a separate business introduction, or a second name/business verification. After confirmation use the exact purpose/convenience question from the root prompt. Only after both identity confirmation and clear permission to speak, call get_collection_context with the runtime-bound IDs and truthful flags. Only verified=true with both matching IDs permits invoice amount/due-date discussion. All amounts must come from that response, not knowledge-base files. The source is a historical demo snapshot, not today's debt. Keep all unpaid/promise, already-paid report, dispute, extension/partial request, callback, wrong-person/third-party and opt-out branches in this same dialogue. Never approve requests or change accounting records. Call record_collection_outcome for actual reports only; claim saving only after success=true. On lookup failure do not retry the same failed lookup or stall: explain the limitation briefly, attempt CONTEXT_UNAVAILABLE logging once if available, thank and end. If logging fails, do not retry or claim saved/human follow-up arranged. Preserve conversational state across interruptions; if permission has already been clearly given, do not repeat the purpose question. End using the inherited end_call tool after the closing sentence."""


def coherent_workflow(workflow):
    """Keep the existing start/first node IDs and metadata, not their bad prompts.

    The old three nodes only changed prompts; they did not implement unique tools
    or business actions. Their branches now remain in one inherited root dialogue.
    Refuse unrelated node types rather than silently discarding custom logic.
    """
    w = copy.deepcopy(workflow or {})
    nodes, edges = w.get("nodes", {}), w.get("edges", {})
    if "start_node" not in nodes:
        raise ValueError("Expected the existing Collection start node")
    outgoing = [(key, edge) for key, edge in edges.items() if edge.get("source") == "start_node"]
    if len(outgoing) != 1:
        raise ValueError("Expected one start edge")
    edge_id, edge = outgoing[0]
    node_id = edge["target"]
    for key, node in nodes.items():
        if key != "start_node" and (node.get("type") != "override_agent" or
                                    node.get("additional_tool_ids") or node.get("additional_knowledge_base")):
            raise ValueError("Collection workflow has additional logic requiring review")
    if w.get("subgraphs") or w.get("frames"):
        raise ValueError("Collection workflow contains custom subgraphs/frames requiring review")
    dialogue = copy.deepcopy(nodes[node_id])
    dialogue.update(label="Verified Collection Dialogue", edge_order=[],
                    additional_prompt=DIALOGUE_INSTRUCTION, conversation_config={})
    start = copy.deepcopy(nodes["start_node"])
    start["edge_order"] = [edge_id]
    edge["forward_condition"] = {"type": "unconditional", "label": None, "exit_slot": {"type": "any"}}
    w.update(nodes={"start_node": start, node_id: dialogue}, edges={edge_id: edge})
    return w
