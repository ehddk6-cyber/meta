#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unified configuration management for LM setup and environment variables."""

import os
import re
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

import dspy

from .exceptions import MetaPromptException, ErrorInfo, ErrorCategory


@dataclass
class LMConfig:
    """Language Model configuration with unified environment variable handling."""
    model: str = field(default_factory=lambda: os.getenv("PRIMARY_MODEL", "gemini-3.1-flash-lite-preview"))
    api_base: str = field(default_factory=lambda: os.getenv("PRIMARY_API_BASE", os.getenv("GEMINI_API_BASE", "https://generativelanguage.googleapis.com/v1beta/openai/")))
    api_key: str = field(default_factory=lambda: os.getenv("PRIMARY_API_KEY", os.getenv("GEMINI_API_KEY", "")))
    temperature: float = 0.0
    timeout: int = 120
    max_tokens: int = 800

    def validate(self) -> List[ErrorInfo]:
        """Validate configuration and return list of errors."""
        errors = []
        
        # Model name validation
        if not self.model or not self.model.strip():
            errors.append(ErrorInfo(
                category=ErrorCategory.VALIDATION,
                message="Model name cannot be empty",
                details={"field": "model", "value": self.model},
                recoverable=False,
            ))
        
        # API base validation (must be valid URL)
        if self.api_base:
            url_pattern = re.compile(r'^https?://[\w\-._:/?=&%]+$')
            if not url_pattern.match(self.api_base):
                errors.append(ErrorInfo(
                    category=ErrorCategory.VALIDATION,
                    message=f"Invalid API base URL format: {self.api_base}",
                    details={"field": "api_base", "value": self.api_base},
                    recoverable=False,
                ))
        
        # API key validation for cloud providers
        if self._is_cloud_provider() and not self.api_key:
            errors.append(ErrorInfo(
                category=ErrorCategory.VALIDATION,
                message="API key required for cloud provider",
                details={
                    "field": "api_key",
                    "model": self.model,
                    "hint": "Set PRIMARY_API_KEY environment variable or use local model",
                },
                recoverable=True,
            ))
        
        # Temperature range validation
        if not (0.0 <= self.temperature <= 2.0):
            errors.append(ErrorInfo(
                category=ErrorCategory.VALIDATION,
                message=f"Temperature must be between 0.0 and 2.0, got {self.temperature}",
                details={"field": "temperature", "value": self.temperature},
                recoverable=True,
            ))
        
        # Timeout validation
        if self.timeout <= 0:
            errors.append(ErrorInfo(
                category=ErrorCategory.VALIDATION,
                message=f"Timeout must be positive, got {self.timeout}",
                details={"field": "timeout", "value": self.timeout},
                recoverable=True,
            ))
        
        # Max tokens validation
        if self.max_tokens <= 0:
            errors.append(ErrorInfo(
                category=ErrorCategory.VALIDATION,
                message=f"Max tokens must be positive, got {self.max_tokens}",
                details={"field": "max_tokens", "value": self.max_tokens},
                recoverable=True,
            ))
        
        return errors

    def _is_cloud_provider(self) -> bool:
        """Check if model is a cloud provider (requires API key)."""
        cloud_indicators = [
            "gemini", "google",
            "gpt", "openai",
            "claude", "anthropic",
            "api.openai.com",
            "generativelanguage.googleapis.com",
        ]
        model_lower = (self.model or "").lower()
        base_lower = (self.api_base or "").lower()
        
        # Local providers don't need API keys
        local_indicators = ["localhost", "127.0.0.1", "ollama", "qwen"]
        if any(ind in base_lower for ind in local_indicators):
            return False
        
        return any(ind in model_lower or ind in base_lower for ind in cloud_indicators)

    def is_local(self) -> bool:
        """Check if configuration uses local model."""
        return not self._is_cloud_provider()

    @classmethod
    def from_env(cls, prefix: str = "") -> "LMConfig":
        """Create config from environment variables with optional prefix."""
        return cls(
            model=os.getenv(f"{prefix}_MODEL", os.getenv("PRIMARY_MODEL", "gemini-3.1-flash-lite-preview")),
            api_base=os.getenv(f"{prefix}_API_BASE", os.getenv("PRIMARY_API_BASE", os.getenv("GEMINI_API_BASE", "https://generativelanguage.googleapis.com/v1beta/openai/"))),
            api_key=os.getenv(f"{prefix}_API_KEY", os.getenv("PRIMARY_API_KEY", os.getenv("GEMINI_API_KEY", ""))),
            temperature=float(os.getenv(f"{prefix}_TEMPERATURE", "0.0")),
            timeout=int(os.getenv(f"{prefix}_TIMEOUT", "120")),
            max_tokens=int(os.getenv(f"{prefix}_MAX_TOKENS", "800")),
        )


