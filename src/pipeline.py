#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Multi-stage DSPy pipeline for high-quality prompt generation."""

import dspy
from pydantic import BaseModel, Field

from signatures import MetaPromptGenerator, AgentPromptGenerator, MetaPromptOutput
from retriever import GoldenRetriever


class CritiqueOutput(BaseModel):
    weaknesses: str = Field(description="현재 프롬프트의 약점 목록 (구조, 사실성, 엣지케이스 방어 관점)")
    feedback: str = Field(description="어떻게 개선해야 하는지 구체적인 피드백")


class PromptCritiqueSignature(dspy.Signature):
    """주어진 시스템 프롬프트가 타겟 태스크를 잘 수행할 수 있는지 비평합니다."""
    task_description: str = dspy.InputField(desc="타겟 태스크 설명")
    draft_prompt: str = dspy.InputField(desc="현재 작성된 초안 시스템 프롬프트")
    output: CritiqueOutput = dspy.OutputField()


class PromptRefineSignature(dspy.Signature):
    """비평을 바탕으로 초안 프롬프트를 개선하여 최종 버전을 작성합니다."""
    task_description: str = dspy.InputField(desc="타겟 태스크 설명")
    draft_prompt: str = dspy.InputField(desc="초안 프롬프트")
    critique: str = dspy.InputField(desc="초안에 대한 비평 및 개선방안")
    output: MetaPromptOutput = dspy.OutputField()


class MultiStagePromptPipeline(dspy.Module):
    """Generate -> Critique -> Refine 3단계 파이프라인 (RAG 포함)."""
    
    def __init__(self, agentic: bool = False, use_retrieval: bool = True):
        super().__init__()
        self.agentic = agentic
        self.use_retrieval = use_retrieval
        
        if self.use_retrieval:
            self.retriever = GoldenRetriever(k=2)  # 너무 많으면 컨텍스트 한도 초과 위험
        else:
            self.retriever = None

        if self.agentic:
            self.generate = dspy.TypedChainOfThought(AgentPromptGenerator)
        else:
            self.generate = dspy.TypedChainOfThought(MetaPromptGenerator)
            
        self.critique = dspy.TypedChainOfThought(PromptCritiqueSignature)
        self.refine = dspy.TypedChainOfThought(PromptRefineSignature)
        
    def forward(self, task_description: str, domain: str, tools_description: str = ""):
        # 0. RAG: Retrieve Similar Past Prompts
        augmented_task = task_description
        if self.retriever:
            refs = self.retriever.retrieve(task_description, domain)
            if refs:
                ref_text = "\n\n---\n".join(refs)
                augmented_task += f"\n\n[PAST SUCCESSFUL EXAMPLES FOR REFERENCE]\n{ref_text}\n(Do not copy directly, adapt for the current task.)"

        # 1. Draft Generation
        if self.agentic:
            draft_res = self.generate(task_description=augmented_task, domain=domain, tools_description=tools_description)
        else:
            draft_res = self.generate(task_description=augmented_task, domain=domain)
            
        draft_out = getattr(draft_res, "output", None)
        draft_prompt = getattr(draft_out, "optimized_system_prompt", "") if draft_out else ""
        
        # 2. Critique
        critique_res = self.critique(task_description=task_description, draft_prompt=draft_prompt)
        crit_out = getattr(critique_res, "output", None)
        feedback = getattr(crit_out, "feedback", "") if crit_out else ""
        
        # 3. Refine
        final_res = self.refine(
            task_description=task_description,
            draft_prompt=draft_prompt,
            critique=feedback
        )
        
        final_out = getattr(final_res, "output", None)
        final_prompt = getattr(final_out, "optimized_system_prompt", "") if final_out else ""
        
        dspy.Assert(
            len(final_prompt) >= 150,
            "프롬프트를 더 상세하게 작성하세요 (최소 150자 이상). Rule과 Procedure를 구체화하세요.",
            backtrack=self.critique
        )
        dspy.Assert(
            any(section in final_prompt.lower() for section in ["mission", "지침", "목표", "role", "역할"]),
            "프롬프트에 목적(Mission/Role)을 명확하게 정의하는 섹션이 누락되었습니다.",
            backtrack=self.critique
        )
        dspy.Suggest(
            "self-check" in final_prompt.lower() or "검증" in final_prompt.lower() or "[needs_verification]" in final_prompt.lower(),
            "출력 전 자체 검증(Self-Check) 단계나 할루시네이션 방지 가이드([NEEDS_VERIFICATION] 등)를 포함하세요.",
            backtrack=self.critique
        )
        
        # return the same format to maintain compatibility
        return final_res
