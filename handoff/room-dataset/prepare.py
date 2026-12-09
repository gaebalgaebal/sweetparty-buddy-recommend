"""Build and check an asset reference dataset without downloading images."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html import escape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CATALOG = "https://www.sweetdays.jp/library/"
CATALOG_PAGE = CATALOG + "index.html?language=kr"
FIXTURE = HERE.parent / "demo-fixture.json"
OUTPUT = HERE / "room-catalog.json"
BASE_CATEGORIES = {"wall": "壁", "floor": "床", "scenery": "背景"}
CATEGORY_LABELS = {
    "壁": "벽지", "床": "바닥", "背景": "풍경", "雑貨": "잡화",
    "ラグ＆パーテーション": "러그·파티션", "イス": "의자", "お花": "꽃",
    "テーブル": "테이블", "チェスト": "체스트", "ドア": "문",
}
RARITY_LABELS = {"ノーマル": "N", "レア": "R", "Sレア": "SR"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def get_rows(endpoint, kind):
    url = f"{endpoint}?{urlencode({'type': kind, 'server': 'KR'})}"
    with urlopen(url, timeout=35) as response:
        payload = json.load(response)
    if isinstance(payload, list):
        return payload
    return next(payload[key] for key in ("data", kind) if isinstance(payload.get(key), list))


def image_url(path, prefix):
    if not re.fullmatch(r"[a-zA-Z0-9/_-]+\.(?:png|jpe?g|webp)", path or ""):
        raise ValueError(f"Unexpected image path: {path!r}")
    return CATALOG + prefix + path


def check_image(url):
    with urlopen(Request(url, method="HEAD"), timeout=12) as response:
        media_type = response.headers.get_content_type()
        if response.status != 200 or not media_type.startswith("image/"):
            raise ValueError(f"Invalid image: {url} ({response.status}, {media_type})")
        return {"status": response.status, "content_type": media_type}


def build():
    selection = read_json(HERE / "selection.json")["rooms"]
    fixture = read_json(FIXTURE)
    with urlopen(CATALOG + "script.js", timeout=15) as response:
        public_script = response.read().decode("utf-8")
    endpoint = re.search(r'const API_BASE = "([^"]+)"', public_script)[1]
    with ThreadPoolExecutor(max_workers=2) as pool:
        raw_themes, raw_items = pool.map(lambda kind: get_rows(endpoint, kind), ("themes", "items"))
    themes_by_id = {theme["theme_id"]: theme for theme in raw_themes}
    items_by_id = {item["item_id"]: item for item in raw_items}
    selected_item_ids = {
        item_id for spec in selection.values()
        for item_id in (*[spec[key] for key in BASE_CATEGORIES], *spec["placements"])
        if item_id
    }
    selected_theme_ids = {spec["theme_id"] for spec in selection.values()}
    selected_theme_ids.update(items_by_id[item_id]["theme_id"] for item_id in selected_item_ids)
    items = {}
    for item_id in sorted(selected_item_ids):
        item = items_by_id[item_id]
        category_raw = item["item_category"].replace("\n", "")
        items[item_id] = {
            "name_ko": item["item_name"], "theme_id": item["theme_id"],
            "category_source": category_raw,
            "category_ko": CATEGORY_LABELS.get(category_raw, category_raw),
            "rarity": RARITY_LABELS[item["rarity"]],
            "thumbnail_url": image_url(item["thumbnail"], "image/"),
        }
    themes = {}
    for theme_id in sorted(selected_theme_ids):
        theme = themes_by_id[theme_id]
        banner_path = theme.get("banner")
        themes[theme_id] = {
            "name_ko": theme["theme_name"],
            "catalog_url": CATALOG + "detail.html?language=kr&" + urlencode({"theme_id": theme_id}),
            "banner_url": image_url(banner_path, "image/theme/ko/") if banner_path else None,
        }
    urls = {item["thumbnail_url"] for item in items.values()}
    urls.update(theme["banner_url"] for theme in themes.values() if theme["banner_url"])
    with ThreadPoolExecutor(max_workers=5) as pool:
        ordered_urls = sorted(urls)
        image_checks = dict(zip(ordered_urls, pool.map(check_image, ordered_urls), strict=True))

    rooms = []
    for room in fixture["rooms"]:
        selected = selection[room["id"]]
        rooms.append({
            **room,
            "room_type": "synthetic",
            "scene": {
                "reference_theme_id": selected["theme_id"],
                **{f"{key}_item_id": selected[key] for key in BASE_CATEGORIES},
                "layout_reference_url": None,
                "preview_note": selected["preview_note"],
            },
            "placements": [
                {"item_id": item_id, "demo_decor_tags": tags}
                for item_id, tags in selected["placements"].items()
            ],
        })

    return {
        "schema_version": 1,
        "source": {
            "catalog_url": CATALOG_PAGE, "server": "KR",
            "checked_date_kst": datetime.now(timezone(timedelta(hours=9))).date().isoformat(),
            "response_item_count": len(raw_items), "response_theme_count": len(raw_themes),
            "image_usage": "reference_links_only",
        },
        "rooms": rooms, "items": items, "themes": themes,
        "cases": fixture["cases"], "image_checks": image_checks,
    }


def verify(data):
    # Use the demo's recommendation logic with the new enriched room objects.
    sys.path.insert(0, str(ROOT / "demo"))
    from intent import Intent
    from recommender import recommend

    fixture = read_json(FIXTURE)
    assert [{key: room[key] for key in base} for room, base in
            zip(data["rooms"], fixture["rooms"], strict=True)] == fixture["rooms"]
    assert data["cases"] == fixture["cases"]
    for room in data["rooms"]:
        scene = room["scene"]
        assert scene["reference_theme_id"] in data["themes"]
        for key, category in BASE_CATEGORIES.items():
            item_id = scene[f"{key}_item_id"]
            if item_id is None:
                assert key == "scenery"
                continue
            assert data["items"][item_id]["category_source"] == category
            assert data["items"][item_id]["theme_id"] == scene["reference_theme_id"]
        evidence = set()
        for placement in room["placements"]:
            assert placement["item_id"] in data["items"]
            evidence.update(placement["demo_decor_tags"])
        assert evidence == set(room["decor_tags"]), room["id"]

    for item in data["items"].values():
        assert item["theme_id"] in data["themes"]
        assert data["image_checks"][item["thumbnail_url"]]["status"] == 200
    for theme in data["themes"].values():
        if theme["banner_url"]:
            assert data["image_checks"][theme["banner_url"]]["status"] == 200

    for case in data["cases"]:
        intent = Intent.model_validate(case["expected_intent"])
        result = recommend(data["rooms"], intent)
        top = [{"id": row.room["id"], "score": row.score} for row in result.top]
        example = case["expected_exclusion_example"]
        assert top == case["expected_top"], top
        assert any(row.room["id"] == example["id"] and example["reason"] in row.reasons
                   for row in result.excluded)
        first = result.top[0].room["id"]
        after = recommend(data["rooms"], intent, watered_ids={first})
        assert any(row.room["id"] == first and any("이미 물을 줌" in s for s in row.reasons)
                   for row in after.excluded)
        print(f"{case['id']} | {top} | {example['id']} {example['reason']} | watered room excluded")
    print(f"{len(data['rooms'])} rooms, {len(data['items'])} items, {len(data['themes'])} themes, "
          f"{len(data['image_checks'])} image URLs checked during build.")


def write_index(data):
    def link(url, label):
        return f'<a href="{escape(url, quote=True)}">{escape(label)}</a>'

    def item_row(item_id, role, tags=()):
        item = data["items"][item_id]
        detail = f"{item['category_ko']} · {item['rarity']}"
        if tags:
            detail += f" · 추천 근거: {', '.join(tags)}"
        return (f'<li><strong>{escape(role)}</strong> {escape(item["name_ko"])} '
                f'<small>{escape(detail)}</small> {link(item["thumbnail_url"], "원본 썸네일")}</li>')

    sections = []
    for room in data["rooms"]:
        scene = room["scene"]
        theme = data["themes"][scene["reference_theme_id"]]
        scene_items = "".join(
            item_row(scene[f"{key}_item_id"], CATEGORY_LABELS[value])
            for key, value in BASE_CATEGORIES.items() if scene[f"{key}_item_id"]
        )
        banner = f' · {link(theme["banner_url"], "테마 홍보 배너")}' if theme["banner_url"] else ""
        props = "".join(item_row(p["item_id"], "소품", p["demo_decor_tags"]) for p in room["placements"])
        water = "물주기 가능" if room["can_water"] else "물주기 불가"
        tags = " · ".join(room["mood_tags"] + room["decor_tags"])
        sections.append(f'<section><h2>{escape(room["name"])}</h2><p>{escape(tags)} · {water}</p>'
                        f'<p>{escape(scene["preview_note"])}</p>'
                        f'<p>{link(theme["catalog_url"], theme["name_ko"])}{banner}</p>'
                        f'<ul>{scene_items}{props}</ul></section>')
    page = '''<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>가상 이웃 방 이미지 참조</title>
<style>
body{max-width:72rem;margin:2.5rem auto;padding:0 1.2rem;background:#f8f5f1;color:#2b2024;font:16px/1.6 system-ui,sans-serif}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,25rem),1fr));gap:1rem}
section{background:white;border:1px solid #e3d9d8;border-radius:1rem;padding:1rem 1.25rem}
h2{margin-top:0} a{color:#70314c} small{display:block;color:#51494a} li{margin:.4rem 0}
</style><h1>가상 이웃 방 이미지 참조</h1>
<p>가상 방 6곳에 대응하는 공식 도감의 벽지·바닥·풍경과 소품입니다. 링크를 열어 원본 썸네일을 확인할 수 있습니다. 테마 홍보 배너는 방 전체 이미지가 아닙니다.</p>
<main>''' + "\n".join(sections) + "</main></html>\n"
    (HERE / "reference-index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Refresh selected records and check image URLs.")
    args = parser.parse_args()
    data = build() if args.refresh else read_json(OUTPUT)
    verify(data)
    if args.refresh:
        OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        write_index(data)
