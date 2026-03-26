#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prompt comparison and diff tool for analyzing versions."""

import json
import difflib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .logger import get_logger, LogLevel
from .registry import PromptRegistry


@dataclass
class PromptVersion:
    """Represents a prompt version for comparison."""
    artifact_path: str
    optimizer: str
    train_size: int
    dev_size: int
    metric_score: float
    used_model: str
    created_at: str
    prompt_text: str = ""
    reasoning_text: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def from_registry(cls, record: Dict[str, Any]) -> "PromptVersion":
        """Create from registry record."""
        return cls(
            artifact_path=record.get("artifact_path", ""),
            optimizer=record.get("optimizer", ""),
            train_size=record.get("train_size", 0),
            dev_size=record.get("dev_size", 0),
            metric_score=record.get("metric_score", 0.0),
            used_model=record.get("used_model", ""),
            created_at=record.get("created_at", ""),
            metadata=record,
        )
    
    def load_content(self, artifacts_dir: Path) -> bool:
        """Load prompt and reasoning from artifact file."""
        try:
            artifact_path = Path(self.artifact_path)
            if not artifact_path.exists():
                artifact_path = artifacts_dir / artifact_path.name
            
            with open(artifact_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # Extract prompt and reasoning from DSPy compiled format
            if "dspy" in data:
                dspy_data = data["dspy"]
                if "signature" in dspy_data:
                    sig = dspy_data["signature"]
                    self.prompt_text = sig.get("instructions", "")
                    self.reasoning_text = sig.get("rationale", "")
            
            return True
        except Exception as e:
            return False


@dataclass
class DiffResult:
    """Result of text diff operation."""
    added_lines: List[str]
    removed_lines: List[str]
    changed_sections: List[str]
    similarity_ratio: float
    added_chars: int
    removed_chars: int
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "added_lines": self.added_lines,
            "removed_lines": self.removed_lines,
            "changed_sections": self.changed_sections,
            "similarity_ratio": round(self.similarity_ratio, 3),
            "added_chars": self.added_chars,
            "removed_chars": self.removed_chars,
        }


@dataclass
class ComparisonReport:
    """Comparison report between two prompt versions."""
    version_a_path: str
    version_b_path: str
    compared_at: str
    
    # Version A info
    version_a_optimizer: str
    version_a_score: float
    version_a_model: str
    version_a_created: str
    version_a_prompt_len: int
    version_a_reasoning_len: int
    
    # Version B info
    version_b_optimizer: str
    version_b_score: float
    version_b_model: str
    version_b_created: str
    version_b_prompt_len: int
    version_b_reasoning_len: int
    
    # Comparison results
    prompt_diff: DiffResult
    reasoning_diff: DiffResult
    
    # Score comparison
    score_delta: float
    score_improvement: bool
    
    # Summary
    summary: str
    recommendations: List[str]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "compared_at": self.compared_at,
            "version_a": {
                "path": self.version_a_path,
                "optimizer": self.version_a_optimizer,
                "score": self.version_a_score,
                "model": self.version_a_model,
                "created": self.version_a_created,
                "prompt_len": self.version_a_prompt_len,
                "reasoning_len": self.version_a_reasoning_len,
            },
            "version_b": {
                "path": self.version_b_path,
                "optimizer": self.version_b_optimizer,
                "score": self.version_b_score,
                "model": self.version_b_model,
                "created": self.version_b_created,
                "prompt_len": self.version_b_prompt_len,
                "reasoning_len": self.version_b_reasoning_len,
            },
            "prompt_diff": self.prompt_diff.to_dict(),
            "reasoning_diff": self.reasoning_diff.to_dict(),
            "score_delta": round(self.score_delta, 3),
            "score_improvement": self.score_improvement,
            "summary": self.summary,
            "recommendations": self.recommendations,
        }


