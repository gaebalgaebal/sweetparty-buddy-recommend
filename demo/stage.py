"""이웃 방 무대 컴포넌트(stage/index.html) 연결. 빌드 단계 없는 정적 HTML 컴포넌트다."""
from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

from scenes import scene_uri

_stage = components.declare_component("room_stage", path=str(Path(__file__).resolve().parent / "stage"))
START = {"x": 60, "y": 224}   # 캐릭터 도착 위치(문 쪽). 모든 방·두 탐색 방식에 동일


def room_stage(room: dict, *, can_water: bool, already: bool, nonce: str, done_hint: str = "", key: str) -> dict | None:
    """방 무대를 그리고, 물주기 애니메이션이 끝나면 {"event": "watered", "nonce": ...}를 돌려준다."""
    return _stage(scene=scene_uri(room["id"]), room_name=room["name"], pot=room["pot"], start=START,
                  can_water=can_water, already=already, nonce=nonce, arrive=True, done_hint=done_hint,
                  key=key, default=None)
