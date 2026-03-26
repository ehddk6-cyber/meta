#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DSPy Signature and Pydantic output model for the meta prompt generator."""

import dspy
from pydantic import BaseModel, Field


class MetaPromptOutput(BaseModel):
    optimized_system_prompt: str = Field(
        description="완전한 System Prompt. 최소 구조: Mission/Input Protocol/Rules/Procedure/Self-Check/Output Format. 반드시 'Our mission is to...' 또는 'The mission is to...' 포함"
    )
    reasoning: str = Field(
        description="반드시 작성해야 합니다. 이 프롬프트가 왜 할루시네이션을 막고 지정된 태스크 구조를 만족하는지 "
                    "최소 3 문장으로 구체적인 근거를 제시하세요. 생략 시 실패 처리됩니다."
    )


class MetaPromptGenerator(dspy.Signature):
    """주어진 작업 설명을 보고, 최고 성능의 시스템 프롬프트 (메타프롬프트) 를 생성합니다.
    
    필수 요구사항:
    - 반드시 "Our mission is to..." 또는 "The mission is to..."로 시작하는 Mission 문장 포함
    - 다음 6 개 섹션 필수: Mission, Input Protocol, Rules, Procedure, Self-Check, Output Format
    - 할루시네이션 방지: [NEEDS_VERIFICATION] 태그 활용
    """

    task_description: str = dspy.InputField(desc="만들고 싶은 AI 의 역할이나 구체적인 태스크 설명")
    domain: str = dspy.InputField(desc="도메인 (coding, marketing, education, law, content_creation 등)")

    output: MetaPromptOutput = dspy.OutputField(desc="구조화된 시스템 프롬프트 및 추론 결과")


class AgentPromptGenerator(dspy.Signature):
    """Tool-Use Agent 를 위한 시스템 프롬프트 생성 (ReAct 형식).
    
    필수 요구사항:
    - 반드시 "Our mission is to..." 또는 "The mission is to..."로 시작하는 Mission 문장 포함
    - Tools 섹션: 사용 가능한 도구 목록과 사용법
    - ReAct 형식: Thought → Action → Observation → Answer
    """

    task_description: str = dspy.InputField(desc="만들고 싶은 AI 의 역할이나 구체적인 태스크 설명")
    domain: str = dspy.InputField(desc="도메인 (coding, marketing, education, law, content_creation 등)")
    tools_description: str = dspy.InputField(desc="사용 가능한 도구들의 설명 (JSON 형식)")

    output: MetaPromptOutput = dspy.OutputField(desc="구조화된 시스템 프롬프트 및 추론 결과")
