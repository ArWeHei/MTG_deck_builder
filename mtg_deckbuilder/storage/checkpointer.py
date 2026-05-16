"""Checkpoint persistence helpers for LangGraph."""

from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver


def get_checkpointer(db_path: Path) -> SqliteSaver:
    """Create a SQLite-backed LangGraph checkpointer.

    Args:
        db_path: Path to the checkpoint SQLite database file.

    Returns:
        SqliteSaver: Configured checkpoint saver.
    """

    return SqliteSaver.from_conn_string(str(db_path))
