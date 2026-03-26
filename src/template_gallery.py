#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prompt template gallery for pre-compiled, ready-to-use prompts."""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from enum import Enum

from .logger import get_logger, LogLevel


class TemplateCategory(Enum):
    """Pre-defined template categories."""
    CONTENT_CREATION = "content_creation"
    CODE_GENERATION = "code_generation"
    DATA_ANALYSIS = "data_analysis"
    CUSTOMER_SUPPORT = "customer_support"
    EDUCATION = "education"
    HEALTHCARE = "healthcare"
    LEGAL = "legal"
    MARKETING = "marketing"
    RESEARCH = "research"
    SALES = "sales"
    GENERAL = "general"


@dataclass
class TemplateExample:
    """Example input/output for a template."""
    input_description: str
    expected_output: str
    notes: str = ""


@dataclass
class PromptTemplate:
    """Pre-compiled prompt template."""
    template_id: str
    name: str
    description: str
    category: str
    task_description: str
    domain: str
    
    # Compiled prompt
    system_prompt: str
    reasoning: str
    
    # Metadata
    version: str = "1.0.0"
    author: str = "PromptBench"
    created_at: str = ""
    updated_at: str = ""
    
    # Quality metrics
    quality_score: float = 0.0
    usage_count: int = 0
    success_rate: float = 0.0
    
    # Tags and search
    tags: List[str] = field(default_factory=list)
    
    # Examples
    examples: List[TemplateExample] = field(default_factory=list)
    
    # Usage guidelines
    best_for: str = ""
    limitations: str = ""
    recommended_params: Dict[str, Any] = field(default_factory=dict)
    
    # Compilation info
    optimizer_used: str = ""
    training_examples: int = 0
    model_used: str = ""
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        if not self.updated_at:
            self.updated_at = self.created_at
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "template_id": self.template_id,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "task_description": self.task_description,
            "domain": self.domain,
            "system_prompt": self.system_prompt,
            "reasoning": self.reasoning,
            "version": self.version,
            "author": self.author,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "quality_score": round(self.quality_score, 3),
            "usage_count": self.usage_count,
            "success_rate": round(self.success_rate, 2),
            "tags": self.tags,
            "examples": [
                {
                    "input_description": e.input_description,
                    "expected_output": e.expected_output,
                    "notes": e.notes,
                }
                for e in self.examples
            ],
            "best_for": self.best_for,
            "limitations": self.limitations,
            "recommended_params": self.recommended_params,
            "optimizer_used": self.optimizer_used,
            "training_examples": self.training_examples,
            "model_used": self.model_used,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PromptTemplate":
        """Create from dictionary."""
        examples = [
            TemplateExample(
                input_description=e["input_description"],
                expected_output=e["expected_output"],
                notes=e.get("notes", ""),
            )
            for e in data.get("examples", [])
        ]
        
        return cls(
            template_id=data.get("template_id", ""),
            name=data.get("name", ""),
            description=data.get("description", ""),
            category=data.get("category", "general"),
            task_description=data.get("task_description", ""),
            domain=data.get("domain", "general"),
            system_prompt=data.get("system_prompt", ""),
            reasoning=data.get("reasoning", ""),
            version=data.get("version", "1.0.0"),
            author=data.get("author", "PromptBench"),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
            quality_score=data.get("quality_score", 0.0),
            usage_count=data.get("usage_count", 0),
            success_rate=data.get("success_rate", 0.0),
            tags=data.get("tags", []),
            examples=examples,
            best_for=data.get("best_for", ""),
            limitations=data.get("limitations", ""),
            recommended_params=data.get("recommended_params", {}),
            optimizer_used=data.get("optimizer_used", ""),
            training_examples=data.get("training_examples", 0),
            model_used=data.get("model_used", ""),
        )


