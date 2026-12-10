"""Logging to Azure Application Insights plus a decorator that logs function calls.

Telemetry is exported with the Azure Monitor OpenTelemetry distro
(``azure-monitor-opentelemetry``). Nothing is configured at import time: the
exporter is set up on first use, so importing this module never needs
credentials or touches the network.

Configuration (first match wins):
    APPLICATIONINSIGHTS_CONNECTION_STRING  full connection string (recommended)
    APPINSIGHT_KEY                         instrumentation key (legacy)
"""

import functools
import logging
import os
import threading
from typing import Any, Callable, Optional, TypeVar

from azure.monitor.opentelemetry import configure_azure_monitor

F = TypeVar("F", bound=Callable[..., Any])

CONNECTION_STRING_ENV = "APPLICATIONINSIGHTS_CONNECTION_STRING"
APPINSIGHT_KEY_ENV = "APPINSIGHT_KEY"

# Every logger returned by Logger_Base is a child of this one. The Azure
# handler is attached here once and children propagate to it.
ROOT_LOGGER_NAME = "app_insights"

_configure_lock = threading.Lock()
_configured = False


def _connection_string() -> str:
    conn_str = os.environ.get(CONNECTION_STRING_ENV)
    if conn_str:
        return conn_str
    key = os.environ.get(APPINSIGHT_KEY_ENV)
    if key:
        return f"InstrumentationKey={key}"
    raise RuntimeError(
        f"Set {CONNECTION_STRING_ENV} (preferred) or {APPINSIGHT_KEY_ENV} "
        "to export logs to Application Insights."
    )


def _configure_azure_monitor_once() -> None:
    """Set up log export to Application Insights; later calls do nothing.

    configure_azure_monitor installs global OpenTelemetry providers, so it
    must run only once per process.
    """
    global _configured
    with _configure_lock:
        if _configured:
            return
        # Export logs only, as the previous OpenCensus setup did. These are the
        # standard OpenTelemetry switches; set them yourself to override.
        os.environ.setdefault("OTEL_TRACES_EXPORTER", "none")
        os.environ.setdefault("OTEL_METRICS_EXPORTER", "none")
        configure_azure_monitor(
            connection_string=_connection_string(),
            logger_name=ROOT_LOGGER_NAME,
            enable_live_metrics=False,
            enable_performance_counters=False,
        )
        _configured = True


class Logger_Base:
    """Builds loggers that export to Application Insights."""

    def initialize_logger(self, name: Optional[str] = None) -> logging.Logger:
        _configure_azure_monitor_once()
        logging.basicConfig(level=logging.INFO)  # also print to the console
        logger = logging.getLogger(f"{ROOT_LOGGER_NAME}.{name or self.__class__.__name__}")
        logger.setLevel(logging.INFO)
        return logger


class Logger_Decorators:
    """Decorators that log calls and exceptions to a logger.

    If no logger is given, the shared app logger is created the first time a
    decorated function is called, not when the decorator is applied.
    """

    def __init__(self, logger: Optional[logging.Logger] = None):
        self._logger = logger

    @property
    def logger(self) -> logging.Logger:
        if self._logger is None:
            self._logger = get_app_logger()
        return self._logger

    def send_logs(self) -> Callable[[F], F]:
        """Log each call with its arguments; log and re-raise any exception.

        Usage::

            @log_decorator.send_logs()
            def my_func(...): ...
        """

        def decorator(func: F) -> F:
            @functools.wraps(func)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                logger = self.logger
                signature = _format_signature(args, kwargs)
                logger.info("function %s called with args %s", func.__name__, signature)
                try:
                    return func(*args, **kwargs)
                except Exception as exc:
                    logger.exception(
                        "Exception raised in function %s called with args %s: %s",
                        func.__name__,
                        signature,
                        exc,
                    )
                    raise

            return wrapper  # type: ignore[return-value]

        return decorator


def _format_signature(args: tuple, kwargs: dict) -> str:
    parts = [repr(a) for a in args]
    parts += [f"{k}={v!r}" for k, v in kwargs.items()]
    return ", ".join(parts)


_app_logger: Optional[logging.Logger] = None


def get_app_logger() -> logging.Logger:
    """Return the shared app logger, creating it on first call."""
    global _app_logger
    if _app_logger is None:
        _app_logger = Logger_Base().initialize_logger()
    return _app_logger


log_decorator = Logger_Decorators()


def __getattr__(name: str) -> Any:
    # Keeps `from logger import app_logger` working without creating the
    # logger at import time (PEP 562).
    if name == "app_logger":
        return get_app_logger()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
