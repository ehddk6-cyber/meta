#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test suite for prompt caching system."""

import os
import sys
import unittest
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.cache import (
    CacheEntry,
    PromptCache,
    get_prompt_cache,
    cache_prompt,
    get_cached_prompt,
)


class TestCacheEntry(unittest.TestCase):
    """Test CacheEntry dataclass."""

    def test_cache_entry_creation(self):
        """Test creating CacheEntry instance."""
        from datetime import datetime, timedelta
        
        now = datetime.utcnow()
        entry = CacheEntry(
            key="test_key_123",
            task_description="Test task",
            domain="test_domain",
            prompt="Test prompt",
            reasoning="Test reasoning",
            score=0.85,
            created_at=now.isoformat() + "Z",
            expires_at=(now + timedelta(hours=24)).isoformat() + "Z",
        )
        
        self.assertEqual(entry.key, "test_key_123")
        self.assertEqual(entry.score, 0.85)
        self.assertEqual(entry.hit_count, 0)

    def test_cache_entry_is_expired(self):
        """Test expiration check."""
        from datetime import datetime, timedelta
        
        now = datetime.utcnow()
        
        # Not expired
        entry = CacheEntry(
            key="test",
            task_description="Test",
            domain="test",
            prompt="Test",
            reasoning="Test",
            score=0.5,
            created_at=now.isoformat() + "Z",
            expires_at=(now + timedelta(hours=24)).isoformat() + "Z",
        )
        self.assertFalse(entry.is_expired())
        
        # Expired
        entry.expires_at = (now - timedelta(hours=1)).isoformat() + "Z"
        self.assertTrue(entry.is_expired())

    def test_cache_entry_to_dict(self):
        """Test conversion to dictionary."""
        from datetime import datetime, timedelta
        
        now = datetime.utcnow()
        entry = CacheEntry(
            key="test_key",
            task_description="Test task",
            domain="test",
            prompt="Test prompt",
            reasoning="Test reasoning",
            score=0.75,
            created_at=now.isoformat() + "Z",
            expires_at=(now + timedelta(hours=12)).isoformat() + "Z",
            hit_count=5,
            metadata={"source": "test"},
        )
        
        d = entry.to_dict()
        
        self.assertEqual(d["key"], "test_key")
        self.assertEqual(d["score"], 0.75)
        self.assertEqual(d["hit_count"], 5)
        self.assertEqual(d["metadata"]["source"], "test")

    def test_cache_entry_from_dict(self):
        """Test creation from dictionary."""
        data = {
            "key": "restored_key",
            "task_description": "Restored task",
            "domain": "restored",
            "prompt": "Restored prompt",
            "reasoning": "Restored reasoning",
            "score": 0.90,
            "created_at": "2026-03-17T12:00:00Z",
            "expires_at": "2026-03-18T12:00:00Z",
            "hit_count": 10,
            "last_accessed": "2026-03-17T14:00:00Z",
            "metadata": {"restored": True},
        }
        
        entry = CacheEntry.from_dict(data)
        
        self.assertEqual(entry.key, "restored_key")
        self.assertEqual(entry.score, 0.90)
        self.assertEqual(entry.hit_count, 10)
        self.assertTrue(entry.metadata["restored"])


