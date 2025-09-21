"""Public models and extension points for proprietary trading helpers.

The closed-source edition of the bot keeps its position sizing and order
selection algorithms private. This module therefore only exposes the data
models and function signatures that the rest of the system relies on. Users
of the public repository should provide their own implementations (for
example via a plugin module that shadows these call sites) before running
the batching loop.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Tuple, Union

import pandas as pd
from pydantic import BaseModel, Field, ValidationError
from sortedcontainers import SortedSet

from gmo_bot.config import TradingConfig


class DataFrames(BaseModel):
    """Container for order/asset logs kept in-memory during a session."""

    order_log: pd.DataFrame
    asset_log: pd.DataFrame

    model_config = {"arbitrary_types_allowed": True}


class LogBase(BaseModel):
    """Base class for log entries persisted by the bot."""


class OrderLog(BaseModel):
    symbol: str
    exchange: str = "GMO"

    order_no: int
    transaction_num: int
    update_num: int
    order_id: str

    updated_timestamp: datetime
    register_timestamp: datetime

    side: Literal["BUY", "SELL"]

    principal: int = Field(..., ge=0)
    transaction_money: int = Field(..., ge=0)
    total_amount: int = Field(..., ge=0)

    initial_price: Decimal = Field(..., ge=0)
    price: Decimal = Field(..., ge=0)
    size: Decimal = Field(..., ge=0)

    executed_size: Decimal = Field(..., ge=0)

    status: Literal[
        "WAITING",
        "ORDERED",
        "POOL",
        "EXECUTED",
        "MODIFYING",
        "CANCELLING",
        "CANCELLED",
        "EXPIRED",
        "UPDATED",
        "CANCELED",
        "EXPIRED",
        "TOO_HIGH_PRICE",
        "TOO_LOW_PRICE",
        "FAR_TOO_HIGH_PRICE",
        "FAR_TOO_LOW_PRICE",
    ]


class AssetLog(BaseModel):
    timestamp: datetime
    money: int = Field(..., ge=0)
    assets: Dict[str, Dict[str, Union[int, float]]]
    total_assets: int = Field(..., ge=0)


class OrderResponse(BaseModel):
    orderId: str
    rootOrderId: str
    symbol: str
    side: Literal["BUY", "SELL"]
    orderType: Literal["NORMAL", "LOSSCUT"]
    executionType: Literal["MARKET", "LIMIT", "STOP"]
    settleType: Literal["OPEN", "CLOSE"]
    size: Decimal
    executedSize: Decimal
    price: Decimal
    losscutPrice: Decimal
    status: str
    timeInForce: Literal["FAK", "FAS", "FOK", "SOK"]
    timestamp: datetime


def _raise_private(feature: str) -> None:
    raise NotImplementedError(
        f"{feature} is part of the proprietary trading plugin. "
        "Publish your own implementation or install the private package."
    )


def normalize_order_log_df(df: pd.DataFrame) -> pd.DataFrame:
    """Validate persisted order log rows against the :class: schema."""

    cleaned_records: List[Dict[str, Any]] = []

    if df.empty:
        return pd.DataFrame(
            columns=[
                "symbol",
                "exchange",
                "order_no",
                "transaction_num",
                "update_num",
                "order_id",
                "updated_timestamp",
                "register_timestamp",
                "side",
                "principal",
                "transaction_money",
                "total_amount",
                "initial_price",
                "price",
                "size",
                "executed_size",
                "status",
            ]
        )

    for idx, row in df.iterrows():
        try:
            order_log = OrderLog(
                symbol=str(row["symbol"]),
                exchange=str(row["exchange"]),
                order_no=int(row["order_no"]),
                transaction_num=int(row["transaction_num"]),
                update_num=int(row["update_num"]),
                order_id=str(row["order_id"]),
                updated_timestamp=pd.to_datetime(row["updated_timestamp"]),
                register_timestamp=pd.to_datetime(row["register_timestamp"]),
                side=str(row["side"]),
                principal=int(row["principal"]),
                transaction_money=int(row["transaction_money"]),
                total_amount=int(row["total_amount"]),
                initial_price=Decimal(str(row["initial_price"])),
                price=Decimal(str(row["price"])),
                size=Decimal(str(row["size"])),
                executed_size=Decimal(str(row["executed_size"])),
                status=str(row["status"]),
            )
            cleaned_records.append(order_log.model_dump())
        except (ValidationError, KeyError, ValueError):  # pragma: no cover - log noise
            continue

    return pd.DataFrame(cleaned_records)


def calc_min_price_without_rounding_loss(
    *,
    money: float | Decimal,
    max_price: float | Decimal,
    buy_prices: SortedSet,
    trading_config: TradingConfig,
) -> Tuple[Decimal, Decimal, int]:
    """Public stub for proprietary buy-side sizing logic."""

    _raise_private("calc_min_price_without_rounding_loss")


def calc_minimum_sell_price(
    *,
    size: float | Decimal,
    money: float | Decimal,
    y_rate: Decimal = Decimal("0.001"),
    sell_prices: SortedSet | None = None,
    trading_config: TradingConfig | None = None,
) -> Dict[str, Decimal]:
    """Public stub for proprietary sell-side pricing logic."""

    _raise_private("calc_minimum_sell_price")


def extract_order_summary(
    *,
    dfs: DataFrames,
    trading_config: TradingConfig,
) -> Tuple[pd.DataFrame, List[str], pd.DataFrame, List[str]]:
    """Public stub for proprietary monitoring summary logic."""

    _raise_private("extract_order_summary")


def orderRes_to_OrderResponse(order_detail: Dict[str, Any]) -> OrderResponse:
    """Convert a raw GMO order payload into an :class: model."""

    order_detail["orderId"] = str(order_detail["orderId"])
    order_detail["rootOrderId"] = str(order_detail["rootOrderId"])
    return OrderResponse(**order_detail)


__all__ = [
    "DataFrames",
    "LogBase",
    "OrderLog",
    "AssetLog",
    "OrderResponse",
    "normalize_order_log_df",
    "calc_min_price_without_rounding_loss",
    "calc_minimum_sell_price",
    "extract_order_summary",
    "orderRes_to_OrderResponse",
]
