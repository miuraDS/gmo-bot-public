# %% [markdown]

# %%
import math

import joblib
import tempfile
import os
import glob
import re
import sys
import datetime
from datetime import datetime, timezone, timedelta, date
from bisect import bisect_left
from sortedcontainers import SortedSet

from zoneinfo import ZoneInfo
from typing import Any, Dict, List, Literal

import time
import socket
import logging
from decimal import Decimal, ROUND_DOWN, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, getcontext
from pydantic import ValidationError
getcontext().prec = 20
from typing import Optional, Sequence, Set, Tuple, Union


import numpy as np
import pandas as pd
from pathlib import Path
import tempfile


# %% [markdown]

# %%
from gmo_bot.config import Configs, TradingConfig, build_configs, ensure_api_credentials
from gmo_bot.services.gmo_client import GMOClient, GMOClientError
from gmo_bot.services.plugin import StrategyPluginError, load_strategy_plugin

configs = build_configs()
paths = configs.common.paths

try:
    load_strategy_plugin()
except StrategyPluginError as exc:
    raise RuntimeError("Failed to load strategy plugin") from exc

import gmo_bot.services.strategy as strategy
import gmo_bot.services.trading as trading

AssetLog = trading.AssetLog
DataFrames = trading.DataFrames
LogBase = trading.LogBase
OrderLog = trading.OrderLog
OrderResponse = trading.OrderResponse
calc_min_price_without_rounding_loss = trading.calc_min_price_without_rounding_loss
calc_minimum_sell_price = trading.calc_minimum_sell_price
extract_order_summary = trading.extract_order_summary
normalize_order_log_df = trading.normalize_order_log_df
orderRes_to_OrderResponse = trading.orderRes_to_OrderResponse

get_klines = strategy.get_klines
get_order_prices = strategy.get_order_prices
register_log = strategy.register_log
revision_pool_order = strategy.revision_pool_order
store_order_pool = strategy.store_order_pool
store_order_pool_expired = strategy.store_order_pool_expired

gmo_client: Optional[GMOClient] = None


def configure_bot(symbols: Sequence[str]) -> Configs:
    """Rebuild global configs for the specified symbols."""
    global configs, paths, gmo_client
    configs = build_configs(symbols)
    paths = configs.common.paths
    if 'logger' in globals():
        gmo_client = GMOClient(configs.common.system, logger=logger)
    else:
        gmo_client = GMOClient(configs.common.system)
    return configs

def load_dataframes(configs) -> DataFrames:
    """Load order and asset logs from disk into a DataFrames wrapper."""
    print("load_dataframes")

    print(configs.common.paths.order_log_path.exists())
    if configs.common.paths.order_log_path.exists():
        order_log_df = pd.read_parquet(configs.common.paths.order_log_path)
    else:
        order_log_df = pd.DataFrame(columns=[
            "order_no", "transaction_num", "update_num", "order_id",
            "updated_timestamp", "register_timestamp", "side",
            "principal", "transaction_money", "total_amount",
            "initial_price", "price", "size", "executed_size", "status"
        ])
    if configs.common.paths.asset_log_path.exists():
        asset_log_df = pd.read_parquet(configs.common.paths.asset_log_path)
    else:
        asset_log_df = pd.DataFrame(columns=[
            "timestamp", "money", "assets", "total_assets"
        ])

    return DataFrames(order_log=order_log_df, asset_log=asset_log_df)

# dfs = load_dataframes(configs=configs)

# %% [markdown]

# %%

# %% [markdown]

# %%
# %% [markdown]

# %%

lock_timeout = timedelta(seconds=600)

def is_lock_valid(lock_file):
    if not lock_file.exists():
        return False
    try:
        timestamp = float(lock_file.read_text().strip())
        lock_time = datetime.fromtimestamp(timestamp)
        return datetime.now() - lock_time < lock_timeout
    except:
        return False

def acquire_lock(lock_file):
    lock_file.write_text(str(time.time()))

def release_lock(lock_file):
    if lock_file.exists():
        lock_file.unlink()

# %%
logger = logging.getLogger("my_logger")
logger.setLevel(logging.INFO)

log_path = Path(configs.common.paths.log_file_path)
log_path.parent.mkdir(parents=True, exist_ok=True)

if not logger.handlers:
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(console_handler)

    file_handler = logging.FileHandler(log_path, encoding='utf-8')
    file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(file_handler)


gmo_client = GMOClient(configs.common.system, logger=logger)


# %% [markdown]

# %%
def get_margen_money(_: Configs | None = None) -> Dict[str, Any] | None:
    """Fetch current margin availability from the GMO private API."""
    try:
        return gmo_client.get_margin()
    except GMOClientError as exc:
        logger.error("failed to fetch margin information: %s", exc)
        return None


get_margen_money(configs)

# %% [markdown]

# %%
def get_Value(symbols=['BTC', 'ETH']):
    """Return the latest ticker prices for the requested symbols."""
    try:
        ticker_map = gmo_client.get_ticker(symbols)
    except GMOClientError as exc:
        logger.info("ticker request error: %s", exc)
        return None

    symbol_last_dict = {
        symbol: item.get("last")
        for symbol, item in ticker_map.items()
        if item.get("last") is not None
    }
    for symbol, last_price in symbol_last_dict.items():
        print(f"{symbol}:{last_price}")
    return symbol_last_dict


# %% [markdown]

