#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A/B testing framework for comparing prompt versions in production."""

import json
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from enum import Enum

from .logger import get_logger, LogLevel


class TrafficAllocation(Enum):
    """Traffic allocation strategies."""
    EVEN = "even"  # 50/50 split
    WEIGHTED = "weighted"  # Configurable split
    ADAPTIVE = "adaptive"  # Adjust based on performance


@dataclass
class ABTestVariant:
    """A/B test variant configuration."""
    variant_id: str
    artifact_path: str
    name: str
    description: str = ""
    weight: float = 0.5  # Traffic percentage (0.0-1.0)
    is_control: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ABTestExposure:
    """Record of user exposure to a variant."""
    exposure_id: str
    test_id: str
    variant_id: str
    user_id: Optional[str]
    timestamp: str
    context: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ABTestOutcome:
    """Recorded outcome for an exposure."""
    outcome_id: str
    exposure_id: str
    metric_name: str
    metric_value: float
    timestamp: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ABTestResults:
    """Statistical results of A/B test."""
    test_id: str
    completed_at: str
    total_exposures: int
    total_outcomes: int
    
    # Per-variant stats
    variant_stats: Dict[str, Dict[str, Any]]
    
    # Winner determination
    winner_variant_id: Optional[str]
    confidence_level: float
    statistical_significance: bool
    
    # Metric comparisons
    metric_comparisons: Dict[str, Dict[str, float]]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "test_id": self.test_id,
            "completed_at": self.completed_at,
            "total_exposures": self.total_exposures,
            "total_outcomes": self.total_outcomes,
            "variant_stats": self.variant_stats,
            "winner_variant_id": self.winner_variant_id,
            "confidence_level": round(self.confidence_level, 2),
            "statistical_significance": self.statistical_significance,
            "metric_comparisons": self.metric_comparisons,
        }


