r"""배포·로컬 흐름 점검(개발용): 새 브라우저 세션으로 URL을 열어 추천 → 방문 → 이동 → 물주기 → 상태 갱신까지 누른다.

  .venv\Scripts\python -X utf8 tools\check_flow.py [URL] [pc|mobile]   (기본 http://localhost:8502 pc)
실험 기록(CSV)은 만들지 않는다. mobile은 Edge 터치 에뮬레이션이며 실제 기기 확인이 아니다.
"""
import sys
from datetime import datetime, timedelta, timezone

from playwright.sync_api import sync_playwright

URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8502").rstrip("/")
MOBILE = len(sys.argv) > 2 and sys.argv[2] == "mobile"
FLOWER = "꽃 장식은 빼고, 지금 꽃에 물을 줄 수 있는 곳으로 가고 싶어."
KST = timezone(timedelta(hours=9))


def now():
    return datetime.now(KST)


def app_frame(pg):
    """Streamlit Community Cloud는 앱을 iframe 안에 넣는다. 로컬은 페이지 자체가 앱이다."""
    for _ in range(180):
        for fr in pg.frames:
            try:
                if fr.get_by_text("첫 물주기 퀘스트").count():
                    return fr
                wake = fr.get_by_role("button", name="Yes, get this app back up!")
                if wake.count():
                    wake.click()
            except Exception:
                pass
        pg.wait_for_timeout(1000)
    raise SystemExit("앱 화면을 찾지 못함: " + pg.url)


def press(loc):
    loc.scroll_into_view_if_needed()
    loc.tap() if MOBILE else loc.click()


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", args=["--no-proxy-server"])   # 프록시 자동 탐색 대기(약 20초)가 시간에 섞이지 않게
    opts = (dict(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            if MOBILE else dict(viewport={"width": 1100, "height": 900}))
    pg = browser.new_context(locale="ko-KR", **opts).new_page()   # 새 컨텍스트 = 쿠키·세션 없는 새 브라우저 세션
    t_open = now()
    pg.goto(URL + "/?rooms=18&judge=1", timeout=120000)
    t_nav = now()
    app = app_frame(pg)
    print("URL 연 시각:", t_open.strftime("%Y-%m-%d %H:%M:%S KST"), "| 화면 준비까지", round((now() - t_open).total_seconds(), 1), "초", "(페이지 응답", round((t_nav - t_open).total_seconds(), 1), "초)")
    print("실행 모드 표시:", app.locator(".chip.real, .chip.sample").first.inner_text())

    ta = app.locator("textarea").first
    ta.fill(FLOWER)
    ta.press("Tab")
    pg.wait_for_timeout(600)
    press(app.get_by_role("button", name="짝꿍에게 추천받기").first)
    app.get_by_text("이렇게 읽었어").wait_for(timeout=90000)
    try:   # 추천 근거(제외 방 칩)는 카드보다 늦게 그려질 수 있다
        app.get_by_text("제외 장식 없음").first.wait_for(state="attached", timeout=15000)
    except Exception:
        pass
    pg.wait_for_timeout(1200)
    body = app.locator("[data-testid=stMainBlockContainer]").inner_text()
    checks = {
        "조건 표시(꽃 제외·물주기 필수)": "꽃" in body and "물주기" in body,
        "해석 출처 표시": ("실제 모델" in body) or ("샘플 실행" in body),
        "추천 카드 2곳(달빛 책방·고요한 찻방)": "달빛 책방" in body and "고요한 찻방" in body,
        "제외 방: 물주기 가능/불가 칩": app.get_by_text("물주기 가능", exact=False).count() > 0 and app.get_by_text("물주기 불가", exact=False).count() > 0,
        "제외 방: 제외 장식 칩 따로": app.get_by_text("제외 장식: 꽃").count() > 0 and app.get_by_text("제외 장식 없음").count() > 0,
    }
    src = [ln for ln in body.splitlines() if "실제 모델 ·" in ln or "샘플 실행" in ln]
    print("해석 출처:", src[:2])

    press(app.get_by_role("button", name="달빛 책방 방문하기").first)
    fr = app.frame_locator('iframe[title*="room_stage"]').last
    fr.locator("#veil").wait_for(state="hidden", timeout=30000)
    stage, water = fr.locator("#stage"), fr.locator("#water")
    stage.scroll_into_view_if_needed()
    box = stage.bounding_box()
    xy = lambda: fr.locator("#hero").evaluate("e => [parseFloat(e.style.left), parseFloat(e.style.top)]")
    checks["이동 무대 표시(화면 폭 안)"] = box["x"] >= 0 and box["x"] + box["width"] <= pg.viewport_size["width"] + 1
    checks["도착 직후 물주기 버튼 꺼짐"] = water.is_disabled()
    pg.wait_for_timeout(1200)   # 도착 배너가 지나간 뒤 조작
    before = xy()
    pos = {"x": box["width"] * 0.45, "y": box["height"] * 0.86}
    stage.tap(position=pos) if MOBILE else stage.click(position=pos)
    pg.wait_for_timeout(1500)
    checks["바닥을 누르면 캐릭터 이동"] = xy() != before
    checks["화분에서 멀면 버튼 꺼짐"] = water.is_disabled()
    press(fr.locator("#pot"))
    fr.locator("#water:not([disabled])").wait_for(timeout=8000)
    checks["화분 가까이에서 버튼 켜짐"] = True
    press(water)
    app.get_by_text("물주기 완료").first.wait_for(timeout=20000)
    t_done = now()
    checks["물주기 완료 표시"] = True
    press(app.get_by_role("button", name="추천 목록으로 돌아가기").first)
    app.get_by_text("이번 세션에서 이미 물을 줌").first.wait_for(state="attached", timeout=20000)
    checks["돌아오면 상태 갱신(이미 물을 줌)"] = True
    pg.wait_for_timeout(800)
    after = app.locator("[data-testid=stMainBlockContainer]").inner_text()
    checks["물 준 방은 추천 카드에서 빠짐"] = app.get_by_role("button", name="달빛 책방 방문하기").count() == 0 and "달빛 책방" in after

    print("물주기 완료 시각:", t_done.strftime("%Y-%m-%d %H:%M:%S KST"), "| URL 열기부터", round((t_done - t_open).total_seconds(), 1), "초", "(페이지 응답", round((t_nav - t_open).total_seconds(), 1), "초)")
    print("조작:", "모바일 터치 에뮬레이션 390px" if MOBILE else "PC 클릭 1100px")
    for k, v in checks.items():
        print(" ", "OK " if v else "실패", k)
    browser.close()
    sys.exit(0 if all(checks.values()) else 1)
