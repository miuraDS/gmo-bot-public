from __future__ import annotations

import importlib
from decimal import Decimal

import pandas as pd
import pytest
from sortedcontainers import SortedSet


def _reload_public_modules():
    """Reload trading/strategy/plugin modules to restore stub state."""

    import gmo_bot.services.plugin as plugin
    import gmo_bot.services.strategy as strategy
    import gmo_bot.services.trading as trading

    importlib.reload(trading)
    importlib.reload(strategy)
    importlib.reload(plugin)

    return trading, strategy, plugin


def test_stub_functions_raise_without_plugin(monkeypatch):
    trading, strategy, plugin = _reload_public_modules()

    monkeypatch.delenv("GMO_BOT_STRATEGY_MODULE", raising=False)
    assert plugin.load_strategy_plugin() is None

    with pytest.raises(NotImplementedError):
        trading.calc_min_price_without_rounding_loss(
            money=Decimal("1"),
            max_price=Decimal("1"),
            buy_prices=SortedSet(),
            trading_config=None,
        )

    with pytest.raises(NotImplementedError):
        strategy.get_klines(
            trading_config=None,
            configs=None,
            gmo_client=None,
            logger=None,
        )


def test_load_strategy_plugin_applies_overrides(tmp_path, monkeypatch):
    trading, strategy, plugin = _reload_public_modules()

    plugin_source = """from decimal import Decimal

import pandas as pd


def register_strategy_plugin():
    def patched_calc_min_price_without_rounding_loss(*, money, max_price, buy_prices, trading_config):
        return Decimal("2"), Decimal("3"), 42

    def patched_get_klines(*, trading_config, configs, gmo_client, logger):
        df = pd.DataFrame({"close": [1.0]})
        return df, 0.5

    return {
        "trading": {"calc_min_price_without_rounding_loss": patched_calc_min_price_without_rounding_loss},
        "strategy": {"get_klines": patched_get_klines},
    }
"""
    plugin_path = tmp_path / "fake_plugin.py"
    plugin_path.write_text(plugin_source, encoding="utf-8")

    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setenv("GMO_BOT_STRATEGY_MODULE", "fake_plugin")

    plugin_module = plugin.load_strategy_plugin()
    assert plugin_module.__name__ == "fake_plugin"

    price, size, total_cost = trading.calc_min_price_without_rounding_loss(
        money=Decimal("1"),
        max_price=Decimal("1"),
        buy_prices=SortedSet(),
        trading_config=None,
    )
    assert price == Decimal("2")
    assert size == Decimal("3")
    assert total_cost == 42

    df, atr = strategy.get_klines(
        trading_config=None,
        configs=None,
        gmo_client=None,
        logger=None,
    )
    assert isinstance(df, pd.DataFrame)
    assert list(df["close"]) == [1.0]
    assert atr == 0.5

    _reload_public_modules()