class ABTestExperiment:
    """Single A/B test experiment."""
    
    def __init__(
        self,
        test_id: str,
        variants: List[ABTestVariant],
        allocation: TrafficAllocation = TrafficAllocation.EVEN,
        log_dir: Optional[Path] = None,
    ):
        self.test_id = test_id
        self.variants = variants
        self.allocation = allocation
        self.log_dir = Path(log_dir) if log_dir else Path("logs/ab_tests")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.logger = get_logger(f"ab_test_{test_id}")
        
        self.started_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        self.exposures: List[ABTestExposure] = []
        self.outcomes: List[ABTestOutcome] = []
        self.is_active = True
        
        # Normalize weights
        self._normalize_weights()
    
    def _normalize_weights(self):
        """Normalize variant weights to sum to 1.0."""
        if self.allocation == TrafficAllocation.EVEN:
            weight = 1.0 / len(self.variants)
            for v in self.variants:
                v.weight = weight
        else:
            total = sum(v.weight for v in self.variants)
            if total > 0:
                for v in self.variants:
                    v.weight /= total
    
    def assign_variant(self, user_id: Optional[str] = None) -> ABTestVariant:
        """Assign a variant to a user based on allocation strategy."""
        if not self.is_active:
            raise RuntimeError("Test is not active")
        
        # Use user_id for consistent assignment (sticky)
        if user_id:
            random.seed(hash(user_id))
        
        # Weighted random selection
        r = random.random()
        cumulative = 0.0
        
        for variant in self.variants:
            cumulative += variant.weight
            if r <= cumulative:
                return variant
        
        return self.variants[-1]  # Fallback to last variant
    
    def record_exposure(
        self,
        variant: ABTestVariant,
        user_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> ABTestExposure:
        """Record user exposure to a variant."""
        exposure = ABTestExposure(
            exposure_id=f"exp_{self.test_id}_{len(self.exposures)}_{int(time.time() * 1000)}",
            test_id=self.test_id,
            variant_id=variant.variant_id,
            user_id=user_id,
            timestamp=datetime.utcnow().isoformat(timespec="seconds") + "Z",
            context=context or {},
        )
        
        self.exposures.append(exposure)
        self.logger.debug("exposure_recorded", f"User {user_id} -> {variant.variant_id}")
        
        return exposure
    
    def record_outcome(
        self,
        exposure: ABTestExposure,
        metric_name: str,
        metric_value: float,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ABTestOutcome:
        """Record outcome for an exposure."""
        outcome = ABTestOutcome(
            outcome_id=f"out_{exposure.exposure_id}_{len(self.outcomes)}",
            exposure_id=exposure.exposure_id,
            metric_name=metric_name,
            metric_value=metric_value,
            timestamp=datetime.utcnow().isoformat(timespec="seconds") + "Z",
            metadata=metadata or {},
        )
        
        self.outcomes.append(outcome)
        
        return outcome
    
    def get_results(self) -> ABTestResults:
        """Calculate statistical results."""
        # Group by variant
        variant_exposures: Dict[str, List[ABTestExposure]] = {}
        variant_outcomes: Dict[str, List[ABTestOutcome]] = {}
        
        for exp in self.exposures:
            if exp.variant_id not in variant_exposures:
                variant_exposures[exp.variant_id] = []
            variant_exposures[exp.variant_id].append(exp)
        
        for out in self.outcomes:
            # Find exposure
            for exp in self.exposures:
                if exp.exposure_id == out.exposure_id:
                    if exp.variant_id not in variant_outcomes:
                        variant_outcomes[exp.variant_id] = []
                    variant_outcomes[exp.variant_id].append(out)
                    break
        
        # Calculate stats per variant
        variant_stats = {}
        for variant_id in variant_exposures.keys():
            exposures = variant_exposures[variant_id]
            outcomes = variant_outcomes.get(variant_id, [])
            
            # Calculate metric averages
            metric_values: Dict[str, List[float]] = {}
            for out in outcomes:
                if out.metric_name not in metric_values:
                    metric_values[out.metric_name] = []
                metric_values[out.metric_name].append(out.metric_value)
            
            metric_avgs = {}
            for metric, values in metric_values.items():
                metric_avgs[metric] = sum(values) / len(values) if values else 0.0
            
            variant_stats[variant_id] = {
                "exposures": len(exposures),
                "outcomes": len(outcomes),
                "conversion_rate": len(outcomes) / len(exposures) if exposures else 0,
                "metric_averages": metric_avgs,
            }
        
        # Determine winner (simple - highest conversion rate)
        winner = None
        max_conversion = 0.0
        for variant_id, stats in variant_stats.items():
            if stats["conversion_rate"] > max_conversion:
                max_conversion = stats["conversion_rate"]
                winner = variant_id
        
        # Simplified statistical significance (in production, use proper statistical tests)
        total_exposures = sum(s["exposures"] for s in variant_stats.values())
        total_outcomes = sum(s["outcomes"] for s in variant_stats.values())
        
        # Confidence based on sample size (simplified)
        confidence = min(1.0, total_exposures / 100)  # 100+ exposures = 100% confidence
        significant = total_exposures >= 30 and total_outcomes >= 10
        
        # Metric comparisons
        metric_comparisons = {}
        variant_ids = list(variant_stats.keys())
        if len(variant_ids) >= 2:
            for metric in variant_stats[variant_ids[0]]["metric_averages"].keys():
                values = [variant_stats[vid]["metric_averages"].get(metric, 0) for vid in variant_ids]
                metric_comparisons[metric] = {
                    "values": values,
                    "diff": values[1] - values[0] if len(values) > 1 else 0,
                    "pct_change": ((values[1] - values[0]) / values[0] * 100) if values[0] > 0 else 0,
                }
        
        return ABTestResults(
            test_id=self.test_id,
            completed_at=datetime.utcnow().isoformat(timespec="seconds") + "Z",
            total_exposures=total_exposures,
            total_outcomes=total_outcomes,
            variant_stats=variant_stats,
            winner_variant_id=winner,
            confidence_level=confidence,
            statistical_significance=significant,
            metric_comparisons=metric_comparisons,
        )
    
    def stop(self):
        """Stop the test."""
        self.is_active = False
        self.logger.info("test_stopped", "A/B test stopped")
    
    def save_report(self) -> Path:
        """Save test report to file."""
        report_path = self.log_dir / f"{self.test_id}_report.json"
        
        report_data = {
            "test_id": self.test_id,
            "started_at": self.started_at,
            "allocation": self.allocation.value,
            "variants": [
                {
                    "variant_id": v.variant_id,
                    "name": v.name,
                    "weight": v.weight,
                    "is_control": v.is_control,
                }
                for v in self.variants
            ],
            "results": self.get_results().to_dict(),
            "exposures_count": len(self.exposures),
            "outcomes_count": len(self.outcomes),
        }
        
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, ensure_ascii=False, indent=2)
        
        self.logger.info("report_saved", f"Report saved to {report_path}")
        return report_path


class ABTestManager:
    """Manager for multiple A/B tests."""
    
    def __init__(self, log_dir: Optional[Path] = None):
        self.log_dir = Path(log_dir) if log_dir else Path("logs/ab_tests")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.logger = get_logger("ab_test_manager")
        
        self.tests: Dict[str, ABTestExperiment] = {}
    
    def create_test(
        self,
        test_id: str,
        variants: List[ABTestVariant],
        allocation: TrafficAllocation = TrafficAllocation.EVEN,
    ) -> ABTestExperiment:
        """Create a new A/B test."""
        if test_id in self.tests:
            raise ValueError(f"Test {test_id} already exists")
        
        test = ABTestExperiment(test_id, variants, allocation, self.log_dir)
        self.tests[test_id] = test
        
        self.logger.info("test_created", f"Created A/B test {test_id} with {len(variants)} variants")
        
        return test
    
    def get_test(self, test_id: str) -> Optional[ABTestExperiment]:
        """Get a test by ID."""
        return self.tests.get(test_id)
    
    def list_tests(self, active_only: bool = False) -> List[ABTestExperiment]:
        """List all tests."""
        if active_only:
            return [t for t in self.tests.values() if t.is_active]
        return list(self.tests.values())
    
    def get_assignment(self, test_id: str, user_id: Optional[str] = None) -> Optional[ABTestVariant]:
        """Get variant assignment for a user."""
        test = self.tests.get(test_id)
        if not test:
            return None
        
        variant = test.assign_variant(user_id)
        test.record_exposure(variant, user_id)
        
        return variant
    
    def record_outcome(
        self,
        test_id: str,
        exposure_id: str,
        metric_name: str,
        metric_value: float,
    ) -> bool:
        """Record outcome for a test exposure."""
        test = self.tests.get(test_id)
        if not test:
            return False
        
        # Find exposure
        exposure = None
        for exp in test.exposures:
            if exp.exposure_id == exposure_id:
                exposure = exp
                break
        
        if not exposure:
            return False
        
        test.record_outcome(exposure, metric_name, metric_value)
        return True


# Global manager instance
_global_manager: Optional[ABTestManager] = None


def get_ab_manager(log_dir: Optional[Path] = None) -> ABTestManager:
    """Get or create global A/B test manager."""
    global _global_manager
    if _global_manager is None:
        _global_manager = ABTestManager(log_dir)
    return _global_manager
