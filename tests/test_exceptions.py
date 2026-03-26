#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test suite for exception handling system."""

import os
import sys
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from exceptions import (
    MetaPromptException,
    ErrorCategory,
    ErrorInfo,
    retry_on_transient,
    safe_execute,
    handle_http_error,
)


class TestErrorInfo(unittest.TestCase):
    """Test ErrorInfo dataclass."""

    def test_error_info_creation(self):
        """Test creating ErrorInfo instance."""
        info = ErrorInfo(
            category=ErrorCategory.VALIDATION,
            message="Test error",
            details={"field": "value"},
        )
        self.assertEqual(info.category, ErrorCategory.VALIDATION)
        self.assertEqual(info.message, "Test error")
        self.assertEqual(info.details, {"field": "value"})

    def test_error_info_to_dict(self):
        """Test converting ErrorInfo to dictionary."""
        info = ErrorInfo(
            category=ErrorCategory.API,
            message="API failed",
            details={"status": 500},
            recoverable=True,
        )
        d = info.to_dict()
        self.assertEqual(d["category"], "API")
        self.assertEqual(d["message"], "API failed")
        self.assertTrue(d["recoverable"])


class TestMetaPromptException(unittest.TestCase):
    """Test MetaPromptException class."""

    def test_exception_creation(self):
        """Test creating MetaPromptException."""
        info = ErrorInfo(
            category=ErrorCategory.COMPILE,
            message="Compilation failed",
        )
        exc = MetaPromptException(info)
        self.assertEqual(exc.error_info, info)
        self.assertIn("Compilation failed", str(exc))


class TestRetryOnTransient(unittest.TestCase):
    """Test retry decorator for transient errors."""

    def test_retry_on_transient_success(self):
        """Test successful execution without retry."""
        call_count = 0

        @retry_on_transient(max_retries=3, initial_delay=0.01)
        def succeed():
            nonlocal call_count
            call_count += 1
            return "success"

        result = succeed()
        self.assertEqual(result, "success")
        self.assertEqual(call_count, 1)

    def test_retry_on_transient_with_retries(self):
        """Test retry on transient errors."""
        call_count = 0

        @retry_on_transient(max_retries=3, initial_delay=0.01)
        def fail_then_succeed():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise Exception("APIConnectionError: timeout")
            return "success"

        result = fail_then_succeed()
        self.assertEqual(result, "success")
        self.assertEqual(call_count, 3)

    def test_retry_exhausted(self):
        """Test failure after all retries exhausted."""
        call_count = 0

        @retry_on_transient(max_retries=2, initial_delay=0.01)
        def always_fail():
            nonlocal call_count
            call_count += 1
            raise Exception("APIConnectionError: timeout")

        with self.assertRaises(Exception):
            always_fail()
        
        self.assertEqual(call_count, 3)  # Initial + 2 retries


class TestSafeExecute(unittest.TestCase):
    """Test safe_execute function."""

    def test_safe_execute_success(self):
        """Test successful execution."""
        def add(a, b):
            return a + b

        result, error = safe_execute(add, 2, 3)
        self.assertEqual(result, 5)
        self.assertIsNone(error)

    def test_safe_execute_failure(self):
        """Test failed execution."""
        def divide(a, b):
            return a / b

        result, error = safe_execute(divide, 1, 0)
        self.assertIsNone(result)
        self.assertIsNotNone(error)
        self.assertEqual(error.category, ErrorCategory.RUNTIME)


class TestHandleHttpError(unittest.TestCase):
    """Test handle_http_error function."""

    def test_handle_validation_error(self):
        """Test handling validation error."""
        info = ErrorInfo(
            category=ErrorCategory.VALIDATION,
            message="Invalid input",
        )
        detail, status = handle_http_error(info, "Default error")
        self.assertEqual(status, 400)
        self.assertIn("Invalid input", detail)

    def test_handle_api_error(self):
        """Test handling API error."""
        info = ErrorInfo(
            category=ErrorCategory.API,
            message="API timeout",
            recoverable=True,
        )
        detail, status = handle_http_error(info, "Default error")
        self.assertEqual(status, 503)
        self.assertIn("API timeout", detail)

    def test_handle_generic_exception(self):
        """Test handling generic exception."""
        exc = Exception("Something went wrong")
        detail, status = handle_http_error(exc, "Default error")
        self.assertEqual(status, 500)
        self.assertIn("Default error", detail)


if __name__ == "__main__":
    unittest.main()
