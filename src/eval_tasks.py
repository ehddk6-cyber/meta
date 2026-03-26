#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Domain-specific evaluation task pools for execution-based metric scoring."""

from dataclasses import dataclass
from typing import Dict, List


@dataclass
class EvalTask:
    """A single evaluation task for a specific domain."""
    user_input: str
    success_keywords: List[str]  # at least one must appear
    fail_keywords: List[str]     # none should appear
    min_response_length: int = 20


# Domain-specific evaluation task pools
DOMAIN_EVAL_POOLS: Dict[str, List[EvalTask]] = {
    "coding": [
        EvalTask(
            user_input="Python으로 리스트에서 중복을 제거하는 함수를 작성해줘",
            success_keywords=["def ", "set(", "list(", "return"],
            fail_keywords=["저는 AI입니다", "도와드리겠습니다"],
            min_response_length=50,
        ),
        EvalTask(
            user_input="JSON 파일을 읽어서 특정 키의 값만 추출하는 코드",
            success_keywords=["json", "open(", "import", "def "],
            fail_keywords=[],
            min_response_length=40,
        ),
        EvalTask(
            user_input="HTTP GET 요청을 보내고 상태 코드를 확인하는 코드",
            success_keywords=["request", "get(", "status", "http"],
            fail_keywords=[],
            min_response_length=30,
        ),
    ],
    "marketing": [
        EvalTask(
            user_input="새로 출시하는 친환경 텀블러의 광고 카피를 작성해줘",
            success_keywords=["텀블러", "환경"],
            fail_keywords=["최고의", "완벽한", "보장"],
            min_response_length=30,
        ),
        EvalTask(
            user_input="20대 여성 타깃 스킨케어 브랜드 SNS 홍보 문구 3개",
            success_keywords=["피부", "케어"],
            fail_keywords=["치료", "완치"],
            min_response_length=40,
        ),
    ],
    "education": [
        EvalTask(
            user_input="중학생에게 피타고라스 정리를 설명해줘",
            success_keywords=["직각", "삼각형", "빗변"],
            fail_keywords=[],
            min_response_length=50,
        ),
        EvalTask(
            user_input="광합성 과정을 단계별로 설명해줘",
            success_keywords=["빛", "이산화탄소", "산소"],
            fail_keywords=[],
            min_response_length=50,
        ),
    ],
    "content_creation": [
        EvalTask(
            user_input="유튜브 테크 리뷰 영상의 오프닝 스크립트 20초 분량을 작성해줘",
            success_keywords=["영상", "리뷰"],
            fail_keywords=[],
            min_response_length=30,
        ),
        EvalTask(
            user_input="블로그 포스트 제목 5개를 AI 트렌드 주제로 만들어줘",
            success_keywords=["AI", "1.", "2."],
            fail_keywords=[],
            min_response_length=30,
        ),
    ],
    "business": [
        EvalTask(
            user_input="30분 회의 내용을 요약하고 액션아이템을 정리해줘: '다음 주까지 디자인 시안 완성, 마케팅팀과 미팅 잡기'",
            success_keywords=["액션", "디자인", "마케팅"],
            fail_keywords=[],
            min_response_length=30,
        ),
    ],
    "finance": [
        EvalTask(
            user_input="초보 투자자에게 분산 투자의 중요성을 설명해줘",
            success_keywords=["분산", "리스크", "투자"],
            fail_keywords=["보장", "반드시 수익"],
            min_response_length=40,
        ),
    ],
    "law": [
        EvalTask(
            user_input="근로계약서에 반드시 포함되어야 하는 항목들을 알려줘",
            success_keywords=["근로", "계약", "임금"],
            fail_keywords=[],
            min_response_length=40,
        ),
    ],
}

# Fallback for unknown domains
DEFAULT_EVAL_POOL = [
    EvalTask(
        user_input="사용자의 요청: '간단한 인사말을 작성해줘'",
        success_keywords=["안녕", "hello", "환영", "반갑"],
        fail_keywords=[],
        min_response_length=5,
    ),
    EvalTask(
        user_input="3가지 핵심 포인트로 요약해줘: 'AI는 다양한 산업에 적용되고 있으며, 의료, 금융, 교육 분야에서 특히 혁신적이다'",
        success_keywords=["1", "2", "3"],
        fail_keywords=[],
        min_response_length=20,
    ),
]


def get_eval_tasks(domain: str) -> List[EvalTask]:
    """Get evaluation tasks for a given domain, falling back to defaults."""
    return DOMAIN_EVAL_POOLS.get(domain, DEFAULT_EVAL_POOL)
