"""Configuration helpers for the GMO bot."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Dict, Iterable, MutableMapping, Sequence
import logging
import math
import os
import socket
import tempfile

import joblib
from pydantic import BaseModel, PrivateAttr


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "data"
DATABASE_ROOT = DATA_ROOT / "database"
LOG_ROOT = DATA_ROOT / "log"


class MarketConfig(BaseModel):
    symbol: str = "XRP"
    exchange: str = "GMO"
    size_tick: Decimal = Decimal("1")
    price_tick: Decimal = Decimal("0.001")
    max_pool_num: int = 100
    fee: Decimal = Decimal("-0.0001")


class RateConfig(BaseModel):
    lower_rate: Decimal = Decimal("0.997")
    lower_rate_atr_buy: Decimal = Decimal("0.1")
    higher_rate_atr_sell: Decimal = Decimal("0.5")
    margin_rate: Decimal = Decimal("0.002")
    r_anual: Decimal = Decimal("100")
    asset_anual: Decimal = Decimal("50")
    interval_min: Decimal = Decimal("0.25")
    initial_buy_money: int = 1000
    initial_sell_money: Decimal = Decimal("1000")
    upper_prices_gap: Decimal = Decimal("0.0011")
    lower_prices_gap: Decimal = Decimal("0.001")
    far_too_high_border: Decimal = Decimal("200")
    far_too_low_border: Decimal = Decimal("30")

    @property
    def interval_sec(self) -> int:
        return int(self.interval_min * 60)

    @property
    def r_per_minute(self) -> Decimal:
        minutes_per_year = Decimal(365 * 24 * 60)
        return (Decimal(1) + self.r_anual / Decimal(100)) ** (Decimal(1) / minutes_per_year) - Decimal(1)

    @property
    def r_per_interval(self) -> Decimal:
        return (Decimal(1) + self.r_per_minute) ** self.interval_min - Decimal(1)

    @property
    def asset_per_minute(self) -> Decimal:
        minutes_per_year = Decimal(365 * 24 * 60)
        return (Decimal(1) + self.asset_anual / Decimal(100)) ** (Decimal(1) / minutes_per_year) - Decimal(1)

    @property
    def required_minutes_to_exceed_gap(self) -> Decimal:
        base = float(1 + self.r_per_minute)
        target = float(1 + self.upper_prices_gap)
        if base <= 1:
            return Decimal("Infinity")
        return Decimal(str(math.ceil(math.log(target) / math.log(base))))

class LogPaths(BaseModel):
    _database_folder: Path = PrivateAttr()
    _log_folder: Path = PrivateAttr()
    hostname: str = socket.gethostname()

    def model_post_init(self, __context: MutableMapping[str, object]) -> None:
        self._database_folder = DATABASE_ROOT
        self._log_folder = LOG_ROOT
        self._database_folder.mkdir(parents=True, exist_ok=True)
        self._log_folder.mkdir(parents=True, exist_ok=True)
        self.backup_folder_path.mkdir(parents=True, exist_ok=True)

    @property
    def order_log_path(self) -> Path:
        return self._database_folder / "order_log.parquet"

    @property
    def asset_log_path(self) -> Path:
        return self._database_folder / "asset_log.parquet"

    @property
    def lock_file_path(self) -> Path:
        return self._log_folder / "lock.txt"

    @property
    def log_file_path(self) -> Path:
        return self._log_folder / f"log_{self.hostname}.txt"

    @property
    def backup_folder_path(self) -> Path:
        return self._database_folder / "backups"

    @property
    def latest_backup_path(self) -> Path | None:
        backups = sorted(
            self.backup_folder_path.glob("order_log_*.parquet"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        return backups[0] if backups else None


class SystemConfig(BaseModel):
    cache_dir: str = os.path.join(tempfile.gettempdir(), "gmo_fetcher_cache")
    apiKey: str = os.getenv("GMO_API_KEY", "")
    secretKey: str = os.getenv("GMO_SECRET_KEY", "")
    api_interval: float = 0.5

    _memory: joblib.Memory = PrivateAttr()

    def model_post_init(self, __context: MutableMapping[str, object]) -> None:
        self._memory = joblib.Memory(self.cache_dir, verbose=0)

    @property
    def memory(self) -> joblib.Memory:
        return self._memory


class TradingConfig(BaseModel):
    market: MarketConfig
    rate: RateConfig


class CommonConfig(BaseModel):
    paths: LogPaths
    system: SystemConfig


class Configs(BaseModel):
    tradings: Dict[str, TradingConfig]
    common: CommonConfig

    def iter_trading_configs(self) -> Iterable[tuple[str, TradingConfig]]:
        return self.tradings.items()

    def symbols(self) -> list[str]:
        return [cfg.market.symbol for cfg in self.tradings.values()]

    def get_trading(self, symbol: str) -> TradingConfig:
        return self.tradings[symbol]


def build_configs(symbols: Sequence[str] | None = None) -> Configs:
    symbols = list(symbols or ["XRP"])
    tradings: Dict[str, TradingConfig] = {}
    for symbol in symbols:
        tradings[symbol] = TradingConfig(
            market=MarketConfig(symbol=symbol),
            rate=RateConfig(),
        )
    common = CommonConfig(paths=LogPaths(), system=SystemConfig())
    return Configs(tradings=tradings, common=common)


def ensure_api_credentials(configs: Configs, logger: logging.Logger | None = None) -> bool:
    api_key = configs.common.system.apiKey.strip() if configs.common.system.apiKey else ""
    secret_key = configs.common.system.secretKey.strip() if configs.common.system.secretKey else ""
    if api_key and secret_key:
        return True
    message = "Missing GMO_API_KEY or GMO_SECRET_KEY. Set credentials in .env before running the bot."
    if logger is not None:
        logger.error(message)
    else:
        print(message)
    return False


__all__ = [
    "PROJECT_ROOT",
    "DATA_ROOT",
    "DATABASE_ROOT",
    "LOG_ROOT",
    "MarketConfig",
    "RateConfig",
    "LogPaths",
    "SystemConfig",
    "TradingConfig",
    "CommonConfig",
    "Configs",
    "build_configs",
    "ensure_api_credentials",
]
