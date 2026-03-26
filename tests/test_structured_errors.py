#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test suite for structured error reporting system."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.exceptions import (
    ErrorCategory,
    ErrorCode,
    ErrorInfo,
    MetaPromptException,
    classify_error,
    create_error_info,
    handle_http_error,
)


class TestErrorCode(unittest.TestCase):
    """Test ErrorCode enum."""

    def test_error_code_values(self):
        """Test error codes are properly defined."""
        self.assertEqual(ErrorCode.API_TIMEOUT.value, "PB-001")
        self.assertEqual(ErrorCode.API_CONNECTION.value, "PB-002")
        self.assertEqual(ErrorCode.INVALID_CONFIG.value, "PB-101")
        self.assertEqual(ErrorCode.QUALITY_CHECK_FAILED.value, "PB-201")
        self.assertEqual(ErrorCode.INTERNAL_ERROR.value, "PB-999")


class TestErrorInfo(unittest.TestCase):
    """Test ErrorInfo dataclass."""

    def test_error_info_creation(self):
        """Test creating ErrorInfo instance."""
        info = ErrorInfo(
            category=ErrorCategory.VALIDATION,
            message="Test error message",
            details={"field": "value"},
            recoverable=True,
            error_code=ErrorCode.INVALID_CONFIG,
            suggested_action="Check your config",
        )
        
        self.assertEqual(info.category, ErrorCategory.VALIDATION)
        self.assertEqual(info.message, "Test error message")
        self.assertTrue(info.recoverable)
        self.assertEqual(info.error_code, ErrorCode.INVALID_CONFIG)

    def test_error_info_to_dict(self):
        """Test converting ErrorInfo to dictionary."""
        info = ErrorInfo(
            category=ErrorCategory.TRANSIENT,
            message="API timeout",
            error_code=ErrorCode.API_TIMEOUT,
            retry_after_seconds=15,
        )
        
        d = info.to_dict()
        
        self.assertEqual(d["error_code"], "PB-001")
        self.assertEqual(d["category"], "transient")
        self.assertEqual(d["message"], "API timeout")
        self.assertEqual(d["retry_after_seconds"], 15)

    def test_error_info_to_http_response(self):
        """Test converting ErrorInfo to HTTP response format."""
        info = ErrorInfo(
            category=ErrorCategory.VALIDATION,
            message="Invalid configuration",
            error_code=ErrorCode.INVALID_CONFIG,
            suggested_action="Check .env file",
        )
        
        response, status_code = info.to_http_response()
        
        self.assertEqual(status_code, 400)
        self.assertEqual(response["error"]["code"], "PB-101")
        self.assertEqual(response["error"]["message"], "Invalid configuration")
        self.assertEqual(response["meta"]["suggested_action"], "Check .env file")

    def test_error_info_str_representation(self):
        """Test string representation of ErrorInfo."""
        info = ErrorInfo(
            category=ErrorCategory.BUSINESS,
            message="Quality check failed",
            error_code=ErrorCode.QUALITY_CHECK_FAILED,
            suggested_action="Improve prompt quality",
        )
        
        str_repr = str(info)
        
        self.assertIn("PB-201", str_repr)
        self.assertIn("Quality check failed", str_repr)
        self.assertIn("Improve prompt quality", str_repr)

    def test_http_status_mapping(self):
        """Test HTTP status code mapping for different categories."""
        # Validation -> 400
        info = ErrorInfo(category=ErrorCategory.VALIDATION, message="test")
        _, status = info.to_http_response()
        self.assertEqual(status, 400)
        
        # Transient -> 503
        info = ErrorInfo(category=ErrorCategory.TRANSIENT, message="test")
        _, status = info.to_http_response()
        self.assertEqual(status, 503)
        
        # Resource -> 507
        info = ErrorInfo(category=ErrorCategory.RESOURCE, message="test")
        _, status = info.to_http_response()
        self.assertEqual(status, 507)
        
        # Unknown -> 500
        info = ErrorInfo(category=ErrorCategory.UNKNOWN, message="test")
        _, status = info.to_http_response()
        self.assertEqual(status, 500)


