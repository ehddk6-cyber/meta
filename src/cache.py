#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prompt caching system for reducing API costs and improving response times."""

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from functools import lru_cache

from .logger import get_logger, LogLevel


@dataclass
class CacheEntry:
    """Cached prompt entry."""
    key: str
    task_description: str
    domain: str
    prompt: str
    reasoning: str
    score: float
    created_at: str
    expires_at: str
    hit_count: int = 0
    last_accessed: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def is_expired(self) -> bool:
        """Check if cache entry is expired."""
        try:
            expires = datetime.fromisoformat(self.expires_at.replace('Z', '+00:00'))
            return datetime.now(expires.tzinfo) > expires
        except Exception:
            return True
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "key": self.key,
            "task_description": self.task_description,
            "domain": self.domain,
            "prompt": self.prompt,
            "reasoning": self.reasoning,
            "score": self.score,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "hit_count": self.hit_count,
            "last_accessed": self.last_accessed,
            "metadata": self.metadata,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CacheEntry":
        """Create from dictionary."""
        return cls(**data)


class PromptCache:
    """LRU cache for generated prompts with TTL support."""
    
    def __init__(
        self,
        cache_dir: Optional[Path] = None,
        max_size: int = 1000,
        default_ttl_hours: int = 24,
        enable_persistence: bool = True,
    ):
        self.cache_dir = Path(cache_dir) if cache_dir else Path("cache")
        self.max_size = max_size
        self.default_ttl_hours = default_ttl_hours
        self.enable_persistence = enable_persistence
        self.logger = get_logger("prompt_cache")
        
        # In-memory cache
        self._cache: Dict[str, CacheEntry] = {}
        self._access_order: List[str] = []
        
        # Initialize
        if self.enable_persistence:
            self._load_from_disk()
    
    def _generate_key(self, task_description: str, domain: str) -> str:
        """Generate cache key from task and domain."""
        content = f"{task_description}::{domain}"
        return hashlib.sha256(content.encode('utf-8')).hexdigest()[:32]
    
    def get(
        self,
        task_description: str,
        domain: str,
    ) -> Optional[CacheEntry]:
        """Get cached prompt if available and not expired."""
        key = self._generate_key(task_description, domain)
        
        if key not in self._cache:
            self.logger.debug("cache_miss", f"Key={key[:16]}...")
            return None
        
        entry = self._cache[key]
        
        # Check expiration
        if entry.is_expired():
            self.logger.debug("cache_expired", f"Key={key[:16]}...")
            self._remove(key)
            return None
        
        # Update access info
        entry.hit_count += 1
        entry.last_accessed = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        
        # Update access order (move to end for LRU)
        if key in self._access_order:
            self._access_order.remove(key)
        self._access_order.append(key)
        
        self.logger.info(
            "cache_hit",
            f"Key={key[:16]}... (hits={entry.hit_count})",
            details={"domain": domain, "score": entry.score},
        )
        
        return entry
    
    def put(
        self,
        task_description: str,
        domain: str,
        prompt: str,
        reasoning: str,
        score: float,
        ttl_hours: Optional[int] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> CacheEntry:
        """Cache a generated prompt."""
        key = self._generate_key(task_description, domain)
        now = datetime.utcnow()
        ttl = ttl_hours or self.default_ttl_hours
        
        # Check if we need to evict
        if len(self._cache) >= self.max_size:
            self._evict_lru()
        
        # Create entry
        entry = CacheEntry(
            key=key,
            task_description=task_description,
            domain=domain,
            prompt=prompt,
            reasoning=reasoning,
            score=score,
            created_at=now.isoformat(timespec="seconds") + "Z",
            expires_at=(now + timedelta(hours=ttl)).isoformat(timespec="seconds") + "Z",
            hit_count=1,
            last_accessed=now.isoformat(timespec="seconds") + "Z",
            metadata=metadata or {},
        )
        
        self._cache[key] = entry
        self._access_order.append(key)
        
        self.logger.info(
            "cache_put",
            f"Cached prompt for domain={domain}",
            details={"key": key[:16], "ttl_hours": ttl, "score": score},
        )
        
        # Persist to disk
        if self.enable_persistence:
            self._save_to_disk()
        
        return entry
    
    def _remove(self, key: str) -> None:
        """Remove entry from cache."""
        if key in self._cache:
            del self._cache[key]
        if key in self._access_order:
            self._access_order.remove(key)
    
    def _evict_lru(self) -> None:
        """Evict least recently used entry."""
        if not self._access_order:
            return
        
        # Remove oldest accessed
        oldest_key = self._access_order[0]
        self._remove(oldest_key)
        
        self.logger.debug("cache_evict", f"Evicted LRU entry: {oldest_key[:16]}...")
    
    def clear(self) -> int:
        """Clear all cached entries."""
        count = len(self._cache)
        self._cache.clear()
        self._access_order.clear()
        
        if self.enable_persistence:
            cache_file = self.cache_dir / "prompt_cache.json"
            if cache_file.exists():
                cache_file.unlink()
        
        self.logger.info("cache_clear", f"Cleared {count} entries")
        return count
    
    def stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total_entries = len(self._cache)
        total_hits = sum(e.hit_count for e in self._cache.values())
        expired_count = sum(1 for e in self._cache.values() if e.is_expired())
        
        return {
            "total_entries": total_entries,
            "max_size": self.max_size,
            "total_hits": total_hits,
            "expired_count": expired_count,
            "hit_rate": total_hits / (total_hits + total_entries) if (total_hits + total_entries) > 0 else 0,
            "disk_persistence": self.enable_persistence,
        }
    
    def _load_from_disk(self) -> None:
        """Load cache from disk."""
        cache_file = self.cache_dir / "prompt_cache.json"
        
        if not cache_file.exists():
            return
        
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            for entry_data in data.get("entries", []):
                entry = CacheEntry.from_dict(entry_data)
                if not entry.is_expired():
                    self._cache[entry.key] = entry
                    self._access_order.append(entry.key)
            
            self.logger.info("cache_load", f"Loaded {len(self._cache)} entries from disk")
        except Exception as e:
            self.logger.warning("cache_load_failed", f"Failed to load cache: {e}")
    
    def _save_to_disk(self) -> None:
        """Save cache to disk."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = self.cache_dir / "prompt_cache.json"
        
        try:
            data = {
                "version": 1,
                "updated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
                "entries": [e.to_dict() for e in self._cache.values()],
            }
            
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.logger.error("cache_save_failed", f"Failed to save cache: {e}")


# Global cache instance
_global_cache: Optional[PromptCache] = None


def get_prompt_cache(
    cache_dir: Optional[Path] = None,
    max_size: int = 1000,
    default_ttl_hours: int = 24,
) -> PromptCache:
    """Get or create global prompt cache instance."""
    global _global_cache
    if _global_cache is None:
        _global_cache = PromptCache(
            cache_dir=cache_dir,
            max_size=max_size,
            default_ttl_hours=default_ttl_hours,
        )
    return _global_cache


def cache_prompt(
    task_description: str,
    domain: str,
    prompt: str,
    reasoning: str,
    score: float,
    cache: Optional[PromptCache] = None,
) -> CacheEntry:
    """Convenience function to cache a prompt."""
    if cache is None:
        cache = get_prompt_cache()
    return cache.put(task_description, domain, prompt, reasoning, score)


def get_cached_prompt(
    task_description: str,
    domain: str,
    cache: Optional[PromptCache] = None,
) -> Optional[CacheEntry]:
    """Convenience function to get cached prompt."""
    if cache is None:
        cache = get_prompt_cache()
    return cache.get(task_description, domain)
