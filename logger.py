"""Logging to Azure Application Insights plus a decorator that logs function calls."""

import functools
import logging
import os
from typing import Any, Callable, Optional, TypeVar

from opencensus.ext.azure.log_exporter import AzureLogHandler

F = TypeVar("F", bound=Callable[..., Any])

APPINSIGHT_KEY_ENV = "APPINSIGHT_KEY"


def _connection_string() -> str:
    key = os.environ.get(APPINSIGHT_KEY_ENV)
    if not key:
        raise RuntimeError(
            f"Environment variable {APPINSIGHT_KEY_ENV} must be set to the "
            "Application Insights instrumentation key."
        )
    return f"InstrumentationKey={key}"


class Logger_Base:
    """Builds loggers that export to Application Insights."""

    def initialize_logger(self, name: Optional[str] = None) -> logging.Logger:
        logging.basicConfig(level=logging.INFO)
        logger = logging.getLogger(name or self.__class__.__name__)
        logger.setLevel(logging.INFO)

        # Avoid attaching a second Azure handler (and duplicate telemetry)
        # when the same logger is initialized more than once.
        if not any(isinstance(h, AzureLogHandler) for h in logger.handlers):
            logger.addHandler(
                AzureLogHandler(
                    connection_string=_connection_string(),
                    export_interval=1,
                    logging_sampling_rate=1,
                )
            )
        return logger


class Logger_Decorators:
    """Decorators that log calls and exceptions to a given logger."""

    def __init__(self, logger: logging.Logger):
        self.logger = logger

    def send_logs(self) -> Callable[[F], F]:
        """Log each call with its arguments; log and re-raise any exception.

        Usage::

            @log_decorator.send_logs()
            def my_func(...): ...
        """

        def decorator(func: F) -> F:
            @functools.wraps(func)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                signature = _format_signature(args, kwargs)
                self.logger.info("function %s called with args %s", func.__name__, signature)
                try:
                    return func(*args, **kwargs)
                except Exception as exc:
                    self.logger.exception(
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


app_logger = Logger_Base().initialize_logger()
log_decorator = Logger_Decorators(app_logger)