# %%
def check_valid_prices(dfs: DataFrames, configs:Configs, coin_value_dict:dict) -> DataFrames:
    """Flag orders whose prices drift outside allowable thresholds for each asset."""
    for i, (name, trading_config) in enumerate(configs.iter_trading_configs()):
        base_price = Decimal(str(coin_value_dict[trading_config.market.symbol]))
        # low_threshold = base_price * Decimal("0.5")
        # high_threshold = base_price * Decimal("1.5")

        # dfs.order_log["price_decimal"] = dfs.order_log["price"].apply(lambda x: Decimal(str(x)) if x is not None else None)

        # cond_pool = (dfs.order_log["symbol"] == trading_config.market.symbol) & (dfs.order_log["status"] == "POOL")

        # dfs.order_log.loc[cond_pool & (dfs.order_log["price_decimal"] >= high_threshold), "status"] = "TOO_HIGH_PRICE"
        # dfs.order_log.loc[cond_pool & (dfs.order_log["price_decimal"] <= low_threshold), "status"] = "TOO_LOW_PRICE"


        # cond_outliers = (dfs.order_log["symbol"] == trading_config.market.symbol) & (dfs.order_log["status"].isin(["TOO_HIGH_PRICE", "TOO_LOW_PRICE"]))
        # dfs.order_log.loc[
        #     cond_outliers & (dfs.order_log["price_decimal"] >= low_threshold) & (dfs.order_log["price_decimal"] <= high_threshold),
        #     "status"
        # ] = "POOL"

        # dfs.order_log.drop(columns="price_decimal", inplace=True)

        low_threshold = base_price * Decimal("0.5")
        high_threshold = base_price * Decimal("1.5")
        far_too_low_threshold = base_price * trading_config.rate.far_too_low_border / Decimal("100")
        far_too_high_threshold = base_price * trading_config.rate.far_too_high_border / Decimal("100")

        dfs.order_log["price_decimal"] = dfs.order_log["price"].apply(lambda x: Decimal(str(x)) if x is not None else None)

        cond_pool = (dfs.order_log["symbol"] == trading_config.market.symbol) & (dfs.order_log["status"] == "POOL")

        dfs.order_log.loc[cond_pool & (dfs.order_log["price_decimal"] > far_too_high_threshold), "status"] = "FAR_TOO_HIGH_PRICE"
        dfs.order_log.loc[cond_pool & (dfs.order_log["price_decimal"] < far_too_low_threshold), "status"] = "FAR_TOO_LOW_PRICE"

        dfs.order_log.loc[
            cond_pool &
            (dfs.order_log["price_decimal"] > high_threshold) &
            (dfs.order_log["price_decimal"] < far_too_high_threshold),
            "status"
        ] = "TOO_HIGH_PRICE"

        dfs.order_log.loc[
            cond_pool &
            (dfs.order_log["price_decimal"] <= low_threshold) &
            (dfs.order_log["price_decimal"] >= far_too_low_threshold),
            "status"
        ] = "TOO_LOW_PRICE"

        cond_outliers = (dfs.order_log["symbol"] == trading_config.market.symbol) & (
            dfs.order_log["status"].isin(["TOO_HIGH_PRICE", "TOO_LOW_PRICE", "FAR_TOO_HIGH_PRICE", "FAR_TOO_LOW_PRICE"])
        )

        dfs.order_log.loc[
            cond_outliers &
            (dfs.order_log["price_decimal"] >= low_threshold) &
            (dfs.order_log["price_decimal"] <= high_threshold),
            "status"
        ] = "POOL"

        dfs.order_log.drop(columns="price_decimal", inplace=True)


    return dfs

# %%

# %% [markdown]

# %%
# %% [markdown]

# %%


def get_asset(coin_value_dict, dfs: DataFrames, configs: Configs, symbols: list) -> Tuple[DataFrames, Decimal]:
    assets_dict: Dict[str, Dict[str, Decimal]] = {}
    money = Decimal(0)
    try:
        res = gmo_client.get_assets()
        total_assets = Decimal(0)
        info_str = ""
        for data in res["data"]:
            if data["symbol"] == "JPY":
                money = Decimal(data["amount"])
                info_str += f"{Decimal(data['amount'])}{data['symbol']}, "
                total_assets += Decimal(data["amount"])
                assets_dict[data["symbol"]] = {
                    "amount": Decimal(data["amount"]),
                    "value": Decimal(1),
                }
                continue
            elif data["symbol"] not in symbols + ["BTC", "ETH", "SOL"]:
                continue
            amount=Decimal(data["amount"])
            value=Decimal(coin_value_dict[data["symbol"]])
            asset = amount * value
            info_str += f"{amount}{data['symbol']}*{value}={asset} "
            total_assets += int(asset)
            assets_dict[data["symbol"]] = {
                "amount": amount,
                "value": value,
            }
        info_str += f"total_assets={total_assets}"

        logger.info(f"asset summary: {info_str}")

        asset_log = AssetLog(
            timestamp=pd.Timestamp.now(tz="Asia/Tokyo"),
            money=money,
            assets=assets_dict,
            total_assets=int(total_assets)
        )

        dfs.asset_log = register_log(df=dfs.asset_log, log=asset_log, logger=logger)

    except GMOClientError as e:
        logger.error("asset request error: %s", e)
    return dfs, assets_dict
# coin_value = get_Value(simbol='ETH')
# get_asset(coin_value, dfs, config)

# %% [markdown]

# %%
def rule(_: Configs) -> None:
    try:
        response = gmo_client.get_symbols()
        logger.info("symbols response: %s", response)
    except GMOClientError as exc:
        logger.error("symbols request failed: %s", exc)

# %%
# rule(Configs=configs)

# %% [markdown]

# %%
def cast_order(price: str,
            size: str,
            trading_config: TradingConfig,
            configs: Configs,
            side: str = 'BUY',
            ) -> None:
    max_retries = 1
    for attempt in range(max_retries + 1):
        try:
            res = gmo_client.place_order(
                symbol=trading_config.market.symbol,
                side=side,
                price=str(price),
                size=str(size),
            )
            logger.info(f"cast_order attempt succeeded: side={side}, order_id={res.get('data')}, size={size}{trading_config.market.symbol}, price={price}")
            return res  # successful
        except GMOClientError as e:
            logger.warning(f"[Retry {attempt + 1}] cast_order failed: {e}")
            if attempt < max_retries:
                time.sleep(configs.common.system.api_interval)  # Rate-limit API requests
            else:
                logger.error(f"cast_order ultimately failed: {e}")
                logger.error("last response: %s", res if 'res' in locals() else None)

# %% [markdown]

