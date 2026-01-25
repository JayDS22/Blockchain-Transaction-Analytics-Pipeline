"""
Structured Logging for Blockchain Analytics Pipeline.
Uses structlog for JSON-formatted, context-rich logging.
"""

import logging
import sys
import time
import uuid
from contextvars import ContextVar
from functools import wraps
from typing import Any, Callable, Optional

import structlog

# Context variables for request tracing
trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")
span_id_var: ContextVar[str] = ContextVar("span_id", default="")
request_id_var: ContextVar[str] = ContextVar("request_id", default="")


def add_context(logger: Any, method_name: str, event_dict: dict) -> dict:
    """Add context variables to log entries."""
    trace_id = trace_id_var.get()
    span_id = span_id_var.get()
    request_id = request_id_var.get()
    
    if trace_id:
        event_dict["trace_id"] = trace_id
    if span_id:
        event_dict["span_id"] = span_id
    if request_id:
        event_dict["request_id"] = request_id
    
    return event_dict


def configure_logging(level: str = "INFO", format: str = "json") -> None:
    """Configure structured logging."""
    
    # Configure structlog processors
    processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        add_context,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]
    
    if format == "json":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer(colors=True))
    
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    
    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper(), logging.INFO),
    )


def get_logger(name: str) -> structlog.BoundLogger:
    """Get a logger instance."""
    return structlog.get_logger(name)


def log_execution_time(func: Callable) -> Callable:
    """Decorator to log function execution time."""
    logger = get_logger(func.__module__)
    
    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            result = await func(*args, **kwargs)
            duration = time.perf_counter() - start
            logger.info(
                f"{func.__name__} completed",
                function=func.__name__,
                duration_ms=round(duration * 1000, 2),
            )
            return result
        except Exception as e:
            duration = time.perf_counter() - start
            logger.error(
                f"{func.__name__} failed",
                function=func.__name__,
                duration_ms=round(duration * 1000, 2),
                error=str(e),
            )
            raise
    
    @wraps(func)
    def sync_wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            result = func(*args, **kwargs)
            duration = time.perf_counter() - start
            logger.info(
                f"{func.__name__} completed",
                function=func.__name__,
                duration_ms=round(duration * 1000, 2),
            )
            return result
        except Exception as e:
            duration = time.perf_counter() - start
            logger.error(
                f"{func.__name__} failed",
                function=func.__name__,
                duration_ms=round(duration * 1000, 2),
                error=str(e),
            )
            raise
    
    import asyncio
    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    return sync_wrapper


class LogContext:
    """Context manager for adding temporary log context."""
    
    def __init__(self, **kwargs):
        self.context = kwargs
        self.tokens = {}
    
    def __enter__(self):
        if "trace_id" in self.context:
            self.tokens["trace_id"] = trace_id_var.set(self.context["trace_id"])
        if "span_id" in self.context:
            self.tokens["span_id"] = span_id_var.set(self.context["span_id"])
        if "request_id" in self.context:
            self.tokens["request_id"] = request_id_var.set(self.context["request_id"])
        return self
    
    def __exit__(self, *args):
        for key, token in self.tokens.items():
            if key == "trace_id":
                trace_id_var.reset(token)
            elif key == "span_id":
                span_id_var.reset(token)
            elif key == "request_id":
                request_id_var.reset(token)


class TraceContext(LogContext):
    """Context manager that auto-generates trace IDs."""
    
    def __init__(self, **kwargs):
        if "trace_id" not in kwargs:
            kwargs["trace_id"] = str(uuid.uuid4())
        if "span_id" not in kwargs:
            kwargs["span_id"] = str(uuid.uuid4())[:8]
        super().__init__(**kwargs)


class MetricsLogger:
    """Helper for logging metrics."""
    
    def __init__(self, name: str):
        self.logger = get_logger(name)
        self.name = name
    
    def counter(self, metric: str, value: int = 1, **tags):
        self.logger.info("metric", metric_type="counter", metric=metric, value=value, **tags)
    
    def gauge(self, metric: str, value: float, **tags):
        self.logger.info("metric", metric_type="gauge", metric=metric, value=value, **tags)
    
    def histogram(self, metric: str, value: float, **tags):
        self.logger.info("metric", metric_type="histogram", metric=metric, value=value, **tags)
    
    def timing(self, metric: str, duration_ms: float, **tags):
        self.logger.info("metric", metric_type="timing", metric=metric, duration_ms=duration_ms, **tags)
