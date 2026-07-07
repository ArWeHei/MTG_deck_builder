"""Typer CLI entrypoints for collection management and deck generation."""

import logging
from sqlite3 import Connection as SQLiteConnection
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from mtg_deckbuilder.cards.scryfall_client import ScryfallClient
from mtg_deckbuilder.collection.manabox_importer import import_manabox_csv
from mtg_deckbuilder.config import Settings, get_settings
from mtg_deckbuilder.collection.manabox_exporter import export_deck_to_manabox_csv
from mtg_deckbuilder.graph.build import build_graph, build_remainder_graph, build_strategy_graph
from mtg_deckbuilder.llm.factory import get_chat_model
from mtg_deckbuilder.models.deck import DeckCard, DeckResult
from mtg_deckbuilder.storage.cards_repo import CardsRepo
from mtg_deckbuilder.storage.collection_repo import CollectionRepo
from mtg_deckbuilder.storage.db import get_connection
from mtg_deckbuilder.storage.decks_repo import DecksRepo
from mtg_deckbuilder.storage.schema import initialize_schema

# Root CLI application for overall deck-building workflows.
app = typer.Typer(help="Collection-driven MTG EDH deck builder")
# Subcommands for importing and inspecting the local card collection.
collection_app = typer.Typer(help="Collection commands")
# Subcommands for commander discovery and recommendations.
commanders_app = typer.Typer(help="Commander commands")
# Subcommands for listing and managing persisted deck outputs.
decks_app = typer.Typer(help="Saved deck commands")
app.add_typer(collection_app, name="collection")
app.add_typer(commanders_app, name="commanders")
app.add_typer(decks_app, name="decks")

console = Console()


def _configure_logging(level_name: str) -> None:
    """Configure root logging level and format for CLI execution.

    Args:
        level_name: Logging level from settings (for example, INFO or DEBUG).
    """

    level = getattr(logging, level_name.upper(), logging.INFO)
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
        return
    root_logger.setLevel(level)


def _initialize() -> tuple[Settings, SQLiteConnection, CardsRepo, CollectionRepo, DecksRepo]:
    """Create repositories and initialize schema for one CLI command execution.

    Returns:
        tuple[Settings, SQLiteConnection, CardsRepo, CollectionRepo, DecksRepo]:
            Settings, DB connection, cards repo, collection repo, and decks repo.
    """

    settings = get_settings()
    _configure_logging(settings.log_level)
    conn = get_connection(settings.sqlite_path)
    initialize_schema(conn)
    cards_repo = CardsRepo(conn)
    collection_repo = CollectionRepo(conn)
    decks_repo = DecksRepo(conn)
    return settings, conn, cards_repo, collection_repo, decks_repo


def _resolve_commander_id(cards_repo: CardsRepo, commander: str) -> str:
    """Resolve a commander argument (name or id) to a Scryfall card id.

    Args:
        cards_repo: Repository used to look up known cards.
        commander: Commander name or id from CLI input.

    Returns:
        str: Scryfall id for the commander.

    Raises:
        typer.BadParameter: If the commander is not present in the local cache.
    """

    maybe_id = cards_repo.get_card(commander)
    if maybe_id is not None:
        return commander
    row = cards_repo.get_card_by_name(commander)
    if row is None:
        raise typer.BadParameter(f"Commander not found in cached cards: {commander}")
    return str(row["scryfall_id"])


def _validate_llm_configuration() -> None:
    """Validate provider-specific LLM configuration for strategy generation.

    Raises:
        typer.BadParameter: If provider configuration or API key is missing.
    """

    settings = get_settings()
    provider = settings.llm_provider.lower()
    if provider == "openai" and not settings.openai_api_key:
        raise typer.BadParameter("OPENAI_API_KEY is required for strategy generation")
    if provider == "anthropic" and not settings.anthropic_api_key:
        raise typer.BadParameter("ANTHROPIC_API_KEY is required for strategy generation")
    if provider == "google" and not settings.google_api_key:
        raise typer.BadParameter("GOOGLE_API_KEY is required for strategy generation")
    if provider not in {"openai", "anthropic", "google"}:
        raise typer.BadParameter(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")


@collection_app.command("import")
def import_collection(
    csv_path: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False),
    mode: str = typer.Option("replace", help="merge or replace"),
) -> None:
    """Import a ManaBox CSV into the owned-card collection table.

    Args:
        csv_path: Path to the ManaBox CSV export file.
        mode: Import mode, either merge or replace.
    """

    settings, conn, cards_repo, collection_repo, _ = _initialize()
    try:
        client = ScryfallClient(settings.scryfall_base_url)
        result = import_manabox_csv(
            csv_path=csv_path,
            cards_repo=cards_repo,
            collection_repo=collection_repo,
            scryfall_client=client,
            mode=mode,
        )
        conn.commit()
        console.print(
            f"Imported {result.rows_processed} rows ({result.unique_cards} unique Scryfall IDs)."
        )
    finally:
        conn.close()


