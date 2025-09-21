"""Strategy plugin loader for the public GMO bot release."""

from __future__ import annotations

import importlib
import os
from types import ModuleType
from typing import Dict

PLUGIN_ENV_VAR = "GMO_BOT_STRATEGY_MODULE"


class StrategyPluginError(RuntimeError):
    """Raised when a strategy plugin cannot be imported or applied."""


_PLUGIN_LOADED = False
_LOADED_MODULE: ModuleType | None = None


def _apply_overrides(overrides: Dict[str, object], target_module: ModuleType) -> None:
    """Assign override attributes onto the target strategy/trading module."""

    for name, replacement in overrides.items():
        if not hasattr(target_module, name):
            raise StrategyPluginError(
                f"Plugin override '{name}' not found on module '{target_module.__name__}'."
            )
        setattr(target_module, name, replacement)


def load_strategy_plugin() -> ModuleType | None:
    """Load the proprietary strategy plugin if configured via environment.

    The loader looks for the module path specified by GMO_BOT_STRATEGY_MODULE.
    If the imported module exposes register_strategy_plugin it must return a
    dictionary mapping "trading"/"strategy" to attribute override
    dictionaries. In absence of the hook the plugin is assumed to patch the
    public modules as part of its import side effects.
    """

    global _PLUGIN_LOADED, _LOADED_MODULE

    if _PLUGIN_LOADED:
        return _LOADED_MODULE

    module_path = os.getenv(PLUGIN_ENV_VAR)
    _PLUGIN_LOADED = True

    if not module_path:
        return None

    try:
        plugin_module = importlib.import_module(module_path)
    except ModuleNotFoundError as exc:  # pragma: no cover - environment issue
        raise StrategyPluginError(
            f"Unable to import strategy plugin '{module_path}'."
        ) from exc

    register = getattr(plugin_module, "register_strategy_plugin", None)

    if callable(register):
        overrides = register()
        if not isinstance(overrides, dict):
            raise StrategyPluginError(
                "register_strategy_plugin must return a dictionary of overrides."
            )

        trading_overrides = overrides.get("trading")
        if trading_overrides:
            if not isinstance(trading_overrides, dict):
                raise StrategyPluginError("'trading' overrides must be a dictionary.")
            import gmo_bot.services.trading as trading

            _apply_overrides(trading_overrides, trading)

        strategy_overrides = overrides.get("strategy")
        if strategy_overrides:
            if not isinstance(strategy_overrides, dict):
                raise StrategyPluginError("'strategy' overrides must be a dictionary.")
            import gmo_bot.services.strategy as strategy

            _apply_overrides(strategy_overrides, strategy)

    _LOADED_MODULE = plugin_module
    return plugin_module


__all__ = ["StrategyPluginError", "load_strategy_plugin"]
