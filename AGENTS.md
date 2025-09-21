# Repository Guidelines

## Project Structure & Module Organization
- `src/gmo_bot/batching.py` centralizes the trading/batching loop; extend helpers under `src/gmo_bot/` without fragmenting batching flows.
- `src/gmo_bot/config.py` builds reusable configs and shared path helpers; call `configure_bot()` to target multiple assets.
- `src/gmo_bot/__main__.py` exposes the package entrypoint so `python -m gmo_bot` works; runtime data persists under `data/` (`log/`, `database/backups/`).
- `notebooks/` holds exploratory `read_log_*.ipynb`; production logic and shared utilities belong in `src/`.
- `.env` at the repo root supplies GMO keys; keep real credentials out of Git.

## Build, Test, and Development Commands
- `uv python install 3.12` once, then `uv venv .venv --python 3.12`; activate via `.venv\Scripts\Activate.ps1` and install deps with `uv pip install -r requirements.txt`.
- After activation set `$env:PYTHONPATH = "$PWD\src"` (PowerShell) and launch locally using `python -m gmo_bot`. (the bot exits early if GMO_API_KEY or GMO_SECRET_KEY is missing).
- `docker compose up --build -d` rebuilds on Python 3.12 and starts `xrp_gmo_bot`; stream logs with `docker compose logs -f xrp_gmo_bot`. Use `from gmo_bot import configure_bot` to rebuild configs for other symbols (e.g., `configure_bot(["XRP", "ETH"])`).

## Coding Style & Naming Conventions
- Follow PEP 8 with 4-space indents and explicit type hints; keep monetary math in `Decimal`.
- Classes stay `CamelCase`, callables `snake_case`, constants `UPPER_SNAKE`.
- Share cross-cutting helpers via submodules (e.g., `services/`, `config.py`) rather than notebooks or inline literals.

## Testing Guidelines
- Mirror the package layout under `tests/`; name files `test_<feature>.py` and functions `test_<behavior>()`.
- Run `pytest -q`; mock `requests` and filesystem writes so tests stay deterministic and offline.
- Cover order selection, rate calculations, and backup rotation; target >80% coverage on new or changed logic.

## Commit & Pull Request Guidelines
- Keep commit subjects imperative and <=72 chars (e.g., `Refine spread guard thresholds`) with bodies noting risk and test evidence.
- PRs should summarise strategy impacts, link tickets, and attach relevant logs/notebook screenshots when tuning models.
- Before review, confirm `.env`, `data/`, and transient notebook outputs remain excluded from commits.

## Security & Configuration Tips
- Rotate GMO API keys regularly and distribute through encrypted channels; never embed secrets in code or notebooks.
- Archive or prune large `data/log` files and encrypt any exports from `data/database/backups` before external sharing.