# %%
# def change_order(order_id, price, config):
#     timestamp = '{0}000'.format(int(time.mktime(datetime.now().timetuple())))
#     method    = 'POST'
#     endPoint  = 'https://api.coin.z.com/private'
#     path      = '/v1/changeOrder'
#     reqBody = {
#         "orderId": int(order_id),
#         "price": str(price),
#         # "losscutPrice": "1000"
#     }

#     text = timestamp + method + path + json.dumps(reqBody)
#     sign = hmac.new(bytes(config.system.secretKey.encode('ascii')), bytes(text.encode('ascii')), hashlib.sha256).hexdigest()

#     headers = {
#         "API-KEY": config.system.apiKey,
#         "API-TIMESTAMP": timestamp,
#         "API-SIGN": sign
#     }

#     try:
#         res = requests.post(endPoint + path, headers=headers, data=json.dumps(reqBody))
#     # print (json.dumps(res.json(), indent=2))
#         return res.json()["status"]
#     except Exception as e:
#         raise


# %% [markdown]

# %%
def cancel_order(order_detail, dfs, configs: Configs) -> DataFrames:
    max_retries = 1

    for attempt in range(1, max_retries + 1):
        try:
            res = gmo_client.cancel_order(order_detail.orderId)
            cancel_res = res.get("status")

            if cancel_res == 0:
                break
            else:
                logger.error("cancel_order failed for %s: %s", order_detail.side, cancel_res)
                raise Exception(f"cancel_order_{order_detail.side}: {cancel_res}")

        except GMOClientError as e:
            if attempt < max_retries:
                logger.error("cancel retry %s failed: %s", attempt, e)
                time.sleep(configs.common.system.api_interval)  # Rate-limit API requests
            else:
                raise Exception(f"{max_retries} {e}")

    dfs.order_log.loc[dfs.order_log["order_id"] == order_detail.orderId, "status"] = "CANCELED"
    dfs.order_log.loc[dfs.order_log["order_id"] == str(order_detail.orderId), "executed_size"] = order_detail.executedSize

    cancel_flg = True
    # print (json.dumps(res.json(), indent=2))
    logger.info("cancel_order success orderId=%s side=%s price=%s", order_detail.orderId, order_detail.side, order_detail.price)
    return dfs

# %% [markdown]

# %%
def order_confirm(orderId: int,
                # trading_config: TradingConfig,
                ) -> List[Dict[str, Any]]:
    """Fetch order details for one or more order IDs from the GMO API.

    Args:
        orderId: Single order ID or a comma-separated list of IDs.

    Returns:
        List of raw order payload dictionaries from the private endpoint.

    Raises:
        Exception: If the request fails after the configured retries.
    """



    retries = 1
    for attempt in range(retries + 1):
        try:
            res = gmo_client.get_orders(str(orderId))
            return res.get("data", {}).get("list", [])
        except GMOClientError as e:
            logger.error("order_confirm attempt %s failed: %s", attempt + 1, e)
            if attempt < retries:
                time.sleep(configs.common.system.api_interval)
            else:
                raise

# %% [markdown]

# %%
def active_order_confirm(symbol: str = 'ETH'):
    """Return the currently active orders for a symbol.

    Args:
        symbol: Trading symbol to query (e.g., ``"ETH"``).

    Returns:
        Dictionary payload returned by the GMO active orders endpoint.

    Raises:
        Exception: If the response payload cannot be parsed.
    """




    try:
        res = gmo_client.get_active_orders(symbol=symbol)
        return res.get("data", {})
    except GMOClientError as e:
        logger.error("active_order_confirm failed: %s", e)
        raise


# %%
# active_order_confirm(symbol= 'BTC')

# %% [markdown]

# %%

def Contract_confirm(orderId, configs: TradingConfig) -> None:
    try:
        res = gmo_client.get_executions(str(orderId))
        logger.info("Contract_confirm response: %s", res)
    except GMOClientError as e:
        logger.error("Contract_confirm failed: %s", e)
        raise

# Contract_confirm(6427258862)

# %% [markdown]

# %%
# import json
# import websocket

# websocket.enableTrace(True)
# ws = websocket.WebSocketApp('wss://api.coin.z.com/ws/public/v1')

# def on_open(self):
#     message = {
#         "command": "subscribe",
#         "channel": "ticker",
#         "symbol": "ETH"
#     }
#     ws.send(json.dumps(message))

# def on_message(self, message):
#     print(message)

# ws.on_open = on_open
# ws.on_message = on_message

# ws.run_forever()

# %% [markdown]

