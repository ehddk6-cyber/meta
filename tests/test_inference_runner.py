import unittest
from types import SimpleNamespace
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from inference_runner import InferenceConfig, run_inference


def _cfg():
    return InferenceConfig(
        compiled_path="/tmp/fake.json",
        primary_model="primary",
        fallback_model="fallback",
        api_base="http://localhost:11434",
        api_key="",
        temperature=0.0,
        timeout=30,
        max_tokens=100,
        min_prompt_len=20,
        min_reasoning_len=10,
        quality_strict=False,
        enable_portfolio=True,
        max_portfolio_variants=4,
        enable_adversarial_self_test=True,
        dump_ir_path="",
        output_mode="STRUCTURED_4BLOCK",
    )


class TestInferenceRunner(unittest.TestCase):
    def test_primary_success_no_fallback(self):
        cfg = _cfg()

        def loader(_cfg, model):
            self.assertEqual(model, "primary")

            def prog(**_kwargs):
                return SimpleNamespace(
                    optimized_system_prompt="Role: coach\nObjective: improve essay\nOutput: handoff format",
                    reasoning="this reasoning has enough length to pass the configured minimum",
                )

            return prog

        result = run_inference("task", "domain", cfg, loader)
        self.assertEqual(result.used_model, "primary")
        self.assertFalse(result.fell_back)
        self.assertEqual(result.reason, "primary_ok")
        self.assertIn(result.selected_variant, ["V1_MINIMAL", "V2_ROBUST", "V3_SCHEMA_STRICT", "V4_MODEL_FIT_LEAN"])
        self.assertIsInstance(result.prompt_ir, dict)

    def test_fallback_on_primary_exception(self):
        cfg = _cfg()

        def loader(_cfg, model):
            if model == "primary":
                raise TimeoutError("timeout")

            def prog(**_kwargs):
                return SimpleNamespace(
                    optimized_system_prompt="y" * 35,
                    reasoning="fallback ok",
                )

            return prog

        result = run_inference("task", "domain", cfg, loader)
        self.assertEqual(result.used_model, "fallback")
        self.assertTrue(result.fell_back)
        self.assertIn("primary_exception:TimeoutError", result.reason)

    def test_fallback_on_short_primary_output(self):
        cfg = _cfg()

        def loader(_cfg, model):
            if model == "primary":
                def prog(**_kwargs):
                    return SimpleNamespace(
                        optimized_system_prompt="short",
                        reasoning="bad",
                    )

                return prog

            def prog(**_kwargs):
                return SimpleNamespace(
                    optimized_system_prompt="z" * 30,
                    reasoning="good",
                )

            return prog

        result = run_inference("task", "domain", cfg, loader)
        self.assertEqual(result.used_model, "fallback")
        self.assertTrue(result.fell_back)
        self.assertIn("short_prompt", result.reason)

    def test_raises_when_both_models_fail(self):
        cfg = _cfg()

        def loader(_cfg, model):
            if model == "primary":
                raise TimeoutError("timeout")

            def prog(**_kwargs):
                return SimpleNamespace(
                    optimized_system_prompt="tiny",
                    reasoning="bad",
                )

            return prog

        with self.assertRaises(RuntimeError) as ctx:
            run_inference("task", "domain", cfg, loader)
        self.assertIn("both_models_failed", str(ctx.exception))

    def test_fallback_on_unresolved_placeholders(self):
        cfg = _cfg()

        def loader(_cfg, model):
            if model == "primary":
                def prog(**_kwargs):
                    return SimpleNamespace(
                        optimized_system_prompt="헤드라인: {headlines} CTA: {cta}",
                        reasoning="ok reasoning",
                    )

                return prog

            def prog(**_kwargs):
                return SimpleNamespace(
                    optimized_system_prompt="Role: writer\nObjective: generate copy\nOutput: 3 headlines, 2 CTAs",
                    reasoning="fallback reasoning is enough",
                )

            return prog

        result = run_inference("task", "domain", cfg, loader)
        self.assertTrue(result.fell_back)
        self.assertEqual(result.used_model, "fallback")
        self.assertIn("unresolved_placeholders", result.reason)

    def test_strict_mode_rejects_soft_fallback(self):
        cfg = _cfg()
        cfg.quality_strict = True

        def loader(_cfg, model):
            if model == "primary":
                def prog(**_kwargs):
                    return SimpleNamespace(
                        optimized_system_prompt="x" * 40,
                        reasoning="short",
                    )

                return prog

            def prog(**_kwargs):
                return SimpleNamespace(
                    optimized_system_prompt="y" * 50,
                    reasoning="tiny",
                )

            return prog

        with self.assertRaises(RuntimeError) as ctx:
            run_inference("task", "domain", cfg, loader)
        self.assertIn("both_models_failed", str(ctx.exception))

    def test_ir_dump_file_written(self):
        cfg = _cfg()
        cfg.dump_ir_path = "/tmp/inference_runner_ir_test.json"
        if os.path.exists(cfg.dump_ir_path):
            os.remove(cfg.dump_ir_path)

        def loader(_cfg, model):
            self.assertEqual(model, "primary")

            def prog(**_kwargs):
                return SimpleNamespace(
                    optimized_system_prompt="MISSION: x\nINPUT PROTOCOL: y\nRULES: z\nPROCEDURE: a\nSELF-CHECK: b\nOUTPUT FORMAT: c",
                    reasoning="long enough reasoning text for quality checks",
                )

            return prog

        result = run_inference("task", "domain", cfg, loader)
        self.assertFalse(result.fell_back)
        self.assertTrue(os.path.exists(cfg.dump_ir_path))


if __name__ == "__main__":
    unittest.main()
