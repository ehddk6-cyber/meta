import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


class TestMetaPromptEngineImport(unittest.TestCase):
    def test_import_engine(self):
        from meta_prompt_engine import MetaPromptEngine, EngineConfig

        cfg = EngineConfig()
        self.assertTrue(cfg.model)
        self.assertEqual(MetaPromptEngine.__name__, "MetaPromptEngine")


if __name__ == "__main__":
    unittest.main()
