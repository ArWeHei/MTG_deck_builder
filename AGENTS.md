# AGENTS.md

## Purpose
This repository contains an MTG Commander deck builder driven by a local card collection, Scryfall data, and an LLM-guided LangGraph workflow.

## Repository Structure
- `mtg_deckbuilder/`: Main Python package.
- `mtg_deckbuilder/config.py`: App settings and environment-driven configuration.
- `mtg_deckbuilder/cards/`: External card data access (Scryfall client).
- `mtg_deckbuilder/cli/`: Typer CLI entrypoint and commands.
- `mtg_deckbuilder/collection/`: Collection import logic (for example, ManaBox CSV import).
- `mtg_deckbuilder/graph/`: LangGraph workflow composition, nodes, and graph state definitions.
- `mtg_deckbuilder/llm/`: LLM provider factory and prompt definitions.
- `mtg_deckbuilder/models/`: Pydantic domain models for cards, collections, and decks.
- `mtg_deckbuilder/storage/`: SQLite schema, repositories, and checkpoint persistence.
- `tests/`: Test suite (schema and integration tests).
- `tests/fixtures/`: Test fixture CSV files.
- `pyproject.toml`: Python project metadata, dependencies, lint/type/test config.
- `Containerfile`: Container build definition.
- `compose.yaml`: Docker Compose service for running deck builds.

## Core Technologies
- Python 3.13
- Typer (`mtg` CLI)
- Pydantic + pydantic-settings
- LangGraph + LangChain provider integrations
- HTTPX for API calls
- SQLite for local persistence/checkpointing

## Tooling Used
### Dependency and environment management
- `uv` is used in the container build to create/install the environment.
- Packaging/build metadata is defined via `setuptools` in `pyproject.toml`.

### Developer tools
- `ruff` for linting
- `black` for formatting
- `mypy` for static typing
- `pytest` and `pytest-asyncio` for testing
- `respx` for HTTP mocking in tests

### Source control tooling
- Git LFS is used in this repository for large tracked assets.
- Ensure Git LFS is installed before cloning or pulling: `git lfs install`

### Runtime and operations
- Local CLI entrypoint: `python -m mtg_deckbuilder.cli` or installed script `mtg`
- Container runtime: Docker using `Containerfile`
- Compose orchestration: `compose.yaml`

## Common Commands
- Install (editable): `pip install -e .`
- Install dev deps: `pip install -e .[dev]`
- Run CLI help: `mtg --help`
- Run tests: `pytest`
- Lint: `ruff check .`
- Format: `black .`
- Type check: `mypy mtg_deckbuilder`

## Running Python Commands
- From repository root, prefer module execution to ensure package-relative imports work:
	- `python -m mtg_deckbuilder.cli --help`
	- `python -m pytest`

### Using the existing `.venv` with `uv`
- This repository already has `.venv/` at the root.
- Use `uv` to create or refresh the virtual environment metadata first:
	- `uv venv .venv`
- Then activate `.venv` in your shell:
	- Git Bash: `source .venv/Scripts/activate`
	- PowerShell: `.venv\\Scripts\\Activate.ps1`
	- cmd.exe: `.venv\\Scripts\\activate.bat`
- After activation, run tooling through the active environment with `uv run --active ...`.
- Example commands after activation:
	- `uv run --active python -m mtg_deckbuilder.cli --help`
	- `uv run --active pytest`
	- `uv run --active ruff check .`

- If using `uv` without activating `.venv` first, run commands inside the managed environment:
	- `uv run python -m mtg_deckbuilder.cli --help`
	- `uv run pytest`
- If using a virtual environment, activate it first and then run `python ...` commands.

## Notes For Agents
- Use docstrings in Google style throughout the repository for modules, classes, and public functions/methods.
- Include `Args:`, `Returns:`, and `Raises:` sections when applicable.
- Keep docstrings concise and focused on behavior/contract rather than implementation details.
- Use structured logging with multiple levels.
- Reserve TRACE level for complete API call logging (request and response metadata/payloads where safe).
- Log workflow progress and major logical steps at `INFO` level.
- Use DEBUG level for low-level logical flow, state transitions, and internal decision details.
- Log every LLM query payload and every LLM response payload at DEBUG level.
- Example:
	```python
	def build_deck(commander: str, budget: int) -> list[str]:
	    """Builds a deck recommendation for a commander.

	    Args:
	        commander: Commander name used as the build anchor.
	        budget: Maximum budget in USD for card selection.

	    Returns:
	        A list of recommended card names.

	    Raises:
	        ValueError: If commander is empty or budget is negative.
	    """
	```
- Keep business logic in package modules and leave CLI thin.
- Prefer repositories in `storage/` for DB reads/writes over ad hoc SQL in other layers.
- Keep graph node interfaces explicit via models in `models/` and state definitions in `graph/state.py`.
- Add or update tests in `tests/` when behavior changes.
