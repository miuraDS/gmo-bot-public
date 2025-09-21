"""Public extension points for trading strategy operations.

The closed-source variant of the bot keeps its execution strategy private.
This module therefore exposes only lightweight helpers and function
signatures. Supply your own implementation (or install the private package)
before running the batching loop.
"""
from __future__ import annotations

import logging
from decimal import Decimal
from typing import Tuple

import pandas as pd
from sortedcontainers import SortedSet

from gmo_bot.config import Configs, TradingConfig
from gmo_bot.services.gmo_client import GMOClient
from gmo_bot.services.trading import (
    DataFrames,
    LogBase,
    OrderLog,
    OrderResponse,
)


def _raise_private(feature: str) -> None:
    raise NotImplementedError(
        f"{feature} is part of the proprietary trading strategy. "
        "Provide your own implementation or install the private package."
    )


def register_log(df: pd.DataFrame, log: LogBase, logger: logging.Logger) -> pd.DataFrame:
    """Append a serialized log entry to the provided DataFrame copy."""
    new_row = pd.DataFrame([log.model_dump()])
    logger.info("registered new order: %s", new_row.to_dict(orient="records")[0])
    return pd.concat([df, new_row], ignore_index=True)


def get_klines(
    *,
    trading_config: TradingConfig,
    configs: Configs,
    gmo_client: GMOClient,
    logger: logging.Logger,
) -> Tuple[pd.DataFrame, float]:
    """Public stub for proprietary market data handling."""

    _raise_private("get_klines")


def get_entry_buy_price(
    *,
    order_detail: OrderResponse,
    trading_config: TradingConfig,
    configs: Configs,
    gmo_client: GMOClient,
    logger: logging.Logger,
) -> Decimal:
    """Public stub for determining the next entry price."""

    _raise_private("get_entry_buy_price")


def store_sell_pool(
    *,
    order_detail: OrderResponse,
    order_last_record: OrderLog,
    trading_config: TradingConfig,
    dfs: DataFrames,
    logger: logging.Logger,
    sell_prices: SortedSet | None = None,
) -> Tuple[DataFrames, SortedSet]:
    """Public stub for SELL pool management."""

    _raise_private("store_sell_pool")


def store_buy_pool(
    *,
    order_detail: OrderResponse,
    order_last_record: OrderLog,
    trading_config: TradingConfig,
    dfs: DataFrames,
    logger: logging.Logger,
    configs: Configs,
    gmo_client: GMOClient,
    buy_prices: SortedSet | None = None,
) -> Tuple[DataFrames, SortedSet]:
    """Public stub for BUY pool management."""

    _raise_private("store_buy_pool")


def store_order_pool(
    *,
    order_detail: OrderResponse,
    order_last_record: OrderLog,
    trading_config: TradingConfig,
    dfs: DataFrames,
    logger: logging.Logger,
    configs: Configs,
    gmo_client: GMOClient,
    buy_prices: SortedSet | None = None,
    sell_prices: SortedSet | None = None,
) -> Tuple[DataFrames, SortedSet, SortedSet]:
    """Public stub for coordinating pool updates after executions."""

    _raise_private("store_order_pool")


def store_order_pool_expired(
    *,
    order_detail: OrderResponse,
    order_last_record: OrderLog,
    trading_config: TradingConfig,
    dfs: DataFrames,
    logger: logging.Logger,
    configs: Configs,
    gmo_client: GMOClient,
) -> DataFrames:
    """Public stub for reclustering orders after expirations."""

    _raise_private("store_order_pool_expired")


def revision_pool_order(
    *,
    dfs: DataFrames,
    trading_config: TradingConfig,
    logger: logging.Logger,
    sell_prices: SortedSet | None = None,
    buy_prices: SortedSet | None = None,
) -> DataFrames:
    """Public stub for revising existing pool orders."""

    _raise_private("revision_pool_order")


def get_order_prices(
    *,
    dfs: DataFrames,
    trading_config: TradingConfig,
) -> Tuple[SortedSet, SortedSet]:
    """Public stub for extracting unique order price levels."""

    _raise_private("get_order_prices")


__all__ = [
    "register_log",
    "get_klines",
    "get_entry_buy_price",
    "store_sell_pool",
    "store_buy_pool",
    "store_order_pool",
    "store_order_pool_expired",
    "revision_pool_order",
    "get_order_prices",
]
