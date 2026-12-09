"""방·소품 데이터: handoff/room-dataset/room-catalog.json → 화면에 쓸 방 목록.

- 방 속성(mood_tags, decor_tags, can_water)과 placements는 이 데모가 정의한 **가상 배치·상태**다.
- 아이템 이름·분류·테마는 공식 한국 도감에서 읽어 온 **도감 참조**다.
- placements의 item_id가 items에 없으면 이름을 지어내지 않고 `missing=True`로 남겨 화면에 '확인 필요'로 표시한다.
- 공식 이미지는 저장·내장하지 않는다(catalog의 image_usage = reference_links_only). 방 그림은 scenes.py의 자체 제작 SVG다.
"""
from __future__ import annotations

import json
from pathlib import Path

CATALOG_PATH = (Path(__file__).resolve().parent.parent / "handoff" / "room-dataset" / "room-catalog.json")

EXTENDED_PATH = Path(__file__).resolve().parent / "data" / "rooms-extended.json"

SCENE_ROLES = [("wall_item_id", "벽지"), ("floor_item_id", "바닥"), ("scenery_item_id", "풍경")]


def _resolve(item_id: str, items: dict, themes: dict) -> dict:
    item = items.get(item_id)
    if item is None:
        return {"item_id": item_id, "name": None, "missing": True, "category": None,
                "theme_name": None, "catalog_url": None}
    theme = themes.get(item.get("theme_id"), {})
    return {"item_id": item_id, "name": item["name_ko"], "missing": False,
            "category": item.get("category_ko"), "theme_name": theme.get("name_ko"),
            "catalog_url": theme.get("catalog_url")}


def load_catalog(path: Path = CATALOG_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_rooms(catalog: dict) -> list[dict]:
    """catalog의 방에 props(배치 소품)와 scene_refs(배경 참조)를 풀어 붙인 새 목록."""
    items, themes = catalog["items"], catalog["themes"]
    rooms = []
    for src in catalog["rooms"]:
        room = {k: src[k] for k in ("id", "name", "mood_tags", "decor_tags", "can_water")}
        room["note"] = src.get("scene", {}).get("preview_note", "")
        room["props"] = [{**_resolve(p["item_id"], items, themes), "tags": list(p.get("demo_decor_tags", []))}
                         for p in src.get("placements", [])]
        room["scene_refs"] = [{**_resolve(src["scene"][key], items, themes), "role": role}
                              for key, role in SCENE_ROLES if src.get("scene", {}).get(key)]
        n = int(src["id"])  # 화분 위치(방 그림 좌표 400x250). 방마다 조금씩 다르게, 두 탐색 방식에 동일
        room["pot"] = {"x": 236 + (n * 37) % 116, "y": 206 + (n * 13) % 26}
        rooms.append(room)
    return rooms


def load_rooms(path: Path = CATALOG_PATH) -> list[dict]:
    return build_rooms(load_catalog(path))


def load_rooms18(path: Path = CATALOG_PATH, extended: Path = EXTENDED_PATH) -> list[dict]:
    """비교 실험용 18곳 = 기존 6곳(그대로) + 확장 12곳. 확장 방의 소품 이름도 같은 카탈로그 items에서 찾는다."""
    catalog = load_catalog(path)
    with open(extended, encoding="utf-8") as f:
        extra = json.load(f)["rooms"]
    return build_rooms(catalog) + build_rooms({**catalog, "rooms": extra})


def prop_label(prop: dict) -> str:
    """소품 표시 이름. 누락된 ID는 이름을 채우지 않는다."""
    return f"‘{prop['name']}’" if not prop["missing"] else f"이름 확인 필요(ID {prop['item_id']})"


def props_for_tag(room: dict, tag: str) -> list[dict]:
    return [p for p in room.get("props", []) if tag in p["tags"]]


def data_issues(rooms: list[dict]) -> list[str]:
    """화면·보고에 남길 확인 항목: 누락 ID, 소품 근거가 없는 소품 태그."""
    issues = []
    for r in rooms:
        for p in r["props"] + r["scene_refs"]:
            if p["missing"]:
                issues.append(f"{r['name']}: 아이템 ID {p['item_id']}가 items에 없음 — 이름 확인 필요")
        for tag in r["decor_tags"]:
            if not props_for_tag(r, tag):
                issues.append(f"{r['name']}: 소품 태그 ‘{tag}’를 뒷받침하는 배치 소품이 없음 — 확인 필요")
    return issues
