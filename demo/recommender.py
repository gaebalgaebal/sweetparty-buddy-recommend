"""추천 규칙: 필수 조건 필터 → 점수 → 순위. AI 없이 방 데이터와 코드만으로 결정한다.

기준(handoff/README.md 구현 방향 3):
- 물주기 필수인데 현재 불가능한 방, 제외 태그가 있는 방은 점수 계산 전에 제외한다.
- 일치 분위기 태그당 2점, 일치 소품 태그당 1점.
- 동점이면 ID 오름차순.
- 긍정 선호가 있으면 0점 후보는 카드에 넣지 않고 상위 2개를 보여 준다.
- 제외 이유가 둘이면 둘 다 표시한다.

점수 규칙은 그대로 두고, 방에 props(catalog.py가 붙인 배치 소품)가 있으면
추천·제외 기준에 실제로 해당하는 소품 이름을 evidence/details로 함께 돌려준다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from intent import Intent

FIXTURE_PATH = Path(__file__).resolve().parent.parent / "handoff" / "demo-fixture.json"

MOOD_WEIGHT = 2
DECOR_WEIGHT = 1
TOP_N = 2


def load_fixture(path: Path = FIXTURE_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@dataclass
class Scored:
    room: dict
    score: int
    reasons: list[str]          # 추천 이유 (태그·상태에서 생성)
    matched_mood: list[str]
    matched_decor: list[str]
    can_water_now: bool
    evidence: dict = field(default_factory=dict)   # 일치 소품 태그 → 그 태그를 뒷받침하는 배치 소품 표시 이름
    headline: str = ""                             # 카드용 한 줄 이유(데이터로 확인한 내용만)


@dataclass
class Excluded:
    room: dict
    reasons: list[str]          # 제외 이유 (여러 개면 모두)
    details: list[str] = field(default_factory=list)  # 이유별 데이터 근거(소품 이름·상태)


@dataclass
class Result:
    intent: Intent
    top: list[Scored]           # 카드로 보여 줄 상위 N
    ranked: list[Scored]        # 필터 통과한 전체 순위(0점 포함, 비교표용)
    excluded: list[Excluded]
    no_candidate_reason: str | None = None
    notes: list[str] = field(default_factory=list)


def can_water_now(room: dict, watered_ids: set[str]) -> bool:
    return bool(room["can_water"]) and room["id"] not in watered_ids


def exclusion_reasons(room: dict, intent: Intent, watered_ids: set[str]) -> list[str]:
    reasons: list[str] = []
    if intent.require_can_water and not can_water_now(room, watered_ids):
        if room["id"] in watered_ids and room["can_water"]:
            reasons.append("물주기 불가(이번 세션에서 이미 물을 줌)")
        else:
            reasons.append("물주기 불가")
    room_tags = room["mood_tags"] + room["decor_tags"]
    for tag in intent.exclude_tags:
        if tag in room_tags:
            reasons.append(f"제외 조건: {tag}")
    return reasons


MOOD_LABEL = {"밝음": "밝은 분위기", "어두움": "어두운 분위기", "조용함": "조용한 분위기"}


def _prop_names(room: dict, tag: str) -> list[str]:
    out = []
    for p in room.get("props", []):
        if tag in p.get("tags", []):
            out.append(f"‘{p['name']}’" if not p.get("missing") else f"이름 확인 필요(ID {p['item_id']})")
    return out


def exclusion_details(room: dict, reasons: list[str]) -> list[str]:
    """제외 이유마다 방 데이터에서 확인한 근거를 한 줄씩."""
    details = []
    for reason in reasons:
        if reason.startswith("제외 조건: "):
            tag = reason.split(": ", 1)[1]
            if tag in room["mood_tags"]:
                details.append(f"{tag}: 방 분위기 태그(가상 설정)")
            else:
                names = _prop_names(room, tag)
                details.append(f"{tag} 장식: " + (", ".join(names) if names
                               else "확인 필요 — 이 태그를 뒷받침하는 배치 소품이 데이터에 없음"))
        elif "이미 물을 줌" in reason:
            details.append("이번 세션에서 이미 물을 준 방")
        else:
            details.append("가상 물주기 상태: 지금은 물을 줄 수 없는 방(can_water=false)")
    return details


def build_headline(room: dict, mm: list[str], md: list[str], evidence: dict, water_required_ok: bool) -> str:
    parts = [MOOD_LABEL.get(t, t) for t in mm]
    for tag in md:
        names = evidence.get(tag) or []
        parts.append(f"{tag} 소품 " + (", ".join(names) if names else "(배치 소품 확인 필요)"))
    if water_required_ok:
        parts.append("지금 물주기 가능")
    return " · ".join(parts)


def recommend(rooms: list[dict], intent: Intent, watered_ids: set[str] | None = None) -> Result:
    watered_ids = watered_ids or set()
    excluded: list[Excluded] = []
    ranked: list[Scored] = []

    for room in rooms:
        why_out = exclusion_reasons(room, intent, watered_ids)
        if why_out:
            excluded.append(Excluded(room, why_out, exclusion_details(room, why_out)))
            continue
        mm = [t for t in intent.preferred_mood_tags if t in room["mood_tags"]]
        md = [t for t in intent.preferred_decor_tags if t in room["decor_tags"]]
        score = MOOD_WEIGHT * len(mm) + DECOR_WEIGHT * len(md)
        water = can_water_now(room, watered_ids)
        reasons = []
        if mm:
            reasons.append(f"분위기 {', '.join(mm)} 일치 (+{MOOD_WEIGHT * len(mm)})")
        if md:
            reasons.append(f"소품 {', '.join(md)} 일치 (+{DECOR_WEIGHT * len(md)})")
        if intent.require_can_water and water:
            reasons.append("지금 물주기 가능 (필수 조건 충족)")
        evidence = {t: _prop_names(room, t) for t in md}
        headline = build_headline(room, mm, md, evidence, intent.require_can_water and water)
        ranked.append(Scored(room, score, reasons, mm, md, water, evidence, headline))

    ranked.sort(key=lambda s: (-s.score, s.room["id"]))

    has_positive = bool(intent.preferred_mood_tags or intent.preferred_decor_tags)
    pool = [s for s in ranked if s.score > 0] if has_positive else ranked
    top = pool[:TOP_N]

    no_reason = None
    if not top:
        if not ranked:
            no_reason = "필수 조건(물주기·제외 태그)을 만족하는 방이 없어요."
        else:
            no_reason = "조건은 만족하지만 원하는 분위기·소품과 일치하는 방이 없어요."
    return Result(intent, top, ranked, excluded, no_reason)
