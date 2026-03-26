#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unified exception handling and error recovery system."""

import time
from dataclasses import dataclass, field, asdict
from enum import Enum
from functools import wraps
from typing import Callable, Optional, TypeVar, Dict, Any, Tuple

import dspy


class ErrorCategory(Enum):
    """Error categories for different handling strategies."""
    TRANSIENT = "transient"  # Retryable: API connection, timeout
    VALIDATION = "validation"  # Input error, config error
    RESOURCE = "resource"  # OOM, disk full
    BUSINESS = "business"  # DSPy assertion, quality threshold
    UNKNOWN = "unknown"


class ErrorCode(Enum):
    """Standardized error codes for API responses."""
    # Transient errors (5xx)
    API_TIMEOUT = "PB-001"
    API_CONNECTION = "PB-002"
    RATE_LIMIT = "PB-003"
    SERVICE_UNAVAILABLE = "PB-004"
    
    # Validation errors (4xx)
    INVALID_CONFIG = "PB-101"
    MISSING_REQUIRED_FIELD = "PB-102"
    INVALID_PARAMETER = "PB-103"
    AUTHENTICATION_REQUIRED = "PB-104"
    
    # Business logic errors (4xx)
    QUALITY_CHECK_FAILED = "PB-201"
    ASSERTION_FAILED = "PB-202"
    COMPILATION_FAILED = "PB-203"
    
    # Resource errors (5xx)
    OUT_OF_MEMORY = "PB-301"
    DISK_FULL = "PB-302"
    PERMISSION_DENIED = "PB-303"
    
    # Unknown errors (5xx)
    INTERNAL_ERROR = "PB-999"


@dataclass
class ErrorInfo:
    """Structured error information."""
    category: ErrorCategory
    message: str
    details: Optional[Dict[str, Any]] = field(default_factory=dict)
    recoverable: bool = False
    error_code: Optional[ErrorCode] = None
    suggested_action: str = ""
    retry_after_seconds: Optional[int] = None
    
    def __str__(self) -> str:
        parts = [f"[{self.category.value.upper()}] {self.message}"]
        if self.error_code:
            parts.insert(0, f"[{self.error_code.value}]")
        if self.suggested_action:
            parts.append(f"💡 {self.suggested_action}")
        if self.details:
            parts.append(f"📋 Details: {self.details}")
        return "\n".join(parts)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "error_code": self.error_code.value if self.error_code else None,
            "category": self.category.value,
            "message": self.message,
            "details": self.details or {},
            "recoverable": self.recoverable,
            "suggested_action": self.suggested_action,
            "retry_after_seconds": self.retry_after_seconds,
        }
    
    def to_http_response(self) -> Dict[str, Any]:
        """Convert to HTTP error response format."""
        status_code = self._get_http_status()
        return {
            "error": {
                "code": self.error_code.value if self.error_code else "UNKNOWN",
                "message": self.message,
                "category": self.category.value,
                "details": self.details or {},
            },
            "meta": {
                "recoverable": self.recoverable,
                "suggested_action": self.suggested_action,
                "retry_after_seconds": self.retry_after_seconds,
            },
        }, status_code
    
    def _get_http_status(self) -> int:
        """Map error category to HTTP status code."""
        mapping = {
            ErrorCategory.VALIDATION: 400,
            ErrorCategory.BUSINESS: 400,
            ErrorCategory.TRANSIENT: 503,
            ErrorCategory.RESOURCE: 507,
            ErrorCategory.UNKNOWN: 500,
        }
        return mapping.get(self.category, 500)


class MetaPromptException(Exception):
    """Base exception for meta prompt factory."""
    def __init__(self, error_info: ErrorInfo):
        super().__init__(str(error_info))
        self.error_info = error_info


