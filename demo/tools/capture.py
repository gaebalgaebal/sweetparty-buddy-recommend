r"""개발용 화면 검증·캡처(4차): 실행 중인 데모를 Edge로 열어 핵심 흐름을 끝까지 누른다.

  .venv\Scripts\python -X utf8 tools\capture.py [URL]      (기본 http://localhost:8502)
PC(1100px)와 모바일 에뮬레이션(390px, 터치)에서 캐릭터 이동 → 물주기를 실제로 조작한다.
playwright는 개발 전용(requirements-dev.txt). 여기서 나온 실험 기록은 '작동 확인'으로 남는다.
"""
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8502"
OUT = Path(__file__).resolve().parents[2] / "handoff" / "screenshots" / "checkin4"
OUT.mkdir(parents=True, exist_ok=True)
FLOWER = "꽃 장식은 빼고, 지금 꽃에 물을 줄 수 있는 곳으로 가고 싶어."
REQUESTS = {"복합1": "조용한 방이 좋아. 꽃 장식은 없었으면 하고, 지금 물 줄 수 있는 곳만 보여줘.",
            "복합2": "밝고 나무 소품이 있는 방에 가고 싶어. 지금 물 줄 수 있는 곳만."}
TARGET = {"복합1": "달빛 책방", "복합2": "햇살 꽃방"}


def shot(pg, name, full=True):
    pg.wait_for_timeout(700)
    vp = pg.viewport_size
    if full:  # Streamlit은 안쪽 영역이 스크롤되므로, 내용 높이만큼 창을 늘려 한 장에 담는다
        h = pg.evaluate("document.querySelector('[data-testid=stMainBlockContainer]').scrollHeight")
        pg.set_viewport_size({"width": vp["width"], "height": max(vp["height"], int(h) + 80)})
        pg.wait_for_timeout(600)
    pg.screenshot(path=str(OUT / name))
    pg.set_viewport_size(vp)
    print("saved", name)


def press(pg, loc, touch):
    loc.scroll_into_view_if_needed()
    loc.tap() if touch else loc.click()


def btn(pg, label, touch=False, exact=False):
    press(pg, pg.get_by_role("button", name=label, exact=exact).first, touch)
    pg.wait_for_timeout(900)


def ask(pg, text, button, touch=False):
    ta = pg.locator("textarea").first
    ta.fill(text)
    ta.press("Tab")
    pg.wait_for_timeout(600)
    btn(pg, button, touch)
    pg.get_by_text("이렇게 읽었어").wait_for(timeout=60000)


def open_app(ctx, query=""):
    pg = ctx.new_page()
    pg.goto(URL + query)
    pg.get_by_text("첫 물주기 퀘스트").wait_for(timeout=60000)
    return pg


def stage_of(pg):
    fr = pg.frame_locator('iframe[title*="room_stage"]').last
    fr.locator("#veil").wait_for(state="hidden", timeout=15000)   # 방 전환 연출이 끝나고 도착
    return fr


def hero_xy(fr):
    return fr.locator("#hero").evaluate("e => [parseFloat(e.style.left), parseFloat(e.style.top)]")


def walk_and_water(pg, touch, prefix=None, expect_water=True):
    """바닥을 눌러 이동 → 화분을 눌러 가까이 → 물주기. 확인한 내용을 dict로 돌려준다."""
    fr = stage_of(pg)
    stage, water = fr.locator("#stage"), fr.locator("#water")
    stage.scroll_into_view_if_needed()
    box = stage.bounding_box()
    checks = {"도착 직후 물주기 버튼 꺼짐": water.is_disabled(), "무대가 화면 폭 안": box["x"] >= 0 and box["x"] + box["width"] <= pg.viewport_size["width"] + 1}
    if prefix:
        shot(pg, f"{prefix}_도착.png", full=False)
    before = hero_xy(fr)
    pos = {"x": box["width"] * 0.45, "y": box["height"] * 0.86}      # 바닥 한가운데
    stage.tap(position=pos) if touch else stage.click(position=pos)
    pg.wait_for_timeout(1500)
    mid = hero_xy(fr)
    checks["바닥을 누르면 이동"] = mid != before
    if not expect_water:
        checks["물주기 불가 방에서는 버튼 꺼짐"] = water.is_disabled()
        return checks
    checks["화분에서 멀면 버튼 꺼짐"] = water.is_disabled()
    if prefix:
        shot(pg, f"{prefix}_바닥이동_버튼꺼짐.png", full=False)
    press(pg, fr.locator("#pot"), touch)
    fr.locator("#water:not([disabled])").wait_for(timeout=8000)
    checks["화분 가까이 가면 버튼 켜짐"] = True
    if prefix:
        shot(pg, f"{prefix}_화분앞_버튼켜짐.png", full=False)
    press(pg, water, touch)
    pg.get_by_text("물주기 완료").first.wait_for(timeout=10000)
    return checks


