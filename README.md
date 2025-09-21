# GMO Trading Bot

A Python-based automation scaffold for building GMO Coin trading bots. The public edition keeps orchestration, configuration, and operational tooling, but omits the proprietary order-sizing and execution strategy.

## Automated Trading Example

This is an example of automated trading using this strategy.
The red marks indicate the timing of "sell" orders, and the green marks indicate the timing of "buy" orders.

![Trading Screenshot](images/trading_screenshot.png)

## Repository Layout

- `src/gmo_bot/` – production package containing the batching loop, configuration helpers, and CLI entrypoints.
- `src/gmo_bot/services/trading.py` – public data models plus function signatures that strategy plugins must implement.
- `src/gmo_bot/services/strategy.py` – higher-level strategy hooks invoked by the batching loop (stubbed in the public repo).
- `src/gmo_bot/services/plugin.py` – minimal loader that imports a proprietary plugin defined via `GMO_BOT_STRATEGY_MODULE`.
- `data/` – runtime state persisted by the bot (`log/`, `database/`, `database/backups/`).
- `notebooks/` – exploratory analysis notebooks; production logic belongs in `src/`.
- `Dockerfile` / `docker-compose.yml` – container definition for `python -m gmo_bot`.
- `AGENTS.md` – contributor workflow and coding guidelines.

## Prerequisites

- Python 3.12 (recommended) or Docker.
- GMO Coin API credentials stored in `.env` (`GMO_API_KEY`, `GMO_SECRET_KEY`, ...).
- Optional: [uv](https://github.com/astral-sh/uv) for fast virtualenv and dependency management.

## Local Setup

```powershell
uv python install 3.12
uv venv .venv --python 3.12
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
$env:PYTHONPATH = "$PWD\src"
```

Copy `.env` with valid GMO credentials. Without credentials the bot exits immediately and logs an error.

### Selecting Symbols

By default only XRP is configured. To add additional assets:

```python
from gmo_bot import configure_bot
configure_bot(["XRP", "ETH"])  # rebuild configs for multiple symbols
```

Call this before launching the main loop so `Configs` is rebuilt with the desired markets.

## Strategy Plugin

The public repository ships without the trading algorithms. Functions in `gmo_bot/services/trading.py` and `gmo_bot/services/strategy.py` raise `NotImplementedError` until you install a plugin that supplies proprietary logic.
To activate a plugin, set `GMO_BOT_STRATEGY_MODULE` to the fully qualified module path before launching.
The module may either mutate the public services on import or expose a registration hook that returns override mappings like:
`{"trading": {...}, "strategy": {...}}`.

## Running the Bot

- **Local:** `python -m gmo_bot` (continues until interrupted). The loop acquires a file lock to avoid concurrent execution.
- **Docker:**

  ```bash
  docker compose up --build -d
  docker compose logs -f xrp_gmo_bot
  ```

  The compose stack mounts `./data` into the container so logs and Parquet files persist.

## Data & Logs

Runtime artifacts land in `data/`:

- `data/database/order_log.parquet` and `data/database/asset_log.parquet` – canonical order/asset state.
- `data/log/` – timestamped text logs per hostname.
- `data/database/backups/` – periodic snapshots (trimmed automatically).

## Development Notes

- Code follows PEP 8 with type hints; decimal arithmetic is used for price-sensitive logic.
- The batching loop orchestrates API calls and DataFrame persistence. Strategy and pricing hooks are deliberately stubbed in the public repo and must be provided by plugins before running real trades.
- Logging uses structured English messages; excessive API calls are rate-limited with `time.sleep(configs.common.system.api_interval)`.

## Testing

Run `pytest -q` from the repo root. Tests live under `tests/` and mock proprietary strategy components via the plugin loader.

## Docker Image

The bundled image is based on `python:3.12-slim`, installs `requirements.txt`, and launches `python -m gmo_bot`. Adjust volumes or environment variables in `docker-compose.yml` as needed for production.

## Troubleshooting

- **Credentials error:** Ensure `.env` contains valid `GMO_API_KEY` and `GMO_SECRET_KEY`; the bot logs an error and exits otherwise.
- **No strategy plugin:** Stubs raise `NotImplementedError`. Confirm `GMO_BOT_STRATEGY_MODULE` is set and the module exports the required overrides.
- **Concurrent run warning:** Only one process can hold the `lock.txt` file. Remove the lock if a previous run crashed.
- **Data growth:** Periodically archive or prune large files under `data/log/` and `data/database/backups/`.
