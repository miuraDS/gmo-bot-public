"""HTTP client for interacting with the GMO Coin REST API."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional, Sequence

import requests

from gmo_bot.config import SystemConfig


class GMOClientError(RuntimeError):
    """Raised when a GMO API request cannot be completed successfully."""


@dataclass
class _RequestContext:
    method: str
    path: str
    body: str = ""


class GMOClient:
    """Lightweight wrapper around the GMO Coin REST endpoints."""

    PUBLIC_BASE = "https://api.coin.z.com/public"
    PRIVATE_BASE = "https://api.coin.z.com/private"

    def __init__(
        self,
        system_config: SystemConfig,
        *,
        session: Optional[requests.Session] = None,
        logger: Optional[logging.Logger] = None,
        timeout: float = 10.0,
    ) -> None:
        self._system = system_config
        self._session = session or requests.Session()
        self._logger = logger or logging.getLogger(__name__)
        self._timeout = timeout

    # ------------------------------------------------------------------
    # Public endpoints
    # ------------------------------------------------------------------
    def get_ticker(self, symbols: Sequence[str] | None = None) -> Dict[str, Any]:
        """Return the latest ticker data indexed by symbol."""
        payload = self._public_get("/v1/ticker")
        data = payload.get("data", [])
        if symbols is None:
            return {item["symbol"]: item for item in data}
        symbol_set = set(symbols)
        return {item["symbol"]: item for item in data if item.get("symbol") in symbol_set}

    def get_symbols(self) -> Dict[str, Any]:
        """Return the list of tradable symbols."""
        return self._public_get("/v1/symbols")

    def get_klines(self, *, symbol: str, interval: str, date: str) -> Dict[str, Any]:
        """Fetch kline (OHLCV) data for the given symbol/date."""
        params = {
            "symbol": symbol,
            "interval": interval,
            "date": date,
        }
        return self._public_get("/v1/klines", params=params)

    # ------------------------------------------------------------------
    # Private endpoints
    # ------------------------------------------------------------------
    def get_margin(self) -> Dict[str, Any]:
        """Return margin information for the authenticated account."""
        return self._private_request("GET", "/v1/account/margin")

    def get_assets(self) -> Dict[str, Any]:
        """Return asset balances for the authenticated account."""
        return self._private_request("GET", "/v1/account/assets")

    def place_order(
        self,
        *,
        symbol: str,
        side: str,
        price: str,
        size: str,
        execution_type: str = "LIMIT",
        time_in_force: str = "SOK",
    ) -> Dict[str, Any]:
        """Submit a new order and return the raw API response."""
        body = {
            "symbol": symbol,
            "side": side,
            "executionType": execution_type,
            "timeInForce": time_in_force,
            "price": price,
            "size": size,
        }
        return self._private_request("POST", "/v1/order", body=body)

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        """Cancel an existing order by ID."""
        body = {"orderId": int(order_id)}
        return self._private_request("POST", "/v1/cancelOrder", body=body)

    def get_orders(self, order_ids: str) -> Dict[str, Any]:
        """Return order details for one or more IDs."""
        params = {"orderId": order_ids}
        return self._private_request("GET", "/v1/orders", params=params)

    def get_active_orders(self, *, symbol: str, page: int = 1, count: int = 100) -> Dict[str, Any]:
        """Return active orders for the specified symbol."""
        params = {"symbol": symbol, "page": page, "count": count}
        return self._private_request("GET", "/v1/activeOrders", params=params)

    def get_executions(self, order_id: str) -> Dict[str, Any]:
        """Return execution history for a given order ID."""
        params = {"orderId": order_id}
        return self._private_request("GET", "/v1/executions", params=params)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _public_get(self, path: str, *, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.PUBLIC_BASE}{path}"
        try:
            self._throttle()
            response = self._session.get(url, params=params, timeout=self._timeout)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            raise GMOClientError(f"Public GET {path} failed") from exc

    def _private_request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        url = f"{self.PRIVATE_BASE}{path}"
        payload = json.dumps(body) if body is not None else ""
        ctx = _RequestContext(method=method.upper(), path=path, body=payload)
        headers = self._build_headers(ctx)
        request_kwargs: Dict[str, Any] = {"headers": headers, "params": params, "timeout": self._timeout}
        if payload:
            request_kwargs["data"] = payload

        try:
            self._throttle()
            response = self._session.request(ctx.method, url, **request_kwargs)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            raise GMOClientError(f"Private {ctx.method} {path} failed") from exc

    def _build_headers(self, ctx: _RequestContext) -> Dict[str, str]:
        timestamp = self._timestamp()
        text = f"{timestamp}{ctx.method}{ctx.path}{ctx.body}"
        secret = (self._system.secretKey or "").encode("ascii")
        signature = hmac.new(secret, text.encode("ascii"), hashlib.sha256).hexdigest()
        return {
            "API-KEY": self._system.apiKey,
            "API-TIMESTAMP": timestamp,
            "API-SIGN": signature,
        }

    def _throttle(self) -> None:
        interval = getattr(self._system, "api_interval", 0) or 0
        if interval > 0:
            time.sleep(interval)

    @staticmethod
    def _timestamp() -> str:
        return f"{int(time.mktime(datetime.now().timetuple()))}000"


__all__ = ["GMOClient", "GMOClientError"]