# %%
def initial_buy_order(trading_config, dfs):
    now = pd.Timestamp.now(tz="Asia/Tokyo")
    klines_df, atr = get_klines(trading_config=trading_config, configs=configs, gmo_client=gmo_client, logger=logger)
    last_close = Decimal(str(klines_df["close"].iloc[-1]))
    buy_money = trading_config.rate.initial_buy_money
    close_buy_price = last_close - Decimal(str(atr))*trading_config.rate.lower_rate_atr_buy

    print(f"last_close:{last_close}, atr:{atr}, buy_money:{buy_money}")
    executed_buy = dfs.order_log[
        (dfs.order_log["status"] == "EXECUTED") &
        (dfs.order_log["side"] == "BUY") &
        (dfs.order_log["symbol"] == trading_config.market.symbol)
        ].sort_values("updated_timestamp", ascending=False)

    if not executed_buy.empty:
        latest_buy_price = executed_buy.iloc[0]["price"]*(Decimal(1)-trading_config.rate.margin_rate)
    else:
        latest_buy_price = close_buy_price

    executed_sell = dfs.order_log[
        (dfs.order_log["status"] == "EXECUTED") &
        (dfs.order_log["side"] == "SELL") &
        (dfs.order_log["symbol"] == trading_config.market.symbol)
    ].sort_values("updated_timestamp", ascending=False)

    if not executed_sell.empty:
        latest_sell_price = executed_sell.iloc[0]["price"]*(Decimal(1)-trading_config.rate.margin_rate)
    else:
        latest_sell_price = close_buy_price

    buy_price = min(close_buy_price,
                    latest_sell_price,
                    latest_buy_price,
            )

    buy_price, buy_size, transaction_money = calc_min_price_without_rounding_loss(money=buy_money,
                                                                                max_price=buy_price,
                                                                                buy_prices=SortedSet(),
                                                                                trading_config=trading_config,
                                                                                )
    buy_size = Decimal(str(buy_size)).quantize(Decimal(trading_config.market.size_tick), rounding=ROUND_HALF_UP)

    buy_price = Decimal(str(buy_price)).quantize(Decimal("1"), rounding=ROUND_DOWN)
    # print(f"buy_price:{buy_price}, buy_size:{buy_size}")


    buy_res = cast_order(price=str(buy_price),
                        size=str(buy_size),
                        trading_config=trading_config,
                        # symbol=trading_config.market.symbol,
                        configs=configs,
                        side='BUY'
                        )
    try:
        # buy_id = buy_res["data"]
        logger.info("entry buy order: order_id=%s size=%s%s price=%s", buy_res.get('data'), buy_size, trading_config.market.symbol, buy_price)

        order_log_data = {
            "symbol": trading_config.market.symbol,
            "exchange": trading_config.market.exchange,
            "order_no": int(np.max(dfs.order_log["order_no"]) + 1) if not dfs.order_log.empty else 1,
            "transaction_num": 0,
            "update_num": 0,
            "order_id": buy_res["data"],
            "updated_timestamp": now,
            "register_timestamp": now,
            "side": "BUY",
            "principal": Decimal(str(buy_money)),
            "transaction_money": Decimal(str(transaction_money)),
            "total_amount": trading_config.rate.initial_buy_money,
            "initial_price": Decimal(str(buy_price)),
            "price": Decimal(str(buy_price)),
            "size": Decimal(str(buy_size)),
            "executed_size": Decimal("0"),
            "status": "WAITING"
        }
        order_log = OrderLog(**order_log_data)

        dfs.order_log = register_log(df=dfs.order_log, log=order_log, logger=logger)

    except Exception as e:

        logger.error("initial_buy_order: failed to obtain order id: %s", e)
        logger.error(f"49_buy_res:{buy_res}")

# %% [markdown]

# %%
def initial_sell_order(trading_config: TradingConfig, dfs: DataFrames, amount: Decimal, configs: Configs) -> DataFrames:
    now = pd.Timestamp.now(tz="Asia/Tokyo")
    klines_df, atr = get_klines(trading_config=trading_config, configs=configs, gmo_client=gmo_client, logger=logger)
    last_close = Decimal(str(klines_df["close"].iloc[-1])) + Decimal(str(atr))*trading_config.rate.higher_rate_atr_sell

    executed_buy = dfs.order_log[
        (dfs.order_log["status"] == "EXECUTED") &
        (dfs.order_log["side"] == "BUY") &
        (dfs.order_log["symbol"] == trading_config.market.symbol)
        ].sort_values("updated_timestamp", ascending=False)

    if not executed_buy.empty:
        latest_buy_price = executed_buy.iloc[0]["price"]*(Decimal(1)+trading_config.rate.margin_rate)
    else:
        latest_buy_price = last_close

    executed_sell = dfs.order_log[
        (dfs.order_log["status"] == "EXECUTED") &
        (dfs.order_log["side"] == "SELL") &
        (dfs.order_log["symbol"] == trading_config.market.symbol)
        ].sort_values("updated_timestamp", ascending=False)

    if not executed_sell.empty:
        latest_sell_price = executed_sell.iloc[0]["price"]*(Decimal(1)+trading_config.rate.margin_rate)
    else:
        latest_sell_price = last_close

    sell_price = max(
        last_close,
        latest_sell_price,
        latest_buy_price
        )

    raw_qty = trading_config.rate.initial_sell_money / sell_price
    # size = (raw_qty // trading_config.market.tick) * trading_config.market.tick
    size = raw_qty.quantize(trading_config.market.size_tick, rounding=ROUND_DOWN)

    sell_order = calc_minimum_sell_price(size=size,
                                        money=trading_config.rate.initial_sell_money,
                                        y_rate=min(trading_config.rate.margin_rate, trading_config.rate.r_per_interval),
                                        sell_prices=SortedSet(),
                                        trading_config=trading_config,
                                        )

    new_sell_price = sell_order["min_sell_price"]
    new_sell_size = sell_order["size"]
    transaction_money = sell_order["earned_yen"]

    if new_sell_size > amount:
        logger.error("initial_sell_order: insufficient quantity. required=%s available=%s", new_sell_size, amount)
        raise Exception("Sell quantity exceeds available amount; likely at a short-term high.")

    sell_res = cast_order(price=str(new_sell_price),
                        size=str(new_sell_size),
                        trading_config=trading_config,
                        # symbol=trading_config.market.symbol,
                        configs=configs,
                        side='SELL')
    try:
        sell_id = sell_res["data"]
        logger.info("entry sell order: order_id=%s size=%s%s price=%s", sell_id, new_sell_size, trading_config.market.symbol, new_sell_price)

        order_log_data = {
            "symbol": trading_config.market.symbol,
            "exchange": trading_config.market.exchange,
            "order_no": int(np.max(dfs.order_log["order_no"]) + 1) if not dfs.order_log.empty else 1,
            "transaction_num": 0,
            "update_num": 0,
            "order_id": sell_id,
            "updated_timestamp": now,
            "register_timestamp": now,
            "side": "SELL",
            "principal": Decimal(str(trading_config.rate.initial_sell_money)),
            "transaction_money": Decimal(str(transaction_money)),
            "total_amount": Decimal(str(trading_config.rate.initial_sell_money)),
            "initial_price": Decimal(str(new_sell_price)),
            "price": Decimal(str(new_sell_price)),
            "size": Decimal(str(new_sell_size)),
            "executed_size": Decimal("0"),
            "status": "WAITING"
        }

        order_log = OrderLog(**order_log_data)

        dfs.order_log = register_log(df=dfs.order_log, log=order_log, logger=logger)

    except Exception as e:
        logger.error("initial_sell_order: failed to obtain order id: %s", e)
        logger.error(f"49_sell_res:{sell_res}")

    return dfs

