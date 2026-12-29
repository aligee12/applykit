"""LangGraph wiring.

load_inputs -> understand_job -> compose   (plain code: every message straight from the playbook)
            -> tailor_hook  \\
            -> write_upwork  >  optional AI steps; each one does nothing unless it was asked for
            -> resume_gaps  /
            -> finalize
"""
from __future__ import annotations

from typing import Callable

from langgraph.graph import END, START, StateGraph

from graph import nodes
from graph.state import AppState, UserInputs


def build_graph():
    g = StateGraph(AppState)
    g.add_node("load_inputs", nodes.load_inputs)
    g.add_node("understand_job", nodes.understand_job)
    g.add_node("compose", nodes.compose)
    g.add_node("tailor_hook", nodes.tailor_hook)
    g.add_node("write_upwork", nodes.write_upwork)
    g.add_node("resume_gaps", nodes.resume_gaps)
    g.add_node("finalize", nodes.finalize)

    g.add_edge(START, "load_inputs")
    g.add_edge("load_inputs", "understand_job")
    g.add_edge("understand_job", "compose")
    for step in ("tailor_hook", "write_upwork", "resume_gaps"):
        g.add_edge("compose", step)
    g.add_edge(["tailor_hook", "write_upwork", "resume_gaps"], "finalize")
    g.add_edge("finalize", END)
    return g.compile()


GRAPH = build_graph()


def run(job_text: str, user_inputs: UserInputs | None = None, channels: list[str] | None = None,
        progress: Callable[[str], None] | None = None) -> AppState:
    state = AppState(job_text=job_text or "", user_inputs=user_inputs or UserInputs(),
                     requested_channels=channels or ["auto"])
    out = GRAPH.invoke(state, {"configurable": {"progress": progress}, "recursion_limit": 40})
    return AppState(**out)
