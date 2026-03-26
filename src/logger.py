#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unified logging system for meta prompt factory."""

import json
import logging
import os
import sys
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional


class LogLevel(Enum):
    """Log levels for different severity."""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


@dataclass
class LogContext:
    """Structured log context."""
    timestamp: str
    level: LogLevel
    component: str
    action: str
    message: str
    details: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    execution_time_ms: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON output."""
        data = asdict(self)
        data['level'] = self.level.value
        return data


class MetaPromptLogger:
    """Unified logger for meta prompt factory components."""

    def __init__(
        self,
        name: str,
        log_dir: Optional[Path] = None,
        enable_console: bool = True,
        enable_file: bool = True,
        log_level: LogLevel = LogLevel.INFO,
    ):
        self.name = name
        self.log_dir = Path(log_dir) if log_dir else Path("logs")
        self.enable_console = enable_console
        self.enable_file = enable_file
        self.log_level = log_level

        # Setup file logging
        if self.enable_file:
            self.log_dir.mkdir(parents=True, exist_ok=True)

        # Setup Python logging for compatibility
        self._setup_python_logger()

    def _setup_python_logger(self):
        """Setup standard Python logger for backward compatibility."""
        self.logger = logging.getLogger(self.name)
        self.logger.setLevel(self._get_python_level())

        # Clear existing handlers
        self.logger.handlers.clear()

        # Console handler
        if self.enable_console:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(self._get_python_level())
            formatter = logging.Formatter(
                '%(asctime)s | %(name)s | %(levelname)s | %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            console_handler.setFormatter(formatter)
            self.logger.addHandler(console_handler)

    def _get_python_level(self) -> int:
        """Convert LogLevel to Python logging level."""
        mapping = {
            LogLevel.DEBUG: logging.DEBUG,
            LogLevel.INFO: logging.INFO,
            LogLevel.WARNING: logging.WARNING,
            LogLevel.ERROR: logging.ERROR,
            LogLevel.CRITICAL: logging.CRITICAL,
        }
        return mapping.get(self.log_level, logging.INFO)

    def _should_log(self, level: LogLevel) -> bool:
        """Check if message should be logged based on configured level."""
        levels = [LogLevel.DEBUG, LogLevel.INFO, LogLevel.WARNING, LogLevel.ERROR, LogLevel.CRITICAL]
        return levels.index(level) >= levels.index(self.log_level)

    def _log(
        self,
        level: LogLevel,
        action: str,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        execution_time_ms: Optional[float] = None,
    ):
        """Core logging method."""
        if not self._should_log(level):
            return

        context = LogContext(
            timestamp=datetime.utcnow().isoformat(timespec="milliseconds") + "Z",
            level=level,
            component=self.name,
            action=action,
            message=message,
            details=details,
            error=error,
            execution_time_ms=execution_time_ms,
        )

        # Console output with emoji indicators
        emoji = {
            LogLevel.DEBUG: "🔍",
            LogLevel.INFO: "✅",
            LogLevel.WARNING: "⚠️",
            LogLevel.ERROR: "❌",
            LogLevel.CRITICAL: "🚨",
        }
        console_msg = f"{emoji[level]} {message}"
        if details:
            console_msg += f" | {json.dumps(details, ensure_ascii=False)}"
        if error:
            console_msg += f" | Error: {error}"
        if execution_time_ms:
            console_msg += f" | {execution_time_ms:.1f}ms"

        self.logger.log(self._get_python_level(), console_msg)

        # File output (JSON structured logs)
        if self.enable_file:
            self._write_to_file(context)

    def _write_to_file(self, context: LogContext):
        """Write structured log to file."""
        log_file = self.log_dir / f"{self.name}_{datetime.utcnow().strftime('%Y%m%d')}.log"
        try:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(context.to_dict(), ensure_ascii=False) + "\n")
        except Exception:
            # Silently fail to avoid logging recursion
            pass

    # Convenience methods
    def debug(self, action: str, message: str, **kwargs):
        self._log(LogLevel.DEBUG, action, message, **kwargs)

    def info(self, action: str, message: str, **kwargs):
        self._log(LogLevel.INFO, action, message, **kwargs)

    def warning(self, action: str, message: str, **kwargs):
        self._log(LogLevel.WARNING, action, message, **kwargs)

    def error(self, action: str, message: str, **kwargs):
        self._log(LogLevel.ERROR, action, message, **kwargs)

    def critical(self, action: str, message: str, **kwargs):
        self._log(LogLevel.CRITICAL, action, message, **kwargs)


# Global logger factory
_loggers: Dict[str, MetaPromptLogger] = {}


def get_logger(
    name: str,
    log_dir: Optional[Path] = None,
    enable_console: bool = True,
    enable_file: bool = True,
    log_level: Optional[LogLevel] = None,
) -> MetaPromptLogger:
    """Get or create logger for component."""
    if name not in _loggers:
        _loggers[name] = MetaPromptLogger(
            name=name,
            log_dir=log_dir,
            enable_console=enable_console,
            enable_file=enable_file,
            log_level=log_level or LogLevel.INFO,
        )
    return _loggers[name]


def set_log_level(level: LogLevel):
    """Set global log level."""
    for logger in _loggers.values():
        logger.log_level = level
        logger._setup_python_logger()


class TelemetryCollector:
    """Collect telemetry data for monitoring and analysis."""

    def __init__(self, log_dir: Optional[Path] = None):
        self.log_dir = Path(log_dir) if log_dir else Path("logs")
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def record_metric(
        self,
        metric_name: str,
        value: float,
        tags: Optional[Dict[str, str]] = None,
    ):
        """Record a metric value."""
        record = {
            "timestamp": datetime.utcnow().isoformat(timespec="milliseconds") + "Z",
            "metric": metric_name,
            "value": value,
            "tags": tags or {},
        }

        telemetry_file = self.log_dir / "telemetry.log"
        try:
            with open(telemetry_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def record_event(
        self,
        event_name: str,
        properties: Optional[Dict[str, Any]] = None,
    ):
        """Record an event."""
        record = {
            "timestamp": datetime.utcnow().isoformat(timespec="milliseconds") + "Z",
            "event": event_name,
            "properties": properties or {},
        }

        events_file = self.log_dir / "events.log"
        try:
            with open(events_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            pass


# Singleton instance for convenience
_global_telemetry: Optional[TelemetryCollector] = None


def get_telemetry(log_dir: Optional[Path] = None) -> TelemetryCollector:
    """Get global telemetry collector."""
    global _global_telemetry
    if _global_telemetry is None:
        _global_telemetry = TelemetryCollector(log_dir)
    return _global_telemetry


def initialize_logging(
    log_dir: Optional[Path] = None,
    log_level: LogLevel = LogLevel.INFO,
):
    """Initialize logging system with configuration."""
    log_dir = Path(log_dir) if log_dir else Path("logs")
    log_dir.mkdir(parents=True, exist_ok=True)

    # Set global log level
    set_log_level(log_level)

    # Create telemetry
    get_telemetry(log_dir)

    return get_logger("system", log_dir=log_dir, log_level=log_level)