# %% [markdown]

# %%
def get_change_no_active_orderId(dfs: DataFrames, configs: Configs, trading_config: TradingConfig) -> Tuple[Dict[str, str], Dict[str, str], DataFrames]:
    """Sync tracked order IDs with what the exchange reports as active.

    Args:
        dfs: Container holding the bot's order and asset DataFrames.
        configs: Global configuration bundle.
        trading_config: Per-symbol trading configuration.

    Returns:
        Tuple of ``(tracked_ids, missing_ids, dfs)`` where ``missing_ids`` are
        orders absent from the current active set.
    """


    order_ids_set = set(
        dfs.order_log.loc[
            (dfs.order_log["status"].isin(["ORDERED", "WAITING"])) &
            (dfs.order_log["symbol"] == trading_config.market.symbol),
            "order_id"
            ]
        )

    current_order_ids_set = set()
    diff_order_ids_set = set()

    try:
        active_orders = active_order_confirm(symbol=trading_config.market.symbol)
        if len(active_orders) > 0:
                active_orders = active_orders["list"]

        for active_order in active_orders:
            active_order = orderRes_to_OrderResponse(active_order)
            current_order_ids_set.add(active_order.orderId)

            if active_order.orderId not in order_ids_set:
                dfs = register_order_log(active_order, dfs, trading_config)

        # for symbol, order_ids_symbol in order_ids_dict.items():
        # print(f"symbol:{trading_config.market.symbol}, order_ids_set:{order_ids_set}, current_order_ids_set:{current_order_ids_set}")
        diff_order_ids_set = order_ids_set - current_order_ids_set

        return order_ids_set, diff_order_ids_set, dfs

    except Exception as e:
        logger.error("get_change_no_active_orderId: failed to fetch active orders: %s", e)
        raise

# %% [markdown]

# %%
# %% [markdown]

# %%
# %% [markdown]

# %%
def chunk_to_comma_strings(lst, chunk_size=10):
    """Split an iterable into comma-separated strings of fixed size.
    
    Args:
        lst: Iterable of stringable values such as order IDs.
        chunk_size: Maximum number of items per chunk.
    
    Returns:
        List of comma-delimited strings preserving the original order.
    """
    if isinstance(lst, set):
        lst = list(lst)

    return [",".join(lst[i:i+chunk_size]) for i in range(0, len(lst), chunk_size)]


# %% [markdown]

# %%
def register_order_log(active_order: OrderResponse, dfs: DataFrames, trading_config: TradingConfig) -> DataFrames:

    utc_str = active_order.timestamp
    dt_utc = pd.to_datetime(utc_str, utc=True)
    dt_jst = dt_utc.tz_convert("Asia/Tokyo")

    price = Decimal(str(active_order.price))
    size = Decimal(str(active_order.size))
    money = price * size

    if active_order.side == "BUY":
        money = money.quantize(Decimal("1"), rounding=ROUND_CEILING)
        principal = money

    elif active_order.side == "SELL":
        money = money.quantize(Decimal("1"), rounding=ROUND_FLOOR)
        principal = money - Decimal("1")

    order_log = OrderLog(
        symbol=trading_config.market.symbol,
        exchange=trading_config.market.exchange,
        order_no=np.max(dfs.order_log["order_no"]) + 1 if not dfs.order_log.empty else 1,
        transaction_num=0,
        update_num=0,
        order_id=str(active_order.orderId),
        updated_timestamp=dt_jst,
        register_timestamp=dt_jst,
        side=active_order.side,
        principal=principal,
        transaction_money=money,
        total_amount=money,
        initial_price=price,
        price=price,
        size=size,
        executed_size=0,
        status=active_order.status
    )

    dfs.order_log = register_log(df=dfs.order_log, log=order_log, logger=logger)

    return dfs


# %% [markdown]

# %%
def get_most_recent_record(dfs: DataFrames, order_id: str) -> pd.DataFrame:
    """Fetch the most recent log entry for the given order ID.

    Args:
        dfs: Container holding the bot's DataFrames.
        order_id: Identifier of the order to locate.

    Returns:
        OrderLog instance representing the latest record.

    Raises:
        Exception: If zero or multiple rows match the order ID.
    """

    dfs.order_log["order_id"] = dfs.order_log["order_id"].astype("string")

    filtered = dfs.order_log[dfs.order_log["order_id"] == str(order_id)]

    if len(filtered) != 1:
        logger.error("get_most_recent_record returned unexpected rows for orderId=%s", order_id)
        raise Exception(f"1rder_id: {order_id}")

    try:
        log = OrderLog(**filtered.iloc[0].to_dict())
    except IndexError:
        logger.error("get_most_recent_record found no rows")
        raise Exception("order_record")

    return log


# %% [markdown]

# %%
def select_and_change_order(dfs, trading_config: TradingConfig) -> Tuple[DataFrames, List[str]]:
    """Cancel stale orders and promote pool entries back onto the book.

    Args:
        dfs: Container holding the bot's DataFrames.
        trading_config: Per-symbol trading configuration.

    Returns:
        Tuple of ``(dfs, ordered_id_list)`` after processing cancellations and
        placements.
    """

    buy_pool_top10, buy_ids_desc, sell_pool_bottom10, sell_ids_asc = extract_order_summary(dfs=dfs, trading_config=trading_config)

    buy_cancel_num = 0
    sell_cancel_num = 0
    if buy_ids_desc+sell_ids_asc:
        buy_ids_desc_chunks = chunk_to_comma_strings(lst=buy_ids_desc, chunk_size=10)
        sell_ids_asc_chunks = chunk_to_comma_strings(lst=sell_ids_asc, chunk_size=10)
        for cancel_ids_chunk in buy_ids_desc_chunks+sell_ids_asc_chunks:
            try:
                order_details = order_confirm(cancel_ids_chunk,
                                            # trading_config=trading_config
                                            )

            except Exception as e:
                logger.error("place_selected_orders: failed to fetch order details: %s", e)
                continue
            for order_detail in order_details:
                order_detail = orderRes_to_OrderResponse(order_detail)
                if order_detail.status != "ORDERED":
                    continue
                try:
                    dfs = cancel_order(order_detail=order_detail, dfs=dfs,
                                        # trading_config=trading_config,
                                        configs=configs,
                                        )

                    dfs.order_log.loc[dfs.order_log["order_id"] == order_detail.orderId, "status"] = "POOL"

                    if order_detail.orderId in buy_ids_desc:
                        buy_cancel_num += 1
                    elif order_detail.orderId in sell_ids_asc:
                        sell_cancel_num += 1

                except Exception as e:
                    logger.error("place_selected_orders: cancel request failed: %s", e)
                    continue

    dfs = place_selected_orders(
        dfs=dfs,
        selected_pool_df=buy_pool_top10,
        trading_config=trading_config,
        configs=configs,
    )

    dfs = place_selected_orders(
        dfs=dfs,
        selected_pool_df=sell_pool_bottom10,
        trading_config=trading_config,
        configs=configs,
    )

    ordered_id_lst = dfs.order_log[
                                dfs.order_log["status"].isin(["WAITING", "ORDERED"]) &
                                (dfs.order_log["symbol"] == trading_config.market.symbol)
                            ]["order_id"].tolist()

    return dfs, ordered_id_lst


