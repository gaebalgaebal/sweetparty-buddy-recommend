"""AI 역할: 한국어 한 줄 입력 → 구조화된 의도(Intent).

- 실제 모델 모드: OpenAI Responses API + Pydantic 구조화 출력 (수업 환경 재사용).
- 샘플 모드: 키가 없거나 사용자가 선택한 경우. demo-fixture.json의 두 예시 원문과 새 문장(예시 C)에 한해
  fixture의 expected_intent를 그대로 돌려준다. 그 외 문장은 해석하지 않고 조건 직접 편집으로 안내한다.
"""
from __future__ import annotations

import os
import re
from typing import Literal

from pydantic import BaseModel, Field

MoodTag = Literal["밝음", "어두움", "조용함"]
DecorTag = Literal["꽃", "나무", "찻잔", "책"]
AnyTag = Literal["밝음", "어두움", "조용함", "꽃", "나무", "찻잔", "책"]

MOOD_TAGS: list[str] = list(MoodTag.__args__)
DECOR_TAGS: list[str] = list(DecorTag.__args__)
ALL_TAGS: list[str] = MOOD_TAGS + DECOR_TAGS

DEFAULT_MODEL = "gpt-5.4-mini"


class Intent(BaseModel):
    preferred_mood_tags: list[MoodTag] = Field(default_factory=list, description="원하는 방 분위기 태그")
    preferred_decor_tags: list[DecorTag] = Field(default_factory=list, description="원하는 소품 태그")
    exclude_tags: list[AnyTag] = Field(default_factory=list, description="빼 달라고 한 태그(분위기·소품 모두 가능)")
    require_can_water: bool = Field(False, description="지금 물을 줄 수 있는 방만 원하면 true")


SYSTEM_PROMPT = f"""너는 '헬로키티 스윗파티' 첫 물주기 퀘스트의 짝꿍 안내자다.
사용자의 한국어 한 줄 요청을 아래 태그 어휘로만 구조화한다. 순위나 추천은 하지 않는다.

분위기 태그: {', '.join(MOOD_TAGS)}
소품 태그: {', '.join(DECOR_TAGS)}

규칙
- preferred_mood_tags: 사용자가 원한다고 말한 분위기. (밝다/환하다→밝음, 조용하다/차분하다→조용함, 어둡다/아늑한 밤→어두움)
- preferred_decor_tags: 원한다고 말한 소품. '책방', '서재 느낌'처럼 장소 이름으로 말해도 해당 소품(책)으로 본다. '찻방'→찻잔, '꽃방'/'꽃이 많은'→꽃.
- exclude_tags: '빼고', '없었으면', '싫어'처럼 피하고 싶다고 말한 태그만. 원하는 목록과 겹치지 않게 한다.
- require_can_water: '지금 물 줄 수 있는 곳만'처럼 현재 물주기 가능 조건을 요구하면 true. 언급이 없으면 false.
- '이웃의 꽃에 물을 준다', '꽃에 물 줄 수 있는 곳'의 '꽃'은 물주기 퀘스트의 대상일 뿐 소품 취향이 아니다. 이 표현은 require_can_water에만 반영하고, preferred_decor_tags나 exclude_tags에 '꽃'을 넣는 근거로 쓰지 않는다.
- 같은 문장에 '꽃 장식은 빼고'와 '꽃에 물을 줄 수 있는 곳'이 함께 있으면: 꽃은 exclude_tags에만 넣고, require_can_water는 true로 한다.
- 문장에 없는 선호를 추측해 넣지 않는다. 어휘에 없는 표현은 버린다."""


# 12/10 체크인 검증용 새 문장(예시 C). 샘플 모드에서도 화면을 확인할 수 있게 기대 의도를 고정해 둔다.
# 실제 모델 검증은 tools/verify_model.py와 앱의 실제 모델 모드로 따로 확인한다.
NEW_SENTENCE_CASE = {
    "id": "C",
    "input": "조용한 책방에 가고 싶어. 꽃 장식은 빼고, 지금 이웃의 꽃에 물을 줄 수 있는 곳만 보여줘.",
    "expected_intent": {"preferred_mood_tags": ["조용함"], "preferred_decor_tags": ["책"],
                        "exclude_tags": ["꽃"], "require_can_water": True},
    "expected_top": [{"id": "03", "score": 3}, {"id": "04", "score": 2}],
    "expected_exclusion_example": {"id": "06", "reason": "제외 조건: 꽃"},
}