class PromptComparator:
    """Tool for comparing prompt versions."""
    
    def __init__(self, artifacts_dir: Optional[Path] = None):
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir else Path("artifacts")
        self.logger = get_logger("prompt_comparator")
    
    def load_version(self, artifact_path: str) -> Optional[PromptVersion]:
        """Load a prompt version from artifact."""
        try:
            # Load from registry or directly
            registry = PromptRegistry(str(self.artifacts_dir))
            records = registry.list()
            
            for record in records:
                if record.get("artifact_path") == artifact_path or \
                   Path(record.get("artifact_path", "")).name == Path(artifact_path).name:
                    version = PromptVersion.from_registry(record)
                    version.load_content(self.artifacts_dir)
                    return version
            
            # Try loading directly
            version = PromptVersion(
                artifact_path=artifact_path,
                optimizer="unknown",
                train_size=0,
                dev_size=0,
                metric_score=0.0,
                used_model="unknown",
                created_at="",
            )
            version.load_content(self.artifacts_dir)
            return version
            
        except Exception as e:
            self.logger.error("load_version_failed", f"Failed to load version: {e}")
            return None
    
    def compute_diff(self, text_a: str, text_b: str) -> DiffResult:
        """Compute diff between two texts."""
        lines_a = text_a.splitlines()
        lines_b = text_b.splitlines()
        
        diff = difflib.unified_diff(lines_a, lines_b, lineterm="", n=0)
        diff_lines = list(diff)
        
        added_lines = []
        removed_lines = []
        
        for line in diff_lines:
            if line.startswith('+') and not line.startswith('+++'):
                added_lines.append(line[1:])
            elif line.startswith('-') and not line.startswith('---'):
                removed_lines.append(line[1:])
        
        # Calculate similarity
        similarity = difflib.SequenceMatcher(None, text_a, text_b).ratio()
        
        # Identify changed sections (simplified)
        changed_sections = []
        if added_lines or removed_lines:
            changed_sections.append("content")
        
        return DiffResult(
            added_lines=added_lines[:20],  # Limit for readability
            removed_lines=removed_lines[:20],
            changed_sections=changed_sections,
            similarity_ratio=similarity,
            added_chars=sum(len(l) for l in added_lines),
            removed_chars=sum(len(l) for l in removed_lines),
        )
    
    def compare(
        self,
        version_a_path: str,
        version_b_path: str,
    ) -> Optional[ComparisonReport]:
        """Compare two prompt versions."""
        self.logger.info("compare_start", f"Comparing {version_a_path} vs {version_b_path}")
        
        # Load versions
        version_a = self.load_version(version_a_path)
        version_b = self.load_version(version_b_path)
        
        if not version_a or not version_b:
            self.logger.error("compare_failed", "Failed to load one or both versions")
            return None
        
        # Compute diffs
        prompt_diff = self.compute_diff(version_a.prompt_text, version_b.prompt_text)
        reasoning_diff = self.compute_diff(version_a.reasoning_text, version_b.reasoning_text)
        
        # Score comparison
        score_delta = version_b.metric_score - version_a.metric_score
        score_improvement = score_delta > 0
        
        # Generate summary
        summary_parts = []
        
        if score_improvement:
            summary_parts.append(f"✅ Score improved by {score_delta:.3f} ({version_a.metric_score:.3f} → {version_b.metric_score:.3f})")
        else:
            summary_parts.append(f"❌ Score decreased by {abs(score_delta):.3f} ({version_a.metric_score:.3f} → {version_b.metric_score:.3f})")
        
        if prompt_diff.similarity_ratio < 0.7:
            summary_parts.append(f"📝 Significant prompt changes ({prompt_diff.similarity_ratio:.1%} similar)")
        elif prompt_diff.similarity_ratio > 0.95:
            summary_parts.append(f"📝 Minimal prompt changes ({prompt_diff.similarity_ratio:.1%} similar)")
        
        if version_a.optimizer != version_b.optimizer:
            summary_parts.append(f"🔄 Optimizer changed: {version_a.optimizer} → {version_b.optimizer}")
        
        if version_a.used_model != version_b.used_model:
            summary_parts.append(f"🤖 Model changed: {version_a.used_model} → {version_b.used_model}")
        
        summary = " ".join(summary_parts)
        
        # Generate recommendations
        recommendations = []
        
        if score_improvement and score_delta > 0.1:
            recommendations.append("Consider using version B as the new baseline")
        
        if not score_improvement and score_delta < -0.1:
            recommendations.append("Version A performs better - consider keeping it")
        
        if prompt_diff.added_chars > prompt_diff.removed_chars * 2:
            recommendations.append("Version B is significantly longer - verify complexity is justified")
        
        if prompt_diff.similarity_ratio > 0.99 and not score_improvement:
            recommendations.append("Prompts are nearly identical but scores differ - check training data or random seed")
        
        if not recommendations:
            recommendations.append("Both versions are comparable - choose based on other criteria (cost, latency)")
        
        report = ComparisonReport(
            version_a_path=version_a.artifact_path,
            version_b_path=version_b.artifact_path,
            compared_at=datetime.utcnow().isoformat(timespec="seconds") + "Z",
            version_a_optimizer=version_a.optimizer,
            version_a_score=version_a.metric_score,
            version_a_model=version_a.used_model,
            version_a_created=version_a.created_at,
            version_a_prompt_len=len(version_a.prompt_text),
            version_a_reasoning_len=len(version_a.reasoning_text),
            version_b_optimizer=version_b.optimizer,
            version_b_score=version_b.metric_score,
            version_b_model=version_b.used_model,
            version_b_created=version_b.created_at,
            version_b_prompt_len=len(version_b.prompt_text),
            version_b_reasoning_len=len(version_b.reasoning_text),
            prompt_diff=prompt_diff,
            reasoning_diff=reasoning_diff,
            score_delta=score_delta,
            score_improvement=score_improvement,
            summary=summary,
            recommendations=recommendations,
        )
        
        self.logger.info("compare_complete", summary)
        
        return report
    
    def compare_from_registry(
        self,
        index_a: int = 0,
        index_b: int = 1,
    ) -> Optional[ComparisonReport]:
        """Compare two versions from registry by index."""
        registry = PromptRegistry(str(self.artifacts_dir))
        records = registry.list()
        
        if len(records) < 2:
            self.logger.error("not_enough_versions", "Need at least 2 versions to compare")
            return None
        
        if index_a >= len(records) or index_b >= len(records):
            self.logger.error("invalid_index", f"Index out of range: {index_a}, {index_b}")
            return None
        
        version_a_path = records[index_a].get("artifact_path", "")
        version_b_path = records[index_b].get("artifact_path", "")
        
        return self.compare(version_a_path, version_b_path)
    
    def save_report(self, report: ComparisonReport, filename: Optional[str] = None) -> Path:
        """Save comparison report to file."""
        if filename is None:
            filename = f"comparison_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        
        report_path = self.artifacts_dir / "comparisons" / filename
        report_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
        
        self.logger.info("report_saved", f"Comparison report saved to {report_path}")
        
        return report_path
    
    def print_report(self, report: ComparisonReport):
        """Print comparison report to console."""
        print("\n" + "=" * 72)
        print("Prompt Version Comparison Report")
        print("=" * 72)
        
        print(f"\n📊 Version A: {report.version_a_optimizer}")
        print(f"   Score: {report.version_a_score:.3f} | Model: {report.version_a_model}")
        print(f"   Created: {report.version_a_created}")
        print(f"   Prompt: {report.version_a_prompt_len} chars | Reasoning: {report.version_a_reasoning_len} chars")
        
        print(f"\n📊 Version B: {report.version_b_optimizer}")
        print(f"   Score: {report.version_b_score:.3f} | Model: {report.version_b_model}")
        print(f"   Created: {report.version_b_created}")
        print(f"   Prompt: {report.version_b_prompt_len} chars | Reasoning: {report.version_b_reasoning_len} chars")
        
        print("\n" + "-" * 72)
        print("Comparison Results")
        print("-" * 72)
        
        print(f"\n{report.summary}")
        
        print(f"\n📈 Score Delta: {report.score_delta:+.3f} ({'improvement' if report.score_improvement else 'regression'})")
        
        print(f"\n📝 Prompt Diff:")
        print(f"   Similarity: {report.prompt_diff.similarity_ratio:.1%}")
        print(f"   Added: {report.prompt_diff.added_chars} chars | Removed: {report.prompt_diff.removed_chars} chars")
        
        if report.prompt_diff.added_lines:
            print(f"   Added lines (first 5):")
            for line in report.prompt_diff.added_lines[:5]:
                print(f"     + {line[:60]}...")
        
        print(f"\n💡 Recommendations:")
        for rec in report.recommendations:
            print(f"   - {rec}")
        
        print("\n" + "=" * 72)
