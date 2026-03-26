#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FastAPI Backend Server for PromptBench."""

import time
from datetime import datetime
from pathlib import Path
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, List, Any

import dspy
from .config_manager import LMConfig, LMManager, ConfigValidator, default_model, default_api_base, default_api_key
from pipeline import MultiStagePromptPipeline
from metrics import build_metric
from signatures import MetaPromptGenerator, AgentPromptGenerator
from .exceptions import handle_http_error, MetaPromptException
from .logger import get_logger, initialize_logging, LogLevel
from .cache import get_prompt_cache, cache_prompt, get_cached_prompt

# Initialize logging system
initialize_logging(log_dir="logs", log_level=LogLevel.INFO)
logger = get_logger("server")

app = FastAPI(title="PromptBench API", description="DSPy Meta Prompt Factory Backend")

# Enable CORS for Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Validate configuration on startup
try:
    logger.info("startup", "Validating configuration...")
    lm_config = LMConfig(temperature=0.7)
    ConfigValidator.validate_or_raise(lm_config, "primary")
    logger.info("startup", "Configuration validated successfully")
except MetaPromptException as e:
    logger.critical("startup_failed", f"Configuration validation failed: {e.error_info.message}")
    raise

# Initialize prompt cache
prompt_cache = get_prompt_cache(cache_dir=Path("cache"), max_size=1000, default_ttl_hours=24)
logger.info("startup", "Prompt cache initialized")

# Initialize LM globally using LMManager
lm_manager = LMManager(lm_config)
lm = lm_manager.create_lm()
dspy.configure(lm=lm)


# Request & Response Models
class GenerateRequest(BaseModel):
    task_description: str
    domain: str
    agentic: bool = False
    tools_description: str = ""
    multi_stage: bool = True
    use_rag: bool = True

class GenerateResponse(BaseModel):
    prompt: str
    reasoning: str
    score: float
    trace: List[Dict[str, Any]]


