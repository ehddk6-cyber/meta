import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from golden_examples import get_train_dev_split
from meta_prompt_factory import ArtifactRecord, PromptRegistry


class TestDatasetAndRegistry(unittest.TestCase):
    def test_train_dev_split_respects_limit(self):
        trainset, devset = get_train_dev_split(limit=32, dev_ratio=0.25, seed=123)
        self.assertEqual(len(trainset) + len(devset), 32)
        self.assertGreater(len(trainset), 0)
        self.assertGreater(len(devset), 0)

    def test_registry_persists_rows(self):
        with tempfile.TemporaryDirectory() as td:
            reg = PromptRegistry(td)
            reg.add(
                ArtifactRecord(
                    artifact_path="/tmp/a.json",
                    optimizer="mipro",
                    train_size=20,
                    dev_size=12,
                    metric_score=0.88,
                    used_model="ollama_chat/qwen3.5-9b",
                    created_at_utc="2026-03-01T00:00:00Z",
                )
            )
            registry_path = os.path.join(td, "registry.json")
            self.assertTrue(os.path.exists(registry_path))
            with open(registry_path, "r", encoding="utf-8") as f:
                rows = json.load(f)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["optimizer"], "mipro")


if __name__ == "__main__":
    unittest.main()