class LMManager:
    """Unified LM creation and configuration management."""

    def __init__(self, config: Optional[LMConfig] = None):
        self.config = config or LMConfig()

    def validate(self) -> List[ErrorInfo]:
        """Validate configuration and raise exception if invalid."""
        errors = self.config.validate()
        if errors:
            error_messages = [e.message for e in errors]
            raise MetaPromptException(ErrorInfo(
                category=ErrorCategory.VALIDATION,
                message="Configuration validation failed: " + "; ".join(error_messages),
                details={"errors": [e.to_dict() for e in errors]},
                recoverable=False,
            ))
        return errors

    def create_lm(self) -> dspy.LM:
        """Create dspy.LM instance from configuration."""
        return dspy.LM(
            model=self.config.model,
            api_base=self.config.api_base,
            api_key=self.config.api_key,
            temperature=self.config.temperature,
            timeout=self.config.timeout,
            max_tokens=self.config.max_tokens,
        )

    def create_judge_lm(self) -> dspy.LM:
        """Create LLM judge instance (always deterministic)."""
        return dspy.LM(
            model=self.config.model,
            api_base=self.config.api_base,
            api_key=self.config.api_key,
            temperature=0.0,  # Always deterministic for judging
            timeout=self.config.timeout,
            max_tokens=120,  # Short responses for judging
        )

    def configure_dspy(self):
        """Configure DSPy globally with this LM."""
        lm = self.create_lm()
        dspy.configure(lm=lm)
        return lm

    @staticmethod
    def create_fallback_config() -> LMConfig:
        """Create fallback configuration (Qwen/Ollama)."""
        return LMConfig(
            model=os.getenv("FALLBACK_MODEL", "ollama_chat/qwen3.5:4b"),
            api_base=os.getenv("FALLBACK_API_BASE", os.getenv("QWEN_API_BASE", os.getenv("OLLAMA_API_BASE", "http://localhost:11434"))),
            api_key=os.getenv("FALLBACK_API_KEY", os.getenv("QWEN_API_KEY", os.getenv("OLLAMA_API_KEY", ""))),
            temperature=0.0,
            timeout=180,
            max_tokens=260,
        )

    @staticmethod
    def create_third_config() -> LMConfig:
        """Create third/final fallback configuration. Default to local Ollama."""
        return LMConfig(
            model=os.getenv("THIRD_MODEL", "ollama_chat/llama3.1:8b"),
            api_base=os.getenv("THIRD_API_BASE", os.getenv("OLLAMA_API_BASE", "http://localhost:11434")),
            api_key=os.getenv("THIRD_API_KEY", os.getenv("OLLAMA_API_KEY", "")),
            temperature=0.0,
            timeout=180,
            max_tokens=260,
        )


# Convenience functions for backward compatibility
def make_lm(model: str, api_base: str, api_key: str, temperature: float, timeout: int, max_tokens: int) -> dspy.LM:
    """Backward compatible LM creation - delegates to new system."""
    config = LMConfig(
        model=model,
        api_base=api_base,
        api_key=api_key,
        temperature=temperature,
        timeout=timeout,
        max_tokens=max_tokens,
    )
    return LMManager(config).create_lm()


def default_model() -> str:
    """Get default model name."""
    return LMConfig().model


def default_api_base() -> str:
    """Get default API base."""
    return LMConfig().api_base


def default_api_key() -> str:
    """Get default API key."""
    return LMConfig().api_key


class ConfigValidator:
    """Centralized configuration validation utility."""

    @staticmethod
    def validate_all(
        primary: Optional[LMConfig] = None,
        fallback: Optional[LMConfig] = None,
        third: Optional[LMConfig] = None,
    ) -> Dict[str, List[ErrorInfo]]:
        """Validate multiple configurations and return results by name."""
        results = {}
        
        if primary:
            results["primary"] = primary.validate()
        if fallback:
            results["fallback"] = fallback.validate()
        if third:
            results["third"] = third.validate()
        
        return results

    @staticmethod
    def validate_or_raise(
        config: LMConfig,
        name: str = "config",
    ) -> None:
        """Validate configuration and raise exception if invalid."""
        errors = config.validate()
        if errors:
            error_messages = [e.message for e in errors]
            raise MetaPromptException(ErrorInfo(
                category=ErrorCategory.VALIDATION,
                message=f"{name} validation failed: " + "; ".join(error_messages),
                details={"config_name": name, "errors": [e.to_dict() for e in errors]},
                recoverable=False,
            ))

    @staticmethod
    def print_validation_report(
        results: Dict[str, List[ErrorInfo]],
    ) -> None:
        """Print validation report to console."""
        print("\n" + "=" * 60)
        print("Configuration Validation Report")
        print("=" * 60)
        
        all_valid = True
        for name, errors in results.items():
            status = "✅" if not errors else "❌"
            print(f"\n{status} {name.upper()}")
            
            if errors:
                all_valid = False
                for error in errors:
                    recoverable = "⚠️" if error.recoverable else "🚨"
                    print(f"  {recoverable} {error.message}")
                    if error.details:
                        print(f"     Details: {error.details}")
            else:
                print(f"  All checks passed")
        
        print("\n" + "=" * 60)
        if all_valid:
            print("✅ All configurations are valid")
        else:
            print("❌ Some configurations have errors")
        print("=" * 60 + "\n")