def flower_flow(ctx, prefix, touch):
    """18개 방 + 실제 모델: '꽃 장식은 빼고, 지금 꽃에 물을 줄 수 있는 곳' → 방문 → 이동 → 물주기 → 돌아오기."""
    pg = open_app(ctx, "/?rooms=18&judge=1")
    print(prefix, "mode:", pg.locator(".chip.real, .chip.sample").first.inner_text())
    shot(pg, f"{prefix}1_내방.png")
    ask(pg, FLOWER, "짝꿍에게 추천받기", touch)
    shot(pg, f"{prefix}2_꽃제외_물주기가능_따로표시_18방.png")
    btn(pg, "달빛 책방 방문하기", touch)
    checks = walk_and_water(pg, touch, f"{prefix}3")
    shot(pg, f"{prefix}4_물주기_완료.png")
    btn(pg, "추천 목록으로 돌아가기", touch)
    pg.get_by_text("이번 세션에서 이미 물을 줌").first.wait_for(state="attached")
    shot(pg, f"{prefix}5_돌아오면_상태갱신.png")
    print(prefix, "확인:", checks)
    assert all(checks.values()), checks
    return pg


def rate_and_record(pg, touch):
    btn(pg, "돌아가서 기록하기", touch)
    pg.get_by_text("필수 조건 판정").wait_for()
    press(pg, pg.get_by_test_id("stForm").get_by_text("4", exact=True), touch)
    btn(pg, "기록하기", touch)


def lab_flow(ctx, prefix, touch, participant, shots):
    """비교 실험(작동 확인): 직접 탐색 먼저 — 물주기 불가 방을 한 번 연 뒤 맞는 방, 이어서 AI 추천."""
    pg = open_app(ctx)
    btn(pg, "비교 실험", touch)
    pg.get_by_label("참가자 코드").fill(participant)
    form = pg.get_by_test_id("stForm")
    press(pg, form.get_by_text("작동 확인", exact=True), touch)
    press(pg, form.get_by_text("직접 탐색", exact=True), touch)
    btn(pg, "실험 준비", touch)
    if shots:
        shot(pg, f"{prefix}6_실험_과제안내.png")
    for step in (1, 2):
        task = "복합1" if "과제 복합1" in pg.locator(".task").first.inner_text() else "복합2"
        direct = pg.get_by_text(f"{step}번째 과제 · 직접 탐색").count() > 0
        btn(pg, "시작", touch, exact=True)
        if direct:
            if shots:
                shot(pg, f"{prefix}7_실험_직접탐색_18방_목록.png")
            btn(pg, "조용한 나무 서재 방문하기", touch)             # 조용·꽃 없음이지만 물주기 불가
            c = walk_and_water(pg, touch, expect_water=False)
            assert all(c.values()), c
            if shots:
                shot(pg, f"{prefix}8_실험_물주기불가_방.png", full=False)
            btn(pg, "방 목록으로 돌아가기", touch)
        else:
            ask(pg, REQUESTS[task], "짝꿍에게 물어보기", touch)
            if shots:
                shot(pg, f"{prefix}9_실험_AI추천_측정중.png")
        btn(pg, f"{TARGET[task]} 방문하기", touch)
        c = walk_and_water(pg, touch)
        assert all(c.values()), c
        rate_and_record(pg, touch)
    shot(pg, f"{prefix}10_실험_기록표_작동확인.png")
    return pg


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")

    ctx = browser.new_context(viewport={"width": 1100, "height": 900}, locale="ko-KR")
    flower_flow(ctx, "pc_", touch=False)
    if os.environ.get("CAPTURE_ONLY") == "flower":   # 추천 화면만 다시 찍을 때(실험 기록을 늘리지 않음)
        browser.close()
        sys.exit(0)
    pg = open_app(ctx, "/?judge=1")                 # 기존 6개 방: 예시 A·B가 그대로 재현되는지
    for label in ("A", "B"):
        btn(pg, f"예시 {label}")
        btn(pg, "짝꿍에게 추천받기")
        pg.get_by_text("이렇게 읽었어").wait_for(timeout=60000)
        shot(pg, f"pc_11_예시{label}_기존6방.png")
        if label == "B":
            pg.get_by_text("예시 A·B·새 문장 검증").click()
            shot(pg, "pc_12_A_B_검증표_기존6방.png")
        btn(pg, "내 방으로")
    lab_flow(ctx, "pc_", touch=False, participant="AUTO-PC", shots=True)
    ctx.close()

    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                              has_touch=True, locale="ko-KR")
    flower_flow(ctx, "mobile_", touch=True)
    lab_flow(ctx, "mobile_", touch=True, participant="AUTO-모바일에뮬", shots=False)
    ctx.close()
    browser.close()
print("완료:", OUT)