def classify_error(exc: Exception) -> Tuple[ErrorCode, ErrorCategory, str]:
    """Classify exception into error code, category, and suggested action.
    
    Returns:
        Tuple of (ErrorCode, ErrorCategory, suggested_action)
    """
    msg = str(exc)
    exc_type = type(exc).__name__

    # Transient errors - retryable (5xx)
    transient_patterns = [
        "APIConnectionError",
        "Connection refused",
        "Connection reset",
        "unexpected EOF",
        "Timeout",
    ]
    if any(pattern in msg for pattern in transient_patterns):
        return (
            ErrorCode.API_CONNECTION,
            ErrorCategory.TRANSIENT,
            "네트워크 연결을 확인하거나 15 초 후 다시 시도하세요. 자동으로 재시도됩니다.",
        )
    
    # Rate limiting
    if "rate limit" in msg.lower() or "429" in msg:
        return (
            ErrorCode.RATE_LIMIT,
            ErrorCategory.TRANSIENT,
            "API 호출 제한에 도달했습니다. 60 초 후 다시 시도하거나 API 키를 업그레이드하세요.",
        )
    
    # HTTP 502/503
    if "503" in msg or "502" in msg:
        return (
            ErrorCode.SERVICE_UNAVAILABLE,
            ErrorCategory.TRANSIENT,
            "서비스가 일시적으로 사용 불가합니다. 잠시 후 다시 시도하세요.",
        )

    # DSPy assertion errors - business logic (4xx)
    if isinstance(exc, dspy.DSPyAssertionError):
        return (
            ErrorCode.ASSERTION_FAILED,
            ErrorCategory.BUSINESS,
            "프롬프트 품질 기준을 충족하지 못했습니다. 프롬프트를 수정하거나 다시 컴파일하세요.",
        )

    # Validation errors - configuration/input (4xx)
    if exc_type in ("ValueError", "ValidationError", "KeyError"):
        return (
            ErrorCode.INVALID_PARAMETER,
            ErrorCategory.VALIDATION,
            "입력 파라미터를 확인하세요. 자세한 내용은 에러 메시지를 참조하세요.",
        )
    
    # Config errors
    if "config" in msg.lower() or "configuration" in msg.lower():
        return (
            ErrorCode.INVALID_CONFIG,
            ErrorCategory.VALIDATION,
            "설정 파일을 확인하세요. .env.example 을 참조하여 올바른 값을 설정하세요.",
        )
    
    # Auth errors
    if "auth" in msg.lower() or "401" in msg or "api key" in msg.lower():
        return (
            ErrorCode.AUTHENTICATION_REQUIRED,
            ErrorCategory.VALIDATION,
            "API 키가 없거나 만료되었습니다. PRIMARY_API_KEY 환경 변수를 설정하세요.",
        )

    # Resource errors - disk, memory (5xx)
    resource_patterns = [
        "No space",
        "MemoryError",
        "out of memory",
    ]
    if any(pattern in msg for pattern in resource_patterns):
        return (
            ErrorCode.OUT_OF_MEMORY,
            ErrorCategory.RESOURCE,
            "시스템 리소스가 부족합니다. 다른 프로세스를 종료하거나 디스크 공간을 확보하세요.",
        )
    
    if "Permission denied" in msg:
        return (
            ErrorCode.PERMISSION_DENIED,
            ErrorCategory.RESOURCE,
            "파일 또는 디렉토리 권한이 없습니다. 소유자와 권한 설정을 확인하세요.",
        )

    # Default: unknown error
    return (
        ErrorCode.INTERNAL_ERROR,
        ErrorCategory.UNKNOWN,
        "예상치 못한 오류가 발생했습니다. 로그를 확인하고 관리자에게 문의하세요.",
    )


def create_error_info(exc: Exception) -> ErrorInfo:
    """Create structured error info from exception."""
    error_code, category, suggested_action = classify_error(exc)
    msg = str(exc)[:200]  # Limit message length

    retryable = category == ErrorCategory.TRANSIENT
    retry_after = 15 if retryable else None

    return ErrorInfo(
        category=category,
        message=msg,
        details={"exception_type": type(exc).__name__},
        recoverable=retryable,
        error_code=error_code,
        suggested_action=suggested_action,
        retry_after_seconds=retry_after,
    )


# Retry decorator with exponential backoff
T = TypeVar('T')


def retry_on_transient(
    max_retries: int = 3,
    initial_delay: float = 1.0,
    backoff_factor: float = 2.0,
    on_retry: Optional[Callable[[int, ErrorInfo], None]] = None,
):
    """Decorator for retrying functions on transient errors."""
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_error_info = None
            delay = initial_delay

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    error_info = create_error_info(e)
                    last_error_info = error_info

                    if not error_info.retryable or attempt >= max_retries:
                        # Wrap in custom exception with structured info
                        raise MetaPromptException(error_info) from e

                    # Retry with backoff
                    if on_retry:
                        on_retry(attempt + 1, error_info)

                    print(f"⚠️ {error_info.category.value.upper()} error (attempt {attempt + 1}/{max_retries}): {error_info.message[:150]}")
                    print(f"⏳ Retrying in {delay:.1f}s...")

                    time.sleep(delay)
                    delay *= backoff_factor

            # Should not reach here
            raise MetaPromptException(last_error_info) if last_error_info else RuntimeError("Unknown error")

        return wrapper
    return decorator


def safe_execute(func: Callable[..., T], *args, **kwargs) -> tuple[T, Optional[ErrorInfo]]:
    """Execute function safely and return (result, error_info)."""
    try:
        return func(*args, **kwargs), None
    except Exception as e:
        error_info = create_error_info(e)
        return None, error_info


def handle_http_error(e: Exception, context: str = "") -> Tuple[Dict[str, Any], int]:
    """Convert exceptions to HTTP error responses for API.
    
    Returns:
        Tuple of (error_response_dict, http_status_code)
    """
    error_info = create_error_info(e)
    error_response, status_code = error_info.to_http_response()
    
    # Add context if provided
    if context:
        error_response["error"]["context"] = context
    
    return error_response, status_code
