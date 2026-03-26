#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test suite for logging system."""

import os
import sys
import unittest
import json
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from logger import (
    LogLevel,
    LogContext,
    MetaPromptLogger,
    get_logger,
    get_telemetry,
    initialize_logging,
    TelemetryCollector,
)


class TestLogContext(unittest.TestCase):
    """Test LogContext dataclass."""

    def test_log_context_creation(self):
        """Test creating LogContext."""
        ctx = LogContext(
            timestamp="2026-03-17T12:00:00Z",
            level=LogLevel.INFO,
            component="test",
            action="test_action",
            message="Test message",
        )
        self.assertEqual(ctx.level, LogLevel.INFO)
        self.assertEqual(ctx.component, "test")

    def test_log_context_to_dict(self):
        """Test converting LogContext to dictionary."""
        ctx = LogContext(
            timestamp="2026-03-17T12:00:00Z",
            level=LogLevel.ERROR,
            component="compiler",
            action="compile",
            message="Failed",
            error="Timeout",
            execution_time_ms=1500.5,
        )
        d = ctx.to_dict()
        self.assertEqual(d["level"], "ERROR")
        self.assertEqual(d["component"], "compiler")
        self.assertEqual(d["error"], "Timeout")
        self.assertEqual(d["execution_time_ms"], 1500.5)


class TestMetaPromptLogger(unittest.TestCase):
    """Test MetaPromptLogger class."""

    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.mkdtemp()
        self.logger = MetaPromptLogger(
            name="test_logger",
            log_dir=Path(self.temp_dir),
            enable_console=False,
            enable_file=True,
            log_level=LogLevel.DEBUG,
        )

    def tearDown(self):
        """Clean up temp files."""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_logger_creation(self):
        """Test logger creation."""
        self.assertEqual(self.logger.name, "test_logger")
        self.assertEqual(self.logger.log_level, LogLevel.INFO)

    def test_log_levels(self):
        """Test different log levels."""
        self.logger.debug("debug_action", "Debug message")
        self.logger.info("info_action", "Info message")
        self.logger.warning("warn_action", "Warning message")
        self.logger.error("error_action", "Error message", error="Test error")
        self.logger.critical("critical_action", "Critical message")
        
        # Check log files exist
        log_files = list(Path(self.temp_dir).glob("*.log"))
        self.assertTrue(len(log_files) > 0)

    def test_log_with_details(self):
        """Test logging with additional details."""
        self.logger.info(
            "test_action",
            "Test with details",
            details={"key": "value", "count": 42},
            execution_time_ms=123.45,
        )
        
        # Verify file logging
        log_files = list(Path(self.temp_dir).glob("*.log"))
        self.assertTrue(len(log_files) > 0)


class TestTelemetryCollector(unittest.TestCase):
    """Test TelemetryCollector class."""

    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.mkdtemp()
        self.telemetry = TelemetryCollector(Path(self.temp_dir))

    def tearDown(self):
        """Clean up temp files."""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_record_metric(self):
        """Test recording metrics."""
        self.telemetry.record_metric(
            metric_name="compilation_time",
            value=45.6,
            tags={"optimizer": "MIPRO", "domain": "content_creation"},
        )
        
        telemetry_file = Path(self.temp_dir) / "telemetry.log"
        self.assertTrue(telemetry_file.exists())
        
        with open(telemetry_file, "r", encoding="utf-8") as f:
            lines = f.readlines()
            self.assertTrue(len(lines) > 0)
            record = json.loads(lines[0])
            self.assertEqual(record["metric"], "compilation_time")
            self.assertEqual(record["value"], 45.6)

    def test_record_event(self):
        """Test recording events."""
        self.telemetry.record_event(
            event_name="compilation_started",
            properties={"optimizer": "GEPA", "train_size": 100},
        )
        
        events_file = Path(self.temp_dir) / "events.log"
        self.assertTrue(events_file.exists())


class TestGlobalLogger(unittest.TestCase):
    """Test global logger factory functions."""

    def test_get_logger_singleton(self):
        """Test logger singleton behavior."""
        logger1 = get_logger("singleton_test")
        logger2 = get_logger("singleton_test")
        self.assertIs(logger1, logger2)

    def test_initialize_logging(self):
        """Test logging system initialization."""
        temp_dir = tempfile.mkdtemp()
        try:
            logger = initialize_logging(
                log_dir=Path(temp_dir),
                log_level=LogLevel.DEBUG,
            )
            self.assertEqual(logger.log_level, LogLevel.DEBUG)
        finally:
            import shutil
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