# %% [markdown]

# %%
def place_selected_orders(
    dfs: DataFrames,
    selected_pool_df: pd.DataFrame,
    trading_config: TradingConfig,
    configs: Configs,
) -> DataFrames:
    """Submit replacement orders for each row in the selected pool DataFrame.

    Args:
        dfs: Container holding the bot's DataFrames.
        selected_pool_df: Pool entries chosen for immediate submission.
        trading_config: Per-symbol trading configuration.
        configs: Global configuration bundle.

    Returns:
        Updated DataFrames reflecting the new order IDs and statuses.
    """


    # for order_log in selected_pool_df.head(order_num).itertuples(index=False):
    for order_log in selected_pool_df.itertuples():
        try:
            logger.info("placing replacement order side=%s price=%s size=%s%s", order_log.side, order_log.price, order_log.size, trading_config.market.symbol)
            res = cast_order(
                price=order_log.price,
                size=order_log.size,
                configs=configs,
                trading_config=trading_config,
                side=order_log.side,
            )
            idx = order_log.Index
            dfs.order_log.at[idx, "order_id"] = res["data"]
            dfs.order_log.at[idx, "status"] = "WAITING"

        except Exception as e:
            logger.error("place_selected_orders: order placement failed for side=%s: %s", order_log.side, e)
            logger.error(f"select_and_change_order_42_res:{res}{e}")
            continue

    return dfs


# %% [markdown]

# %%

# %% [markdown]

# %%
def get_trading_config_by_symbol(configs: Configs, symbol: str) -> TradingConfig:
    """Return the trading configuration matching the requested symbol."""
    for trading_config in configs.tradings.values():
        if trading_config.market.symbol == symbol:
            return trading_config
    raise ValueError(f"TradingConfig for symbol '{symbol}' not found.")

# %%
# def register_unknown_order(dfs: DataFrames) -> DataFrames:
#     """

#     Args:

#     Returns:
#     """

#     order_ids = set(
#         dfs.order_log.loc[
#             (dfs.order_log["status"].isin(["ORDERED", "WAITING"])), # &
#             # (dfs.order_log["symbol"] == trading_config.market.symbol),
#             "order_id"
#             ]
#         )


# %% [markdown]