@collection_app.command("stats")
def collection_stats() -> None:
    """Print aggregate collection statistics."""

    _, conn, _, collection_repo, _ = _initialize()
    try:
        stats = collection_repo.stats()
        table = Table(title="Collection Stats")
        table.add_column("Metric")
        table.add_column("Value")
        table.add_row("Rows", str(stats["rows"]))
        table.add_row("Unique cards", str(stats["unique"]))
        table.add_row("Total copies", str(stats["total"]))
        console.print(table)
    finally:
        conn.close()


@commanders_app.command("suggest")
def suggest_commanders() -> None:
    """Show commander candidates available in the owned collection."""

    _, conn, _, collection_repo, _ = _initialize()
    try:
        rows = collection_repo.find_owned_commander_candidates()
        table = Table(title="Owned Commander Candidates")
        table.add_column("Name")
        table.add_column("Owned")
        table.add_column("Scryfall ID")
        for row in rows[:200]:
            table.add_row(str(row["name"]), str(row["owned"]), str(row["scryfall_id"]))
        console.print(table)
    finally:
        conn.close()


@app.command("build")
def build_deck(
    commander: list[str] = typer.Option(..., "--commander", help="Commander name or Scryfall ID"),
    prompt: str = typer.Option("", "--prompt", help="Extra deckbuilding guidance"),
    save_as: str = typer.Option(..., "--save-as", help="Save deck with this name"),
    export_csv: Path | None = typer.Option(None, "--export-csv", help="Export deck as ManaBox CSV to this path"),
    strategy: bool = typer.Option(
        True,
        "--strategy/--no-strategy",
        help="Generate and choose from three commander-fit strategies before building",
    ),
) -> None:
    """Build a deck from one or more commanders and optional guidance.

    Args:
        commander: One or more commander names or Scryfall ids.
        prompt: Additional user guidance for deck construction.
        save_as: Persisted deck name.
    """

    _, conn, cards_repo, _, decks_repo = _initialize()
    try:
        commander_ids = [_resolve_commander_id(cards_repo, c) for c in commander]
        initial_state = {
            "user_prompt": prompt,
            "commander_ids": commander_ids,
            "color_identity": [],
            "pool_ids": [],
            "selected_ids": [],
            "validation_errors": [],
            "role_quotas": {},
            "card_reasoning": {},
            "strategies": [],
            "selected_strategy": None,
        }

        if strategy:
            _validate_llm_configuration()
            llm = get_chat_model(get_settings())
            strategy_graph = build_strategy_graph(conn, llm)
            state = strategy_graph.invoke(initial_state)
            strategies = state.get("strategies", [])
            if not strategies:
                errs = state.get("validation_errors", [])
                details = f" ({'; '.join(errs)})" if errs else ""
                raise typer.BadParameter(f"Could not generate strategy options{details}")

            strategy_table = Table(title="Choose a Strategy")
            strategy_table.add_column("#")
            strategy_table.add_column("Name")
            strategy_table.add_column("Description")
            strategy_table.add_column("Role Quotas")
            for idx, option in enumerate(strategies, start=1):
                quotas = option.get("role_quotas", {})
                quota_text = (
                    f"r:{quotas.get('ramp', '-')}, d:{quotas.get('draw', '-')}, "
                    f"rm:{quotas.get('removal', '-')}, bw:{quotas.get('board_wipe', '-')}, "
                    f"th:{quotas.get('threats', '-')}, l:{quotas.get('lands', '-')}")
                strategy_table.add_row(
                    str(idx),
                    str(option.get("name", "")),
                    str(option.get("description", "")),
                    quota_text,
                )
            console.print(strategy_table)

            while True:
                selected = typer.prompt("Pick strategy 1-3, or 0 to skip", default="1")
                if selected in {"0", "1", "2", "3"}:
                    break
                console.print("Please choose 0, 1, 2, or 3.", style="yellow")

            if selected != "0":
                chosen = strategies[int(selected) - 1]
                strategy_context = (
                    f"Strategy: {chosen.get('name', '')} - {chosen.get('description', '')}")
                updated_prompt = state.get("user_prompt", "")
                if updated_prompt:
                    updated_prompt = f"{updated_prompt}\n\n{strategy_context}"
                else:
                    updated_prompt = strategy_context
                state["selected_strategy"] = chosen
                state["user_prompt"] = updated_prompt

            remainder_graph = build_remainder_graph(conn, llm=llm)
            state = remainder_graph.invoke(state)
        else:
            graph = build_graph(conn, llm=None)
            state = graph.invoke(initial_state)

        card_rows = cards_repo.get_cards_by_ids(state.get("selected_ids", []))
        lookup = {str(r["scryfall_id"]): r for r in card_rows}
        card_reasoning = state.get("card_reasoning", {})
        cards = [
            DeckCard(
                scryfall_id=sid,
                name=str(lookup[sid]["name"]) if sid in lookup else sid,
                quantity=1,
                role="mainboard",
                reasoning=card_reasoning.get(sid),
            )
            for sid in state.get("selected_ids", [])
        ]

        for cid in commander_ids:
            row = cards_repo.get_card(cid)
            cards.insert(
                0,
                DeckCard(
                    scryfall_id=cid,
                    name=str(row["name"]) if row is not None else cid,
                    quantity=1,
                    role="commander",
                ),
            )

        result = DeckResult(
            name=save_as,
            commander_ids=commander_ids,
            cards=cards,
            validation_errors=state.get("validation_errors", []),
        )

        deck_id = decks_repo.save_deck(result)
        console.print(f"Saved deck as ID {deck_id}")

        if export_csv:
            export_deck_to_manabox_csv(result, export_csv)
            console.print(f"Exported deck as ManaBox CSV to {export_csv}")

        if result.validation_errors:
            console.print("Validation errors:", style="bold red")
            for err in result.validation_errors:
                console.print(f"- {err}")

        table = Table(title="Deck List")
        table.add_column("Role")
        table.add_column("Card")
        table.add_column("Scryfall ID")
        for card in result.cards:
            table.add_row(card.role, card.name, card.scryfall_id)
        console.print(table)
        conn.commit()
    finally:
        conn.close()