@app.post("/api/generate", response_model=GenerateResponse)
def generate_prompt(req: GenerateRequest):
    """Generate meta prompt with quality evaluation."""
    start_time = time.time()
    logger.info("generate_request", f"Received request for domain={req.domain}",
                details={"task_len": len(req.task_description), "agentic": req.agentic, 
                        "multi_stage": req.multi_stage, "use_rag": req.use_rag})
    
    # Check cache first
    cached = get_cached_prompt(req.task_description, req.domain, cache=prompt_cache)
    if cached:
        elapsed_ms = (time.time() - start_time) * 1000
        logger.info("generate_cache_hit", f"Cache hit in {elapsed_ms:.1f}ms",
                   details={"cache_hits": cached.hit_count, "score": cached.score})
        
        return GenerateResponse(
            prompt=cached.prompt,
            reasoning=cached.reasoning,
            score=cached.score,
            trace=[{"cached": True, "hit_count": cached.hit_count}],
        )
    
    logger.debug("generate_cache_miss", "Cache miss, generating new prompt")
    
    try:
        # 1. Select Generator
        if req.multi_stage:
            generator = MultiStagePromptPipeline(agentic=req.agentic, use_retrieval=req.use_rag)
            logger.debug("generator_selected", "Using MultiStagePromptPipeline")
        else:
            if req.agentic:
                generator = dspy.TypedChainOfThought(AgentPromptGenerator)
                logger.debug("generator_selected", "Using AgentPromptGenerator")
            else:
                generator = dspy.TypedChainOfThought(MetaPromptGenerator)
                logger.debug("generator_selected", "Using MetaPromptGenerator")

        # 2. Run Generation (Inference)
        if req.agentic and not req.multi_stage:
            res = generator(task_description=req.task_description, domain=req.domain, tools_description=req.tools_description)
        elif not req.multi_stage:
            res = generator(task_description=req.task_description, domain=req.domain)
        else:
            # MultiStage takes all 3 args (handled inside forward)
            res = generator(task_description=req.task_description, domain=req.domain, tools_description=req.tools_description)

        out = getattr(res, "output", None)
        prompt = getattr(out, "optimized_system_prompt", "") if out else ""
        reasoning = getattr(out, "reasoning", "") if out else ""
        
        logger.debug("generation_complete", f"Generated prompt ({len(prompt)} chars) and reasoning ({len(reasoning)} chars)")

        # 3. Quick Evaluation (Metric)
        metric = build_metric(judge_lm=lm, judge_weight=1.0)
        from types import SimpleNamespace
        dummy_ex = SimpleNamespace(
            task_description=req.task_description,
            domain=req.domain
        )
        dummy_pred = SimpleNamespace(
            output=SimpleNamespace(
                optimized_system_prompt=prompt,
                reasoning=reasoning
            )
        )

        # Calculate score using the standard/agentic metric
        score = metric(dummy_ex, dummy_pred)
        logger.debug("evaluation_complete", f"Quality score: {score:.3f}")

        # 4. Extract Trace for Telemetry UI
        trace = []
        if hasattr(lm, "history"):
            # Take the last completions for this request
            # Usually 1 for single stage, 3 for multi-stage (Generate, Critique, Refine)
            num_calls = 3 if req.multi_stage else 1
            trace = lm.history[-num_calls:] if len(lm.history) >= num_calls else lm.history

        # Cache the result
        try:
            cache_prompt(
                task_description=req.task_description,
                domain=req.domain,
                prompt=prompt,
                reasoning=reasoning,
                score=score,
                cache=prompt_cache,
            )
            logger.debug("cache_stored", "Prompt cached for future requests")
        except Exception as cache_err:
            logger.warning("cache_store_failed", f"Failed to cache prompt: {cache_err}")

        elapsed_ms = (time.time() - start_time) * 1000
        logger.info("generate_success", f"Generation completed in {elapsed_ms:.1f}ms with score={score:.3f}",
                   details={"elapsed_ms": elapsed_ms, "score": score, "prompt_len": len(prompt)})

        return GenerateResponse(
            prompt=prompt,
            reasoning=reasoning,
            score=score,
            trace=[{"prompt": t.get("prompt", ""), "response": t.get("response", {})} for t in trace]
        )

    except dspy.DSPyAssertionError as e:
        logger.warning("quality_assertion_failed", f"Prompt failed quality checks: {str(e)}")
        raise HTTPException(
            status_code=400,
            detail={
                "error": {
                    "code": "PB-202",
                    "message": f"프롬프트 품질 기준 미달 (Assertion Failed): {str(e)}",
                    "category": "business",
                },
                "meta": {
                    "suggested_action": "프롬프트 품질 기준을 충족하지 못했습니다. 프롬프트를 수정하거나 다시 컴파일하세요.",
                },
            },
        )
    except MetaPromptException as e:
        error_response, status_code = handle_http_error(e.error_info, "API generation failed")
        logger.error("meta_prompt_error", error_response, error=str(e))
        raise HTTPException(status_code=status_code, detail=error_response)
    except Exception as e:
        error_response, status_code = handle_http_error(e, "API generation failed")
        logger.error("unexpected_error", error_response, error=str(e))
        raise HTTPException(status_code=status_code, detail=error_response)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "model": default_model()}


@app.get("/api/cache/stats")
def get_cache_stats():
    """Get cache statistics."""
    stats = prompt_cache.stats()
    return {
        "cache": stats,
        "timestamp": datetime.utcnow().isoformat(timespec="seconds") + "Z",
    }


@app.delete("/api/cache")
def clear_cache():
    """Clear all cached prompts."""
    count = prompt_cache.clear()
    logger.info("cache_cleared", f"Cleared {count} entries")
    return {
        "status": "ok",
        "cleared_entries": count,
        "timestamp": datetime.utcnow().isoformat(timespec="seconds") + "Z",
    }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