class TestPromptCache(unittest.TestCase):
    """Test PromptCache class."""

    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.mkdtemp()
        self.cache = PromptCache(
            cache_dir=Path(self.temp_dir),
            max_size=10,
            default_ttl_hours=24,
            enable_persistence=True,
        )

    def tearDown(self):
        """Clean up temp files."""
        shutil.rmtree(self.temp_dir, ignore_errors=True)
        # Clear global cache for clean state
        from src import cache
        cache._global_cache = None

    def test_cache_put_and_get(self):
        """Test putting and getting from cache."""
        # Put
        entry = self.cache.put(
            task_description="Test task",
            domain="test_domain",
            prompt="Test prompt",
            reasoning="Test reasoning",
            score=0.85,
        )
        
        self.assertIsNotNone(entry)
        self.assertEqual(entry.score, 0.85)
        
        # Get
        retrieved = self.cache.get("Test task", "test_domain")
        
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.prompt, "Test prompt")
        self.assertEqual(retrieved.hit_count, 2)  # put + get

    def test_cache_miss(self):
        """Test cache miss for non-existent key."""
        result = self.cache.get("Non-existent", "domain")
        self.assertIsNone(result)

    def test_cache_key_generation(self):
        """Test that same input generates same key."""
        key1 = self.cache._generate_key("Task", "domain")
        key2 = self.cache._generate_key("Task", "domain")
        key3 = self.cache._generate_key("Different task", "domain")
        
        self.assertEqual(key1, key2)
        self.assertNotEqual(key1, key3)

    def test_cache_lru_eviction(self):
        """Test LRU eviction when cache is full."""
        # Fill cache
        for i in range(10):
            self.cache.put(f"Task {i}", "domain", f"Prompt {i}", "Reasoning", 0.5)
        
        self.assertEqual(len(self.cache._cache), 10)
        
        # Add one more (should evict oldest)
        self.cache.put("Task 10", "domain", "Prompt 10", "Reasoning", 0.5)
        
        # First entry should be evicted
        result = self.cache.get("Task 0", "domain")
        self.assertIsNone(result)
        
        # Last entry should exist
        result = self.cache.get("Task 10", "domain")
        self.assertIsNotNone(result)

    def test_cache_clear(self):
        """Test clearing cache."""
        # Add entries
        for i in range(5):
            self.cache.put(f"Task {i}", "domain", f"Prompt {i}", "Reasoning", 0.5)
        
        # Clear
        count = self.cache.clear()
        
        self.assertEqual(count, 5)
        self.assertEqual(len(self.cache._cache), 0)

    def test_cache_stats(self):
        """Test cache statistics."""
        # Add entries with varying hits
        self.cache.put("Task 1", "domain", "Prompt 1", "Reasoning", 0.8)
        self.cache.put("Task 2", "domain", "Prompt 2", "Reasoning", 0.9)
        
        # Access first entry multiple times
        self.cache.get("Task 1", "domain")
        self.cache.get("Task 1", "domain")
        
        stats = self.cache.stats()
        
        self.assertEqual(stats["total_entries"], 2)
        self.assertEqual(stats["max_size"], 10)
        self.assertGreaterEqual(stats["total_hits"], 3)

    def test_cache_persistence(self):
        """Test saving and loading cache from disk."""
        # Add entry
        self.cache.put("Persistent task", "domain", "Persistent prompt", "Reasoning", 0.75)
        
        # Create new cache instance with same directory
        new_cache = PromptCache(
            cache_dir=Path(self.temp_dir),
            max_size=10,
            enable_persistence=True,
        )
        
        # Should load from disk
        result = new_cache.get("Persistent task", "domain")
        
        self.assertIsNotNone(result)
        self.assertEqual(result.prompt, "Persistent prompt")

    def test_cache_ttl(self):
        """Test TTL expiration."""
        # Add with short TTL
        entry = self.cache.put(
            "Expiring task",
            "domain",
            "Prompt",
            "Reasoning",
            0.5,
            ttl_hours=0,  # Expires immediately
        )
        
        # Should be expired
        self.assertTrue(entry.is_expired())
        
        # Try to get (should return None due to expiration)
        result = self.cache.get("Expiring task", "domain")
        self.assertIsNone(result)


class TestGlobalCacheFunctions(unittest.TestCase):
    """Test global cache convenience functions."""

    def setUp(self):
        """Clear global cache."""
        from src import cache
        cache._global_cache = None

    def tearDown(self):
        """Clear global cache."""
        from src import cache
        cache._global_cache = None

    def test_get_prompt_cache_singleton(self):
        """Test get_prompt_cache returns singleton."""
        cache1 = get_prompt_cache()
        cache2 = get_prompt_cache()
        
        self.assertIs(cache1, cache2)

    def test_cache_prompt_convenience(self):
        """Test cache_prompt convenience function."""
        entry = cache_prompt(
            task_description="Convenience task",
            domain="convenience",
            prompt="Convenience prompt",
            reasoning="Convenience reasoning",
            score=0.77,
        )
        
        self.assertEqual(entry.prompt, "Convenience prompt")
        self.assertEqual(entry.score, 0.77)

    def test_get_cached_prompt_convenience(self):
        """Test get_cached_prompt convenience function."""
        # Cache first
        cache_prompt("Lookup task", "lookup", "Lookup prompt", "Reasoning", 0.66)
        
        # Get
        result = get_cached_prompt("Lookup task", "lookup")
        
        self.assertIsNotNone(result)
        self.assertEqual(result.prompt, "Lookup prompt")


if __name__ == "__main__":
    unittest.main()