@decks_app.command("list")
def list_decks() -> None:
    """List saved decks from local storage."""

    _, conn, _, _, decks_repo = _initialize()
    try:
        rows = decks_repo.list_decks()
        table = Table(title="Saved Decks")
        table.add_column("ID")
        table.add_column("Name")
        table.add_column("Commander")
        table.add_column("Created")
        for row in rows:
            table.add_row(
                str(row["id"]),
                str(row["name"] or ""),
                str(row["commander_scryfall_id"]),
                str(row["created_at"]),
            )
        console.print(table)
    finally:
        conn.close()


@app.command("doctor")
def doctor() -> None:
    """Run environment checks required for CLI usage.

    Raises:
        typer.Exit: With exit code 1 when any check fails.
    """

    settings = get_settings()
    checks: list[tuple[str, bool, str]] = []

    checks.append(("SQLite path configured", bool(settings.sqlite_path), str(settings.sqlite_path)))

    provider = settings.llm_provider.lower()
    if provider == "openai":
        checks.append(("OPENAI_API_KEY present", bool(settings.openai_api_key), ""))
    elif provider == "anthropic":
        checks.append(("ANTHROPIC_API_KEY present", bool(settings.anthropic_api_key), ""))
    elif provider == "google":
        checks.append(("GOOGLE_API_KEY present", bool(settings.google_api_key), ""))
    else:
        checks.append(("LLM_PROVIDER valid", False, provider))

    table = Table(title="Doctor")
    table.add_column("Check")
    table.add_column("Status")
    table.add_column("Info")

    has_failure = False
    for name, ok, info in checks:
        if not ok:
            has_failure = True
        table.add_row(name, "OK" if ok else "FAIL", info)

    console.print(table)
    if has_failure:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
