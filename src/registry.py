#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Artifact registry for compiled DSPy programs."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ArtifactRecord:
    artifact_path: str
    optimizer: str
    train_size: int
    dev_size: int
    metric_score: Optional[float]
    used_model: str
    created_at_utc: str
    # Metadata for annotation
    tags: Optional[List[str]] = None
    category: Optional[str] = None
    author: Optional[str] = None
    description: Optional[str] = None
    version: Optional[str] = "1.0.0"
    parent_version: Optional[str] = None
    custom_metadata: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary with all metadata."""
        return {
            "artifact_path": self.artifact_path,
            "optimizer": self.optimizer,
            "train_size": self.train_size,
            "dev_size": self.dev_size,
            "metric_score": self.metric_score,
            "used_model": self.used_model,
            "created_at_utc": self.created_at_utc,
            "tags": self.tags or [],
            "category": self.category,
            "author": self.author,
            "description": self.description,
            "version": self.version,
            "parent_version": self.parent_version,
            "custom_metadata": self.custom_metadata or {},
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ArtifactRecord":
        """Create from dictionary."""
        return cls(
            artifact_path=data.get("artifact_path", ""),
            optimizer=data.get("optimizer", ""),
            train_size=data.get("train_size", 0),
            dev_size=data.get("dev_size", 0),
            metric_score=data.get("metric_score"),
            used_model=data.get("used_model", ""),
            created_at_utc=data.get("created_at_utc", ""),
            tags=data.get("tags"),
            category=data.get("category"),
            author=data.get("author"),
            description=data.get("description"),
            version=data.get("version", "1.0.0"),
            parent_version=data.get("parent_version"),
            custom_metadata=data.get("custom_metadata"),
        )


class PromptRegistry:
    """Simple JSON registry for compiled artifacts."""

    def __init__(self, artifacts_dir: str):
        self.artifacts_dir = Path(artifacts_dir)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.registry_path = self.artifacts_dir / "registry.json"

    def _read(self) -> List[Dict[str, Any]]:
        if not self.registry_path.exists():
            return []
        try:
            with open(self.registry_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def add(self, record: ArtifactRecord) -> None:
        rows = self._read()
        rows.append(record.to_dict())
        with open(self.registry_path, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
    
    def list(self, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """List registry entries with optional filtering."""
        rows = self._read()
        
        if not filters:
            return rows
        
        # Apply filters
        filtered = []
        for row in rows:
            match = True
            for key, value in filters.items():
                if key == "tags" and isinstance(value, list):
                    # Match any tag
                    row_tags = row.get("tags", [])
                    if not any(t in row_tags for t in value):
                        match = False
                elif key == "category" and row.get("category") != value:
                    match = False
                elif key == "author" and row.get("author") != value:
                    match = False
                elif key == "min_score" and (row.get("metric_score") or 0) < value:
                    match = False
                elif key == "optimizer" and row.get("optimizer") != value:
                    match = False
            
            if match:
                filtered.append(row)
        
        return filtered
    
    def update_metadata(
        self,
        artifact_path: str,
        tags: Optional[List[str]] = None,
        category: Optional[str] = None,
        author: Optional[str] = None,
        description: Optional[str] = None,
        custom_metadata: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Update metadata for an existing artifact."""
        rows = self._read()
        
        for i, row in enumerate(rows):
            if row.get("artifact_path") == artifact_path or \
               Path(row.get("artifact_path", "")).name == Path(artifact_path).name:
                
                if tags is not None:
                    rows[i]["tags"] = tags
                if category is not None:
                    rows[i]["category"] = category
                if author is not None:
                    rows[i]["author"] = author
                if description is not None:
                    rows[i]["description"] = description
                if custom_metadata is not None:
                    rows[i]["custom_metadata"] = {
                        **(rows[i].get("custom_metadata") or {}),
                        **custom_metadata,
                    }
                
                with open(self.registry_path, "w", encoding="utf-8") as f:
                    json.dump(rows, f, ensure_ascii=False, indent=2)
                
                return True
        
        return False
    
    def get_version_chain(self, artifact_path: str) -> List[Dict[str, Any]]:
        """Get version chain for an artifact (parent-child relationships)."""
        rows = self._read()
        chain = []
        
        # Find the artifact
        target = None
        for row in rows:
            if row.get("artifact_path") == artifact_path or \
               Path(row.get("artifact_path", "")).name == Path(artifact_path).name:
                target = row
                break
        
        if not target:
            return chain
        
        # Build chain backwards (parents)
        current = target
        while current:
            chain.insert(0, current)
            parent_version = current.get("parent_version")
            if not parent_version:
                break
            
            # Find parent
            found = False
            for row in rows:
                if row.get("version") == parent_version:
                    current = row
                    found = True
                    break
            if not found:
                break
        
        return chain
    
    def search(self, query: str) -> List[Dict[str, Any]]:
        """Search registry by description, tags, or category."""
        rows = self._read()
        query_lower = query.lower()
        
        results = []
        for row in rows:
            # Search in description
            if query_lower in (row.get("description") or "").lower():
                results.append(row)
                continue
            
            # Search in tags
            if any(query_lower in tag.lower() for tag in (row.get("tags") or [])):
                results.append(row)
                continue
            
            # Search in category
            if query_lower in (row.get("category") or "").lower():
                results.append(row)
                continue
            
            # Search in author
            if query_lower in (row.get("author") or "").lower():
                results.append(row)
                continue
        
        return results

    def best_score(self) -> Optional[float]:
        """Return the highest metric_score from registry, or None."""
        rows = self._read()
        scores = [r.get("metric_score") for r in rows if r.get("metric_score") is not None]
        return max(scores) if scores else None