# %%
def main(configs):
    """Run a single trading cycle: refresh data, reconcile orders, and issue updates."""

    dfs = load_dataframes(configs=configs)
    dfs.order_log = normalize_order_log_df(dfs.order_log)

    symbols = [cfg.market.symbol for cfg in configs.tradings.values()]

    logger.info("starting main loop")

    now = pd.Timestamp.now(tz="Asia/Tokyo")

    try:
        coin_value_dict = get_Value(symbols=symbols+['BTC', 'ETH', "SOL"])
        dfs, assets_dict = get_asset(coin_value_dict=coin_value_dict, dfs=dfs, configs=configs,symbols=symbols)

    except Exception as e:
        logger.error("failed to refresh asset balances: %s", e)
        return dfs

    dfs=check_valid_prices(dfs=dfs, configs=configs, coin_value_dict=coin_value_dict)

    for i, (name, trading_config) in enumerate(configs.iter_trading_configs()):

        try:
            order_ids_set, diff_order_ids_set, dfs = get_change_no_active_orderId(dfs=dfs, configs=configs, trading_config=trading_config)

        except Exception as e:
            if i < len(configs.tradings) - 1:
                logger.error("main: failed to fetch active orders: %s", e)
                continue
            else:
                logger.error("main: failed to fetch active orders after retries: %s", e)
                return dfs

        condition = (
                dfs.order_log["status"].isin(["ORDERED", "WAITING"]) &
                (dfs.order_log["symbol"] == trading_config.market.symbol)
            )

        existence_buy_order = (dfs.order_log.loc[condition, "side"] == "BUY").any()
        existence_sell_order = (dfs.order_log.loc[condition, "side"] == "SELL").any()

        total_sell_size = dfs.order_log.loc[
                (dfs.order_log["status"] == "POOL") &
                (dfs.order_log["side"] == "SELL") &
                (dfs.order_log["symbol"] == trading_config.market.symbol),
                "size"
            ].sum()

        if (not existence_sell_order) and assets_dict[trading_config.market.symbol]["amount"] - total_sell_size >= trading_config.market.size_tick:
            try:
                dfs=initial_sell_order(trading_config=trading_config,
                                    dfs=dfs,
                                    amount=assets_dict[trading_config.market.symbol]["amount"],
                                    configs=configs,
                                    )
            except Exception as e:
                logger.error("main: initial sell order failed: %s", e)

        if (not existence_buy_order) and assets_dict["JPY"]["amount"] >= trading_config.rate.initial_buy_money:
            initial_buy_order(trading_config=trading_config, dfs=dfs)

        sell_prices, buy_prices = get_order_prices(dfs=dfs, trading_config=trading_config)
        if diff_order_ids_set:
            diff_order_ids_chunks = chunk_to_comma_strings(lst=list(diff_order_ids_set), chunk_size=10)

            for diff_order_ids_chunk in diff_order_ids_chunks:
                try:
                    order_details = order_confirm(diff_order_ids_chunk,
                                                )
                except Exception as e:
                    logger.error("main: failed to fetch order details: %s", e)
                    continue
                for order_detail in order_details:
                    order_detail = orderRes_to_OrderResponse(order_detail)

                    order_last_record = get_most_recent_record(dfs, order_detail.orderId)

                    if order_detail.status == "ORDERED" or order_detail.status == "WAITING":
                        continue

                    elif order_detail.status == "EXECUTED":
                        dfs, sell_prices, buy_prices = store_order_pool(
                            order_detail=order_detail,
                            order_last_record=order_last_record,
                            trading_config=trading_config,
                            dfs=dfs,
                            logger=logger,
                            configs=configs,
                            gmo_client=gmo_client,
                            buy_prices=buy_prices,
                            sell_prices=sell_prices,
                        )

                    elif order_detail.status == "EXPIRED":
                        dfs = store_order_pool_expired(
                            order_detail=order_detail,
                            order_last_record=order_last_record,
                            trading_config=trading_config,
                            dfs=dfs,
                            logger=logger,
                            configs=configs,
                            gmo_client=gmo_client,
                        )

                    else:
                        logger.error("main: order processing halted for %s", order_detail)

                    now = pd.Timestamp.now(tz="Asia/Tokyo")
                    dfs.order_log.loc[
                            (dfs.order_log["order_id"] == order_detail.orderId) &
                            (dfs.order_log["update_num"] == order_last_record.update_num),
                            ["updated_timestamp", "executed_size", "status"]
                        ] = [now, order_detail.executedSize, order_detail.status]

        dfs, current_order_ids = select_and_change_order(dfs=dfs, trading_config=trading_config)

        current_order_ids_chunks = chunk_to_comma_strings(lst=current_order_ids, chunk_size=10)

        for current_order_ids_chunk in current_order_ids_chunks:
            try:
                order_details = order_confirm(current_order_ids_chunk,
                                            )

            except Exception as e:
                logger.error("main: failed to fetch order status: %s", e)
                logger.error(f"main_123_current_order_ids_chunk: {current_order_ids_chunk}")
                continue
            for order_detail in order_details:
                order_detail = orderRes_to_OrderResponse(order_detail)
                if order_detail.status != "ORDERED":
                    continue

                try:
                    order_record = get_most_recent_record(dfs, order_detail.orderId)
                except Exception as e:
                    logger.error("main: failed to fetch latest record: %s", e)
                    continue

                left_size = order_record.size - order_detail.executedSize

                now = pd.Timestamp.now(tz="Asia/Tokyo")
                diff = now - order_record.register_timestamp

                diff_minutes = Decimal(str(diff.total_seconds())) / Decimal("60")

                new_profit_margin_sell = ((Decimal(1) + trading_config.rate.r_per_minute) ** diff_minutes)

                change_order_flg = False
                if left_size >= trading_config.market.size_tick and order_record.side == "SELL" and order_record.initial_price*new_profit_margin_sell > order_record.price:

                    new_transaction_money = order_record.transaction_money - order_detail.executedSize * order_record.price
                    new_transaction_money = new_transaction_money.quantize(Decimal("1"), rounding=ROUND_FLOOR)

                    new_sell = calc_minimum_sell_price(
                        size=left_size,
                        money=(order_record.initial_price * left_size * (1 + trading_config.market.fee)).quantize(Decimal("1."), rounding=ROUND_CEILING),
                        y_rate=new_profit_margin_sell - Decimal(1),
                        sell_prices=sell_prices,
                        trading_config=trading_config,
                        )

                    if new_sell['min_sell_price'] > order_record.price:

                        new_total_amount = order_record.total_amount + new_sell["earned_yen"] - new_transaction_money
                        new_transaction_money = new_sell["earned_yen"]

                        cancel_flg = False

                        try:
                            dfs = cancel_order(order_detail=order_detail,
                                                dfs=dfs,
                                                configs=configs,
                                                )

                        except Exception as e:
                            continue

                        cancel_flg = True
                        if cancel_flg:
                            try:
                                new_sell_res = cast_order(price=str(new_sell['min_sell_price'] ),
                                                        size=str(left_size),
                                                        trading_config=trading_config,
                                                        configs=configs,
                                                        side='SELL'
                                                        )
                                new_order_id = str(new_sell_res["data"])

                                change_order_flg = True

                                before_top10 = sorted(sell_prices)[:10]

                                sell_prices.add(new_sell['min_sell_price'])
                                sell_prices.discard(order_record.price)

                                after_top10 = sorted(sell_prices)[:10]

                                new_price = new_sell['min_sell_price']
                                new_size = left_size

                                logger.info("sell price updated: order_id=%s order_no=%s cycle=%s size=%s%s price %s -> %s total_amount %s -> %s", new_sell_res.get('data'), order_record.order_no, order_record.transaction_num, left_size, trading_config.market.symbol, order_record.price, new_price, order_record.total_amount, new_total_amount)
                            except Exception as e:
                                logger.error("main: failed to obtain new sell order id: %s", e)
                                logger.error(f"new_sell_res:{new_sell_res}")
                                raise

                elif left_size > trading_config.market.size_tick and order_record.side == "BUY":
                    new_price_buy = order_record.initial_price * (Decimal(1) + trading_config.rate.asset_per_minute) ** diff_minutes
                    new_price_buy = new_price_buy.quantize(trading_config.market.price_tick, rounding=ROUND_FLOOR)
                    new_transaction_money_decimal = order_record.total_amount - order_detail.executedSize * order_record.price

                    new_transaction_money = new_transaction_money_decimal.to_integral_value(rounding=ROUND_FLOOR)

                    new_price_buy, new_size, new_transaction_money = calc_min_price_without_rounding_loss(
                        money=new_transaction_money,
                        max_price=new_price_buy,
                        buy_prices=buy_prices,
                        # tick=trading_config.market.tick,
                        trading_config=trading_config,
                        )

                    if new_price_buy > order_record.price:

                        cancel_flg = False
                        try:
                            dfs = cancel_order(order_detail=order_detail, dfs=dfs,
                                                # trading_config=trading_config,
                                                configs=configs,
                                                )

                        except Exception as e:
                            continue

                        cancel_flg = True
                        # new_price = new_price_buy
                        if cancel_flg:
                            new_buy_res = None
                            try:
                                new_buy_res = cast_order(
                                                        price=str(new_price_buy),
                                                        size=str(new_size),
                                                        trading_config=trading_config,
                                                        configs=configs,
                                                        side='BUY',
                                                        )

                                new_order_id = str(new_buy_res["data"])

                                change_order_flg = True
                                new_total_amount = order_record.total_amount

                                buy_prices.add(new_price_buy)
                                buy_prices.discard(order_record.price)

                                logger.info("buy price updated: order_no=%s order_id=%s cycle=%s size %s -> %s%s price %s -> %s transaction_money %s -> %s total_amount %s -> %s", order_record.order_no, new_buy_res.get('data'), order_record.transaction_num, order_record.size, new_size, trading_config.market.symbol, order_record.price, new_price_buy, order_record.transaction_money, new_transaction_money, order_record.total_amount, new_total_amount)
                                new_price = new_price_buy
                            except Exception as e:
                                logger.error(f"main_266_D: {e}")
                                logger.error(f"new_buy_res:{new_buy_res}")
                                logger.error("main: failed to obtain new buy order id: %s", e)

                if change_order_flg:

                    dfs.order_log.loc[
                        (dfs.order_log["order_id"] == order_detail.orderId),
                        ["executed_size", "status"]
                    ] = [order_detail.executedSize, "UPDATED"]

                    now = pd.Timestamp.now(tz="Asia/Tokyo")

                    order_log = OrderLog(
                        symbol=trading_config.market.symbol,
                        exchange=trading_config.market.exchange,
                        order_no=order_record.order_no,
                        transaction_num=order_record.transaction_num,
                        order_id=new_order_id,
                        update_num=order_record.update_num + 1,
                        updated_timestamp=now,
                        register_timestamp=order_record.register_timestamp,
                        side=order_record.side,
                        principal=order_record.principal,
                        transaction_money=new_transaction_money,
                        total_amount=new_total_amount,
                        initial_price=order_record.initial_price,
                        price=new_price,
                        size=new_size,
                        executed_size=Decimal("0"),
                        status="WAITING"
                    )

                    dfs.order_log = register_log(df=dfs.order_log, log=order_log, logger=logger)

    dfs = revision_pool_order(dfs=dfs, trading_config=trading_config, logger=logger, sell_prices=sell_prices, buy_prices=buy_prices)

    for col in dfs.order_log.select_dtypes(include="object").columns:
        dfs.order_log[col] = dfs.order_log[col].astype(str)

    for col in dfs.asset_log.select_dtypes(include="object").columns:
        dfs.asset_log[col] = dfs.asset_log[col].astype(str)

    dfs.order_log.to_parquet(configs.common.paths.order_log_path, index=False)
    dfs.asset_log.to_parquet(configs.common.paths.asset_log_path, index=False)

    return dfs