# 4차 확인 문장(예시 D): 분위기·소품 선호 없이 '장식 제외'와 '물주기 가능'만 있는 요청.
FLOWER_ONLY_CASE = {
    "id": "D",
    "input": "꽃 장식은 빼고, 지금 꽃에 물을 줄 수 있는 곳으로 가고 싶어.",
    "expected_intent": {"preferred_mood_tags": [], "preferred_decor_tags": [],
                        "exclude_tags": ["꽃"], "require_can_water": True},
    "expected_top": [{"id": "03", "score": 0}, {"id": "04", "score": 0}],
    "expected_exclusion_example": {"id": "06", "reason": "제외 조건: 꽃"},
}

# 비교 실험 과제별 준비 문장. 샘플 모드(모델 호출 없음)에서 AI 추천 경로를 끝까지 점검할 때만 쓴다.
TASK_SAMPLE_REQUESTS = {
    "단순1": {"input": "밝은 방에 가고 싶어.",
            "expected_intent": {"preferred_mood_tags": ["밝음"], "preferred_decor_tags": [], "exclude_tags": [], "require_can_water": False}},
    "단순2": {"input": "찻잔이 있는 방에 가고 싶어.",
            "expected_intent": {"preferred_mood_tags": [], "preferred_decor_tags": ["찻잔"], "exclude_tags": [], "require_can_water": False}},
    "복합1": {"input": "조용하고 꽃 장식이 없는 방으로 가고 싶어. 지금 물 줄 수 있는 곳만 보여줘.",
            "expected_intent": {"preferred_mood_tags": ["조용함"], "preferred_decor_tags": [], "exclude_tags": ["꽃"], "require_can_water": True}},
    "복합2": {"input": "밝고 나무 소품이 있는 방으로 가고 싶어. 지금 물 줄 수 있는 곳만 보여줘.",
            "expected_intent": {"preferred_mood_tags": ["밝음"], "preferred_decor_tags": ["나무"], "exclude_tags": [], "require_can_water": True}},
}


def all_cases(fixture: dict) -> list[dict]:
    """fixture의 합의된 예시 A·B + 새 문장 C·D (모두 기존 6개 방 기준 기대값)."""
    return list(fixture["cases"]) + [NEW_SENTENCE_CASE, FLOWER_ONLY_CASE]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def sample_intent(text: str, fixture: dict) -> Intent | None:
    """샘플 모드: fixture 원문과 일치할 때만 기대 의도를 반환."""
    for case in all_cases(fixture) + list(TASK_SAMPLE_REQUESTS.values()):
        if _norm(case["input"]) == _norm(text):
            return Intent(**case["expected_intent"])
    return None


def get_api_key() -> str | None:
    key = os.environ.get("OPENAI_API_KEY")
    if key:
        return key
    try:  # Streamlit 로컬 비밀 설정(실행 폴더의 .streamlit/secrets.toml)
        import streamlit as st
        key = st.secrets.get("OPENAI_API_KEY")
        if key:
            return key  # type: ignore[no-any-return]
    except Exception:
        pass
    # 다른 폴더에서 실행해도 demo/.streamlit/secrets.toml을 찾도록
    import tomllib
    from pathlib import Path
    path = Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"
    try:
        with open(path, "rb") as f:
            return tomllib.load(f).get("OPENAI_API_KEY") or None
    except (OSError, tomllib.TOMLDecodeError):
        return None


def get_model() -> str:
    return os.environ.get("OPENAI_MODEL", DEFAULT_MODEL)


def llm_intent(text: str, api_key: str, model: str | None = None) -> Intent:
    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    resp = client.responses.parse(
        model=model or get_model(),
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        text_format=Intent,
    )
    parsed = resp.output_parsed
    if parsed is None:
        raise RuntimeError("모델이 구조화 결과를 돌려주지 않았어요.")
    return parsed


def sanitize(intent: Intent) -> tuple[Intent, list[str]]:
    """중복 제거, 선호·제외 충돌 시 제외 우선(제외 조건은 사용자 입력 없이 완화하지 않음)."""
    notes: list[str] = []
    excl = list(dict.fromkeys(intent.exclude_tags))
    mood = [t for t in dict.fromkeys(intent.preferred_mood_tags) if t not in excl]
    decor = [t for t in dict.fromkeys(intent.preferred_decor_tags) if t not in excl]
    dropped = (set(intent.preferred_mood_tags) | set(intent.preferred_decor_tags)) & set(excl)
    if dropped:
        notes.append(f"원하는 태그와 제외 태그가 겹쳐 제외를 우선했어요: {', '.join(sorted(dropped))}")
    return Intent(preferred_mood_tags=mood, preferred_decor_tags=decor,
                  exclude_tags=excl, require_can_water=intent.require_can_water), notes
