#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test suite for configuration validation system."""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.config_manager import LMConfig, LMManager, ConfigValidator
from src.exceptions import MetaPromptException, ErrorCategory


class TestLMConfigValidation(unittest.TestCase):
    """Test LMConfig validation."""

    def test_valid_cloud_config(self):
        """Test valid cloud provider configuration."""
        config = LMConfig(
            model="gemini-3.1-flash-lite-preview",
            api_base="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key="test-key-123",
            temperature=0.7,
            timeout=120,
            max_tokens=800,
        )
        errors = config.validate()
        self.assertEqual(len(errors), 0)

    def test_valid_local_config(self):
        """Test valid local model configuration (no API key needed)."""
        config = LMConfig(
            model="ollama_chat/qwen3.5:4b",
            api_base="http://localhost:11434",
            api_key="",  # No key needed for local
            temperature=0.0,
            timeout=180,
            max_tokens=260,
        )
        errors = config.validate()
        self.assertEqual(len(errors), 0)

    def test_empty_model_name(self):
        """Test empty model name detection."""
        config = LMConfig(model="", api_key="test")
        errors = config.validate()
        self.assertEqual(len(errors), 1)
        self.assertIn("Model name cannot be empty", errors[0].message)

    def test_invalid_api_base_url(self):
        """Test invalid URL format detection."""
        config = LMConfig(
            model="test-model",
            api_base="not-a-valid-url",
            api_key="test",
        )
        errors = config.validate()
        self.assertEqual(len(errors), 1)
        self.assertIn("Invalid API base URL format", errors[0].message)

    def test_missing_api_key_for_cloud(self):
        """Test missing API key for cloud provider."""
        config = LMConfig(
            model="gpt-4",
            api_base="https://api.openai.com/v1",
            api_key="",  # Missing key
        )
        errors = config.validate()
        self.assertEqual(len(errors), 1)
        self.assertIn("API key required for cloud provider", errors[0].message)

    def test_temperature_out_of_range(self):
        """Test temperature range validation."""
        config = LMConfig(model="test", api_key="test", temperature=3.0)
        errors = config.validate()
        self.assertEqual(len(errors), 1)
        self.assertIn("Temperature must be between", errors[0].message)

    def test_negative_timeout(self):
        """Test negative timeout detection."""
        config = LMConfig(model="test", api_key="test", timeout=-10)
        errors = config.validate()
        self.assertEqual(len(errors), 1)
        self.assertIn("Timeout must be positive", errors[0].message)

    def test_zero_max_tokens(self):
        """Test zero max tokens detection."""
        config = LMConfig(model="test", api_key="test", max_tokens=0)
        errors = config.validate()
        self.assertEqual(len(errors), 1)
        self.assertIn("Max tokens must be positive", errors[0].message)

    def test_multiple_errors(self):
        """Test multiple validation errors at once."""
        config = LMConfig(
            model="",  # Error 1
            api_base="invalid",  # Error 2
            api_key="",  # Error 3 (for cloud model)
            temperature=-1.0,  # Error 4
        )
        errors = config.validate()
        self.assertGreaterEqual(len(errors), 3)  # At least 3 errors


class TestLMConfigHelpers(unittest.TestCase):
    """Test LMConfig helper methods."""

    def test_is_cloud_provider_detection(self):
        """Test cloud provider detection."""
        # Cloud providers
        self.assertTrue(LMConfig(model="gemini-pro", api_key="test")._is_cloud_provider())
        self.assertTrue(LMConfig(model="gpt-4", api_key="test")._is_cloud_provider())
        self.assertTrue(LMConfig(model="claude-3", api_key="test")._is_cloud_provider())
        
        # Local providers
        self.assertFalse(LMConfig(model="ollama", api_base="http://localhost:11434")._is_cloud_provider())
        self.assertFalse(LMConfig(model="qwen", api_base="http://127.0.0.1:11434")._is_cloud_provider())

    def test_is_local_detection(self):
        """Test is_local helper method."""
        self.assertFalse(LMConfig(model="gemini-pro", api_key="test").is_local())
        self.assertTrue(LMConfig(model="ollama", api_base="http://localhost:11434").is_local())


class TestLMManagerValidation(unittest.TestCase):
    """Test LMManager validation."""

    def test_validate_success(self):
        """Test successful validation."""
        config = LMConfig(model="test", api_key="test", api_base="http://localhost")
        manager = LMManager(config)
        errors = manager.validate()
        self.assertEqual(len(errors), 0)

    def test_validate_failure_raises(self):
        """Test validation failure raises exception."""
        config = LMConfig(model="", api_key="")  # Invalid
        manager = LMManager(config)
        with self.assertRaises(MetaPromptException):
            manager.validate()


class TestConfigValidator(unittest.TestCase):
    """Test ConfigValidator utility."""

    def test_validate_all(self):
        """Test validating multiple configs."""
        primary = LMConfig(model="gemini", api_key="test", api_base="https://googleapis.com")
        fallback = LMConfig(model="ollama", api_base="http://localhost:11434")
        
        results = ConfigValidator.validate_all(primary=primary, fallback=fallback)
        
        self.assertIn("primary", results)
        self.assertIn("fallback", results)
        self.assertEqual(len(results["primary"]), 0)
        self.assertEqual(len(results["fallback"]), 0)

    def test_validate_or_raise_success(self):
        """Test validate_or_raise with valid config."""
        config = LMConfig(model="test", api_key="test", api_base="http://localhost")
        # Should not raise
        ConfigValidator.validate_or_raise(config, "test")

    def test_validate_or_raise_failure(self):
        """Test validate_or_raise with invalid config."""
        config = LMConfig(model="", api_key="")
        with self.assertRaises(MetaPromptException):
            ConfigValidator.validate_or_raise(config, "test_config")

    def test_print_validation_report(self):
        """Test printing validation report (smoke test)."""
        results = {
            "primary": [],  # Valid
            "fallback": [  # Invalid
                type('ErrorInfo', (), {
                    'message': 'Test error',
                    'recoverable': True,
                    'details': {'key': 'value'}
                })()
            ],
        }
        # Should not raise
        ConfigValidator.print_validation_report(results)


if __name__ == "__main__":
    unittest.main()