# %%
def run_bot_forever() -> None:
    """Acquire the run lock and execute trading cycles until interrupted."""
    if not ensure_api_credentials(configs, logger):
        return
    lock_file = configs.common.paths.lock_file_path
    dfs: Optional[DataFrames] = None
    try:
        if is_lock_valid(lock_file=lock_file):
            print("Another machine is running; exiting.")
        else:
            print("This machine will start processing.")
            last_save_timestamp = datetime.min.replace(tzinfo=ZoneInfo("Asia/Tokyo"))
            MAX_AGE_SECONDS = 60 * 60 * 24 * 2
            while True:

                now_jst = datetime.now(ZoneInfo("Asia/Tokyo"))
                timestamp = now_jst.strftime("%Y%m%d_%H%M%S")

                print("Running...")
                dfs = main(configs=configs)
                if not is_lock_valid(lock_file=lock_file):
                    print("Lock file removed; stopping loop.")
                acquire_lock(lock_file=lock_file)
                logger.info("cycle completed")

                if (now_jst - last_save_timestamp).total_seconds() >= 600:
                    order_backup = paths.backup_folder_path / f"order_log_{timestamp}.parquet"
                    asset_backup = paths.backup_folder_path / f"asset_log_{timestamp}.parquet"

                    dfs.order_log.to_parquet(order_backup, index=False)
                    dfs.asset_log.to_parquet(asset_backup, index=False)


                    for f in paths.backup_folder_path.glob("*.parquet"):
                        if f.stat().st_mtime < time.time() - MAX_AGE_SECONDS:
                            f.unlink()


                    last_save_timestamp = now_jst
                    logger.info("backup saved: %s, %s", order_backup, asset_backup)

    finally:
        release_lock(lock_file=lock_file)
        if dfs is None:
            return
        for col in dfs.order_log.select_dtypes(include="object").columns:
            dfs.order_log[col] = dfs.order_log[col].astype(str)

        for col in dfs.asset_log.select_dtypes(include="object").columns:
            dfs.asset_log[col] = dfs.asset_log[col].astype(str)

        dfs.order_log.to_parquet(configs.common.paths.order_log_path, index=False)
        dfs.asset_log.to_parquet(configs.common.paths.asset_log_path, index=False)

# %%
if __name__ == '__main__':
    run_bot_forever()

# %%
# import logging
# from logging.handlers import RotatingFileHandler

# logger = logging.getLogger("my_logger")

# console_handler = logging.StreamHandler()
# console_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

# file_handler = RotatingFileHandler(configs.common.paths._log_folder / "log_debug.txt", maxBytes=1_000_000, backupCount=10)
# file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

# if not logger.handlers:
#     logger.addHandler(console_handler)
#     logger.addHandler(file_handler)
