#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prompt profiling system for tracking token usage, costs, and performance."""

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from enum import Enum

from .logger import get_logger, LogLevel


class ModelProvider(Enum):
    """Supported model providers."""
    GEMINI = "gemini"
    OPENAI = "openai"
    OLLAMA = "ollama"
    ANTHROPIC = "anthropic"
    UNKNOWN = "unknown"


@dataclass
class TokenUsage:
    """Token usage statistics."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    
    def to_dict(self) -> Dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass
class CostBreakdown:
    """Cost breakdown for API call."""
    prompt_cost: float = 0.0
    completion_cost: float = 0.0
    total_cost: float = 0.0
    currency: str = "USD"
    
    def to_dict(self) -> Dict[str, float]:
        return {
            "prompt_cost": round(self.prompt_cost, 6),
            "completion_cost": round(self.completion_cost, 6),
            "total_cost": round(self.total_cost, 6),
            "currency": self.currency,
        }


@dataclass
class PerformanceMetrics:
    """Performance metrics for API call."""
    latency_ms: float = 0.0
    tokens_per_second: float = 0.0
    first_token_latency_ms: Optional[float] = None
    
    def to_dict(self) -> Dict[str, float]:
        return {
            "latency_ms": round(self.latency_ms, 2),
            "tokens_per_second": round(self.tokens_per_second, 2),
            "first_token_latency_ms": round(self.first_token_latency_ms, 2) if self.first_token_latency_ms else None,
        }


@dataclass
class ProfiledCall:
    """Single profiled API call."""
    timestamp: str
    model: str
    provider: str
    operation: str  # e.g., "generate", "judge", "compile"
    token_usage: TokenUsage
    cost: CostBreakdown
    performance: PerformanceMetrics
    success: bool
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "model": self.model,
            "provider": self.provider,
            "operation": self.operation,
            "token_usage": self.token_usage.to_dict(),
            "cost": self.cost.to_dict(),
            "performance": self.performance.to_dict(),
            "success": self.success,
            "error_message": self.error_message,
            "metadata": self.metadata,
        }


@dataclass
class ProfileSummary:
    """Summary of profiling session."""
    started_at: str
    ended_at: str
    total_calls: int
    successful_calls: int
    failed_calls: int
    total_tokens: int
    total_cost: float
    average_latency_ms: float
    calls_by_operation: Dict[str, int]
    calls_by_model: Dict[str, int]
    cost_by_model: Dict[str, float]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "total_calls": self.total_calls,
            "successful_calls": self.successful_calls,
            "failed_calls": self.failed_calls,
            "success_rate": round(self.successful_calls / self.total_calls * 100, 1) if self.total_calls > 0 else 0,
            "total_tokens": self.total_tokens,
            "total_cost": round(self.total_cost, 6),
            "average_latency_ms": round(self.average_latency_ms, 2),
            "calls_by_operation": self.calls_by_operation,
            "calls_by_model": self.calls_by_model,
            "cost_by_model": {k: round(v, 6) for k, v in self.cost_by_model.items()},
        }


# Pricing data (per 1K tokens) - Update as needed
PRICING_PER_1K = {
    # Gemini (as of 2024)
    "gemini-3.1-flash-lite-preview": {"prompt": 0.000075, "completion": 0.0003},
    "gemini-2.0-flash": {"prompt": 0.0001, "completion": 0.0004},
    "gemini-1.5-pro": {"prompt": 0.00125, "completion": 0.005},
    
    # OpenAI
    "gpt-4o": {"prompt": 0.005, "completion": 0.015},
    "gpt-4o-mini": {"prompt": 0.00015, "completion": 0.0006},
    "gpt-4-turbo": {"prompt": 0.01, "completion": 0.03},
    "gpt-3.5-turbo": {"prompt": 0.0005, "completion": 0.0015},
    
    # Ollama (local, typically free)
    "ollama": {"prompt": 0.0, "completion": 0.0},
}


class PromptProfiler:
    """Profiler for tracking token usage, costs, and performance."""
    
    def __init__(
        self,
        log_dir: Optional[Path] = None,
        custom_pricing: Optional[Dict[str, Dict[str, float]]] = None,
    ):
        self.log_dir = Path(log_dir) if log_dir else Path("logs/profile")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.logger = get_logger("prompt_profiler")
        
        # Pricing configuration
        self.pricing = {**PRICING_PER_1K, **(custom_pricing or {})}
        
        # In-memory storage
        self.calls: List[ProfiledCall] = []
        self.started_at: Optional[str] = None
    
    def _detect_provider(self, model: str, api_base: str = "") -> ModelProvider:
        """Detect model provider from model name or API base."""
        model_lower = model.lower()
        base_lower = api_base.lower()
        
        if "gemini" in model_lower or "googleapis" in base_lower:
            return ModelProvider.GEMINI
        elif "openai" in model_lower or "api.openai" in base_lower:
            return ModelProvider.OPENAI
        elif "anthropic" in model_lower or "claude" in model_lower:
            return ModelProvider.ANTHROPIC
        elif "ollama" in model_lower or "localhost" in base_lower:
            return ModelProvider.OLLAMA
        
        return ModelProvider.UNKNOWN
    
    def _calculate_cost(self, model: str, token_usage: TokenUsage) -> CostBreakdown:
        """Calculate cost based on token usage and model pricing."""
        pricing = self.pricing.get(model, self.pricing.get("gpt-3.5-turbo", {"prompt": 0.001, "completion": 0.002}))
        
        prompt_cost = (token_usage.prompt_tokens / 1000) * pricing.get("prompt", 0.001)
        completion_cost = (token_usage.completion_tokens / 1000) * pricing.get("completion", 0.002)
        
        return CostBreakdown(
            prompt_cost=prompt_cost,
            completion_cost=completion_cost,
            total_cost=prompt_cost + completion_cost,
        )
    
    def start_call(
        self,
        model: str,
        operation: str = "generate",
        api_base: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Start profiling an API call. Returns call ID."""
        if not self.started_at:
            self.started_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        
        call_id = f"call_{len(self.calls)}_{int(time.time() * 1000)}"
        
        # Store start time in metadata
        metadata = metadata or {}
        metadata["_start_time"] = time.time()
        metadata["_model"] = model
        metadata["_operation"] = operation
        metadata["_provider"] = self._detect_provider(model, api_base).value
        
        self.logger.debug("profiler_start", f"Started profiling call {call_id[:20]}...")
        
        return call_id
    
    def end_call(
        self,
        call_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        success: bool = True,
        error_message: Optional[str] = None,
        first_token_latency_ms: Optional[float] = None,
    ) -> ProfiledCall:
        """End profiling an API call and record metrics."""
        metadata = {}
        
        # Extract metadata from call_id (simplified - in production use proper tracking)
        end_time = time.time()
        
        # Calculate metrics
        latency_ms = (end_time - metadata.get("_start_time", end_time)) * 1000
        total_tokens = prompt_tokens + completion_tokens
        tokens_per_second = (total_tokens / (latency_ms / 1000)) if latency_ms > 0 else 0
        
        model = metadata.get("_model", "unknown")
        operation = metadata.get("_operation", "generate")
        provider = metadata.get("_provider", "unknown")
        
        token_usage = TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )
        
        cost = self._calculate_cost(model, token_usage)
        
        performance = PerformanceMetrics(
            latency_ms=latency_ms,
            tokens_per_second=tokens_per_second,
            first_token_latency_ms=first_token_latency_ms,
        )
        
        call = ProfiledCall(
            timestamp=datetime.utcnow().isoformat(timespec="seconds") + "Z",
            model=model,
            provider=provider,
            operation=operation,
            token_usage=token_usage,
            cost=cost,
            performance=performance,
            success=success,
            error_message=error_message,
            metadata=metadata,
        )
        
        self.calls.append(call)
        
        self.logger.info(
            "profiler_end",
            f"Call {call_id[:20]}...: {total_tokens} tokens, ${cost.total_cost:.6f}, {latency_ms:.1f}ms",
            details={"model": model, "operation": operation},
        )
        
        return call
    
    def record_call(
        self,
        model: str,
        operation: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: float,
        success: bool = True,
        error_message: Optional[str] = None,
        api_base: str = "",
    ) -> ProfiledCall:
        """Convenience method to record a complete call in one step."""
        if not self.started_at:
            self.started_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        
        provider = self._detect_provider(model, api_base).value
        
        token_usage = TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        )
        
        cost = self._calculate_cost(model, token_usage)
        
        total_tokens = prompt_tokens + completion_tokens
        tokens_per_second = (total_tokens / (latency_ms / 1000)) if latency_ms > 0 else 0
        
        performance = PerformanceMetrics(
            latency_ms=latency_ms,
            tokens_per_second=tokens_per_second,
        )
        
        call = ProfiledCall(
            timestamp=datetime.utcnow().isoformat(timespec="seconds") + "Z",
            model=model,
            provider=provider,
            operation=operation,
            token_usage=token_usage,
            cost=cost,
            performance=performance,
            success=success,
            error_message=error_message,
        )
        
        self.calls.append(call)
        
        return call
    
    def get_summary(self) -> ProfileSummary:
        """Get summary of all profiled calls."""
        if not self.calls:
            return ProfileSummary(
                started_at=self.started_at or datetime.utcnow().isoformat(timespec="seconds") + "Z",
                ended_at=datetime.utcnow().isoformat(timespec="seconds") + "Z",
                total_calls=0,
                successful_calls=0,
                failed_calls=0,
                total_tokens=0,
                total_cost=0.0,
                average_latency_ms=0.0,
                calls_by_operation={},
                calls_by_model={},
                cost_by_model={},
            )
        
        total_tokens = sum(c.token_usage.total_tokens for c in self.calls)
        total_cost = sum(c.cost.total_cost for c in self.calls)
        avg_latency = sum(c.performance.latency_ms for c in self.calls) / len(self.calls)
        
        # Aggregate by operation
        calls_by_op: Dict[str, int] = {}
        for c in self.calls:
            calls_by_op[c.operation] = calls_by_op.get(c.operation, 0) + 1
        
        # Aggregate by model
        calls_by_model: Dict[str, int] = {}
        cost_by_model: Dict[str, float] = {}
        for c in self.calls:
            calls_by_model[c.model] = calls_by_model.get(c.model, 0) + 1
            cost_by_model[c.model] = cost_by_model.get(c.model, 0.0) + c.cost.total_cost
        
        return ProfileSummary(
            started_at=self.started_at or self.calls[0].timestamp,
            ended_at=self.calls[-1].timestamp if self.calls else datetime.utcnow().isoformat(timespec="seconds") + "Z",
            total_calls=len(self.calls),
            successful_calls=sum(1 for c in self.calls if c.success),
            failed_calls=sum(1 for c in self.calls if not c.success),
            total_tokens=total_tokens,
            total_cost=total_cost,
            average_latency_ms=avg_latency,
            calls_by_operation=calls_by_op,
            calls_by_model=calls_by_model,
            cost_by_model=cost_by_model,
        )
    
    def save_report(self, filename: Optional[str] = None) -> Path:
        """Save profiling report to file."""
        if filename is None:
            filename = f"profile_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        
        report_path = self.log_dir / filename
        
        report_data = {
            "summary": self.get_summary().to_dict(),
            "calls": [c.to_dict() for c in self.calls],
        }
        
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, ensure_ascii=False, indent=2)
        
        self.logger.info("profiler_report_saved", f"Report saved to {report_path}")
        
        return report_path
    
    def print_summary(self):
        """Print summary to console."""
        summary = self.get_summary()
        
        print("\n" + "=" * 72)
        print("Prompt Profiler Summary")
        print("=" * 72)
        print(f"📊 Total Calls: {summary.total_calls} ({summary.successful_calls} successful, {summary.failed_calls} failed)")
        print(f"🔢 Total Tokens: {summary.total_tokens:,}")
        print(f"💰 Total Cost: ${summary.total_cost:.6f}")
        print(f"⚡ Average Latency: {summary.average_latency_ms:.1f}ms")
        
        if summary.calls_by_model:
            print("\n📈 Calls by Model:")
            for model, count in sorted(summary.calls_by_model.items(), key=lambda x: -x[1]):
                cost = summary.cost_by_model.get(model, 0)
                print(f"  - {model}: {count} calls, ${cost:.6f}")
        
        if summary.calls_by_operation:
            print("\n📈 Calls by Operation:")
            for op, count in sorted(summary.calls_by_operation.items(), key=lambda x: -x[1]):
                print(f"  - {op}: {count} calls")
        
        print("=" * 72 + "\n")


# Global profiler instance
_global_profiler: Optional[PromptProfiler] = None


def get_profiler(log_dir: Optional[Path] = None) -> PromptProfiler:
    """Get or create global profiler instance."""
    global _global_profiler
    if _global_profiler is None:
        _global_profiler = PromptProfiler(log_dir=log_dir)
    return _global_profiler


def reset_profiler():
    """Reset global profiler instance."""
    global _global_profiler
    _global_profiler = None