class TemplateGallery:
    """Gallery of pre-compiled prompt templates."""
    
    def __init__(self, templates_dir: Optional[Path] = None):
        self.templates_dir = Path(templates_dir) if templates_dir else Path("templates")
        self.templates_dir.mkdir(parents=True, exist_ok=True)
        self.logger = get_logger("template_gallery")
        
        self.templates: Dict[str, PromptTemplate] = {}
        
        # Load existing templates
        self._load_all()
    
    def _load_all(self):
        """Load all templates from disk."""
        template_files = list(self.templates_dir.glob("*.json"))
        
        for file_path in template_files:
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                template = PromptTemplate.from_dict(data)
                self.templates[template.template_id] = template
                
            except Exception as e:
                self.logger.warning("template_load_failed", f"Failed to load {file_path}: {e}")
        
        self.logger.info("templates_loaded", f"Loaded {len(self.templates)} templates")
    
    def add(self, template: PromptTemplate) -> bool:
        """Add a template to the gallery."""
        if template.template_id in self.templates:
            self.logger.warning("template_exists", f"Template {template.template_id} already exists")
            return False
        
        self.templates[template.template_id] = template
        self._save_template(template)
        
        self.logger.info("template_added", f"Added template: {template.name}")
        return True
    
    def get(self, template_id: str) -> Optional[PromptTemplate]:
        """Get a template by ID."""
        return self.templates.get(template_id)
    
    def list(
        self,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        min_quality: Optional[float] = None,
    ) -> List[PromptTemplate]:
        """List templates with optional filtering."""
        results = list(self.templates.values())
        
        if category:
            results = [t for t in results if t.category == category]
        
        if tags:
            results = [t for t in results if any(tag in t.tags for tag in tags)]
        
        if min_quality is not None:
            results = [t for t in results if t.quality_score >= min_quality]
        
        # Sort by quality score descending
        results.sort(key=lambda t: t.quality_score, reverse=True)
        
        return results
    
    def search(self, query: str) -> List[PromptTemplate]:
        """Search templates by name, description, or tags."""
        query_lower = query.lower()
        results = []
        
        for template in self.templates.values():
            # Search in name
            if query_lower in template.name.lower():
                results.append(template)
                continue
            
            # Search in description
            if query_lower in template.description.lower():
                results.append(template)
                continue
            
            # Search in task description
            if query_lower in template.task_description.lower():
                results.append(template)
                continue
            
            # Search in tags
            if any(query_lower in tag.lower() for tag in template.tags):
                results.append(template)
                continue
            
            # Search in best_for
            if query_lower in template.best_for.lower():
                results.append(template)
                continue
        
        return results
    
    def get_by_category(self, category: str) -> List[PromptTemplate]:
        """Get all templates in a category."""
        return [t for t in self.templates.values() if t.category == category]
    
    def record_usage(self, template_id: str, success: bool = True):
        """Record template usage for statistics."""
        template = self.templates.get(template_id)
        if not template:
            return
        
        template.usage_count += 1
        
        # Update success rate (simple moving average)
        if success:
            # Incremental update
            template.success_rate = (
                (template.success_rate * (template.usage_count - 1) + 1.0) /
                template.usage_count
            )
        else:
            template.success_rate = (
                (template.success_rate * (template.usage_count - 1)) /
                template.usage_count
            )
        
        template.updated_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        self._save_template(template)
    
    def _save_template(self, template: PromptTemplate):
        """Save template to disk."""
        file_path = self.templates_dir / f"{template.template_id}.json"
        
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(template.to_dict(), f, ensure_ascii=False, indent=2)
    
    def get_featured(self, limit: int = 5) -> List[PromptTemplate]:
        """Get featured templates (high quality, popular)."""
        # Score = quality * 0.6 + usage_normalized * 0.4
        max_usage = max((t.usage_count for t in self.templates.values()), default=1)
        
        scored = []
        for template in self.templates.values():
            usage_normalized = template.usage_count / max_usage if max_usage > 0 else 0
            score = template.quality_score * 0.6 + usage_normalized * 0.4
            scored.append((score, template))
        
        scored.sort(key=lambda x: x[0], reverse=True)
        
        return [t for _, t in scored[:limit]]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get gallery statistics."""
        if not self.templates:
            return {"total_templates": 0}
        
        by_category: Dict[str, int] = {}
        total_usage = 0
        avg_quality = 0.0
        
        for template in self.templates.values():
            by_category[template.category] = by_category.get(template.category, 0) + 1
            total_usage += template.usage_count
            avg_quality += template.quality_score
        
        avg_quality /= len(self.templates)
        
        return {
            "total_templates": len(self.templates),
            "by_category": by_category,
            "total_usage": total_usage,
            "average_quality": round(avg_quality, 3),
            "most_popular": max(self.templates.values(), key=lambda t: t.usage_count).name if self.templates else None,
            "highest_quality": max(self.templates.values(), key=lambda t: t.quality_score).name if self.templates else None,
        }


# Pre-built templates
DEFAULT_TEMPLATES = [
    {
        "template_id": "content_youtube_script",
        "name": "YouTube Script Generator",
        "description": "Generate engaging YouTube video scripts with hooks, main content, and CTAs",
        "category": "content_creation",
        "task_description": "유튜브 영상 스크립트 자동 생성. 시청자 유지율 극대화",
        "domain": "content_creation",
        "best_for": "YouTube 크리에이터, 마케팅 팀, 교육 콘텐츠 제작",
        "tags": ["youtube", "video", "script", "engagement", "content"],
    },
    {
        "template_id": "code_review_security",
        "name": "Security Code Reviewer",
        "description": "Review code for security vulnerabilities and suggest fixes",
        "category": "code_generation",
        "task_description": "보안 코드 리뷰 및 취약점 패치 제안",
        "domain": "software_security",
        "best_for": "보안 팀, 코드 리뷰, 취약점 진단",
        "tags": ["security", "code-review", "vulnerability", "patch"],
    },
    {
        "template_id": "customer_email_response",
        "name": "Customer Email Responder",
        "description": "Generate professional customer support email responses",
        "category": "customer_support",
        "task_description": "고객 지원 이메일 자동 응답 생성",
        "domain": "customer_service",
        "best_for": "고객 지원 팀, 이메일 응답 자동화",
        "tags": ["email", "customer-support", "response", "professional"],
    },
    {
        "template_id": "data_analysis_insights",
        "name": "Data Analysis Insights",
        "description": "Analyze data and generate actionable business insights",
        "category": "data_analysis",
        "task_description": "데이터 분석 및 비즈니스 인사이트 도출",
        "domain": "analytics",
        "best_for": "데이터 분석가, 비즈니스 인텔리전스",
        "tags": ["data", "analysis", "insights", "business"],
    },
    {
        "template_id": "lesson_plan_creator",
        "name": "Lesson Plan Creator",
        "description": "Create structured lesson plans with objectives and assessments",
        "category": "education",
        "task_description": "수업 목표와 평가가 포함된 수업 계획서 생성",
        "domain": "education",
        "best_for": "교사, 교육 디자이너, 온라인 강의 제작",
        "tags": ["education", "lesson-plan", "teaching", "curriculum"],
    },
]


def initialize_default_templates(gallery: TemplateGallery):
    """Initialize gallery with default templates."""
    for template_data in DEFAULT_TEMPLATES:
        if not gallery.get(template_data["template_id"]):
            template = PromptTemplate(
                template_id=template_data["template_id"],
                name=template_data["name"],
                description=template_data["description"],
                category=template_data["category"],
                task_description=template_data["task_description"],
                domain=template_data["domain"],
                system_prompt=f"[Pre-compiled system prompt for {template_data['name']}]",
                reasoning=f"[Pre-compiled reasoning for {template_data['name']}]",
                author="PromptBench",
                tags=template_data.get("tags", []),
                best_for=template_data.get("best_for", ""),
                quality_score=0.85,  # Default quality for templates
            )
            gallery.add(template)


# Global gallery instance
_global_gallery: Optional[TemplateGallery] = None


def get_template_gallery(templates_dir: Optional[Path] = None) -> TemplateGallery:
    """Get or create global template gallery."""
    global _global_gallery
    if _global_gallery is None:
        _global_gallery = TemplateGallery(templates_dir)
        # Initialize default templates if empty
        if len(_global_gallery.templates) == 0:
            initialize_default_templates(_global_gallery)
    return _global_gallery