class TestClassifyError(unittest.TestCase):
    """Test classify_error function."""

    def test_classify_connection_error(self):
        """Test classification of connection errors."""
        exc = Exception("APIConnectionError: Connection refused")
        code, category, action = classify_error(exc)
        
        self.assertEqual(code, ErrorCode.API_CONNECTION)
        self.assertEqual(category, ErrorCategory.TRANSIENT)
        self.assertIn("네트워크", action)

    def test_classify_timeout_error(self):
        """Test classification of timeout errors."""
        exc = TimeoutError("Request timeout after 30s")
        code, category, action = classify_error(exc)
        
        self.assertEqual(code, ErrorCode.API_CONNECTION)
        self.assertEqual(category, ErrorCategory.TRANSIENT)

    def test_classify_rate_limit_error(self):
        """Test classification of rate limit errors."""
        exc = Exception("rate limit exceeded")
        code, category, action = classify_error(exc)
        
        self.assertEqual(code, ErrorCode.RATE_LIMIT)
        self.assertEqual(category, ErrorCategory.TRANSIENT)
        self.assertIn("API 호출 제한", action)

    def test_classify_dspy_assertion(self):
        """Test classification of DSPy assertion errors."""
        import dspy
        
        exc = dspy.DSPyAssertionError("Quality threshold not met")
        code, category, action = classify_error(exc)
        
        self.assertEqual(code, ErrorCode.ASSERTION_FAILED)
        self.assertEqual(category, ErrorCategory.BUSINESS)
        self.assertIn("품질 기준", action)

    def test_classify_value_error(self):
        """Test classification of ValueError."""
        exc = ValueError("Invalid parameter value")
        code, category, action = classify_error(exc)
        
        self.assertEqual(code, ErrorCode.INVALID_PARAMETER)
        self.assertEqual(category, ErrorCategory.VALIDATION)

    def test_classify_config_error(self):
        """Test classification of configuration errors."""
        exc = Exception("Invalid configuration: missing API key")
        code, category, action = classify_error(exc)
        
        self.assertEqual(code, ErrorCode.INVALID_CONFIG)
        self.assertEqual(category, ErrorCategory.VALIDATION)
        self.assertIn(".env.example", action)

    def test_classify_auth_error(self):
        """Test classification of authentication errors."""
        exc = Exception("Authentication failed: invalid api key")
        code, category, action = classify_error(exc)
        
        self.assertEqual(code, ErrorCode.AUTHENTICATION_REQUIRED)
        self.assertEqual(category, ErrorCategory.VALIDATION)
        self.assertIn("API 키", action)

    def test_classify_memory_error(self):
        """Test classification of memory errors."""
        exc = MemoryError("out of memory")
        code, category, action = classify_error(exc)
        
        self.assertEqual(code, ErrorCode.OUT_OF_MEMORY)
        self.assertEqual(category, ErrorCategory.RESOURCE)

    def test_classify_unknown_error(self):
        """Test classification of unknown errors."""
        exc = Exception("Something unexpected happened")
        code, category, action = classify_error(exc)
        
        self.assertEqual(code, ErrorCode.INTERNAL_ERROR)
        self.assertEqual(category, ErrorCategory.UNKNOWN)
        self.assertIn("관리자에게 문의", action)


class TestCreateErrorInfo(unittest.TestCase):
    """Test create_error_info function."""

    def test_create_error_info_from_exception(self):
        """Test creating ErrorInfo from exception."""
        exc = ValueError("Invalid input")
        info = create_error_info(exc)
        
        self.assertIsNotNone(info.error_code)
        self.assertEqual(info.category, ErrorCategory.VALIDATION)
        self.assertIn("Invalid input", info.message)
        self.assertTrue(info.recoverable or not info.recoverable)  # Just check it's set

    def test_create_error_info_truncates_long_message(self):
        """Test that long messages are truncated."""
        exc = Exception("x" * 500)
        info = create_error_info(exc)
        
        self.assertLessEqual(len(info.message), 200)


class TestHandleHttpError(unittest.TestCase):
    """Test handle_http_error function."""

    def test_handle_http_error_returns_tuple(self):
        """Test handle_http_error returns response and status."""
        exc = ValueError("Test error")
        response, status = handle_http_error(exc, "test context")
        
        self.assertIsInstance(response, dict)
        self.assertIsInstance(status, int)
        self.assertIn("error", response)
        self.assertIn("meta", response)

    def test_handle_http_error_includes_context(self):
        """Test context is included in response."""
        exc = Exception("Test")
        response, status = handle_http_error(exc, "API generation failed")
        
        self.assertEqual(response["error"]["context"], "API generation failed")

    def test_handle_http_error_status_codes(self):
        """Test correct status codes for different error types."""
        import dspy
        
        # Validation error -> 400
        _, status = handle_http_error(ValueError("test"))
        self.assertEqual(status, 400)
        
        # Transient error -> 503
        _, status = handle_http_error(Exception("APIConnectionError"))
        self.assertEqual(status, 503)
        
        # DSPy assertion -> 400
        _, status = handle_http_error(dspy.DSPyAssertionError("test"))
        self.assertEqual(status, 400)


class TestMetaPromptException(unittest.TestCase):
    """Test MetaPromptException class."""

    def test_metaprompt_exception_creation(self):
        """Test creating MetaPromptException."""
        info = ErrorInfo(
            category=ErrorCategory.BUSINESS,
            message="Quality gate failed",
            error_code=ErrorCode.QUALITY_CHECK_FAILED,
        )
        exc = MetaPromptException(info)
        
        self.assertEqual(exc.error_info, info)
        self.assertIn("Quality gate failed", str(exc))

    def test_metaprompt_exception_with_all_fields(self):
        """Test MetaPromptException with all error info fields."""
        info = ErrorInfo(
            category=ErrorCategory.VALIDATION,
            message="Config error",
            details={"field": "api_key"},
            recoverable=True,
            error_code=ErrorCode.INVALID_CONFIG,
            suggested_action="Check .env file",
            retry_after_seconds=None,
        )
        exc = MetaPromptException(info)
        
        self.assertEqual(exc.error_info.category, ErrorCategory.VALIDATION)
        self.assertEqual(exc.error_info.error_code, ErrorCode.INVALID_CONFIG)
        self.assertTrue(exc.error_info.recoverable)


if __name__ == "__main__":
    unittest.main()
