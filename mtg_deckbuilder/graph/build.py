"""Graph assembly utilities for the deck-building workflow."""

import sqlite3
from functools import partial

from langgraph.graph import END, START, StateGraph

from mtg_deckbuilder.graph.nodes import (
    analyze_theme_node,
    build_mana_base_node,
    build_pool_node,
    curate_deck_node,
    load_commander_node,
    validate_deck_node,
)
from mtg_deckbuilder.graph.state import DeckBuildState


def build_graph(conn: sqlite3.Connection):
    """Build and compile the LangGraph deck-building pipeline.

    Args:
        conn: Open SQLite connection used by graph nodes.

    Returns:
        Any: Compiled LangGraph application.
    """

    graph = StateGraph(DeckBuildState)

    graph.add_node("load_commander", partial(load_commander_node, conn=conn))
    graph.add_node("build_pool", partial(build_pool_node, conn=conn))
    graph.add_node("analyze_theme", analyze_theme_node)
    graph.add_node("curate_deck", partial(curate_deck_node, conn=conn))
    graph.add_node("build_mana_base", partial(build_mana_base_node, conn=conn))
    graph.add_node("validate_deck", partial(validate_deck_node, conn=conn))

    graph.add_edge(START, "load_commander")
    graph.add_edge("load_commander", "build_pool")
    graph.add_edge("build_pool", "analyze_theme")
    graph.add_edge("analyze_theme", "curate_deck")
    graph.add_edge("curate_deck", "build_mana_base")
    graph.add_edge("build_mana_base", "validate_deck")
    graph.add_edge("validate_deck", END)

    return graph.compile()
