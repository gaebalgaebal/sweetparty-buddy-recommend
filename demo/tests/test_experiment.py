"""비교 실험 v2: 18개 방 필수 조건 판정, 첫 방문·방문 수·시간 분리 기록, v1 기록 보존, 앱에서 두 경로 끝까지."""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import experiment as ex  # noqa: E402
from catalog import data_issues, load_rooms, load_rooms18  # noqa: E402
from intent import TASK_SAMPLE_REQUESTS, Intent  # noqa: E402
from recommender import recommend  # noqa: E402

ROOMS18 = load_rooms18()
BY_ID = {r["id"]: r for r in ROOMS18}
APP = str(Path(__file__).resolve().parent.parent / "app.py")
# 마이그레이션 테스트용으로 지어낸 행(실제 참가자 기록이 아님)
V1_ROW = {"기록 시각(KST)": "2026-01-01 10:00:00", "기록 구분": ex.KIND_MEASURED, "참가자": "T0", "세션": "000000",
          "과제": "가. 밝은 꽃방 찾기", "진행 순서": "1", "탐색 방식": ex.METHOD_DIRECT, "모델 실행 모드": ex.MODE_NA,
          "완료 여부": "완료", "소요 시간(초)": "9.9", "적합도(1~5)": "3", "필수 조건 충족": "충족", "선택한 방": "햇살 꽃방",
          "방문한 방(순서)": "햇살 꽃방", "조건 불충족 물주기": ""}


def targets(task_id):
    return [r["id"] for r in ROOMS18 if ex.meets_must(ex.TASKS[task_id], r)]


def test_18_rooms_keep_original_six_and_mix_conditions():
    assert len(ROOMS18) == 18 and ROOMS18[:6] == load_rooms() and data_issues(ROOMS18) == []
    assert targets("단순1") == ["01", "02", "07", "08", "17"]
    assert targets("단순2") == ["02", "04", "12", "17"]
    assert targets("복합1") == ["03", "04", "16"]
    assert targets("복합2") == ["01", "08", "17"]
    quiet = [r for r in ROOMS18 if "조용함" in r["mood_tags"]]
    # 분위기는 맞지만 물주기 불가 / 물주기는 되지만 제외 장식(꽃) 있음 / 둘 다 해당
    assert {r["id"] for r in quiet if not r["can_water"] and "꽃" not in r["decor_tags"]} == {"15"}
    assert {r["id"] for r in quiet if r["can_water"] and "꽃" in r["decor_tags"]} == {"06", "14"}
    assert {r["id"] for r in quiet if not r["can_water"] and "꽃" in r["decor_tags"]} == {"18"}
    assert {r["id"] for r in ROOMS18 if "밝음" in r["mood_tags"] and not r["can_water"]} == {"05", "09", "10"}


def test_task_requests_recommend_only_qualifying_rooms():
    for task_id, sample in TASK_SAMPLE_REQUESTS.items():
        res = recommend(ROOMS18, Intent(**sample["expected_intent"]))
        assert res.top and all(s.room["id"] in targets(task_id) for s in res.top), task_id


def test_first_visit_and_visit_counts():
    t = ex.new_trial(ex.plan(ex.METHOD_DIRECT, "복합 세트(권장)")[0])
    ex.start(t, n_rooms=18, exposure=ex.exposure_order(list(BY_ID), "s-1"))
    assert sorted(t["exposure"]) == sorted(BY_ID) and t["exposure"] == ex.exposure_order(list(BY_ID), "s-1")
    ex.record_visit(t, BY_ID["15"])                       # 조용·꽃 없음이지만 물주기 불가 → 첫 방문 실패
    ex.record_visit(t, BY_ID["14"])
    assert ex.record_water(t, BY_ID["14"]) is False       # 물은 줬지만 꽃 장식 → 미완료
    ex.record_visit(t, BY_ID["16"])
    assert ex.record_water(t, BY_ID["16"]) is True and t["status"] == "watered"
    t["rating"] = 4
    row = ex.to_row(t, participant="T", kind=ex.KIND_DEV, session_id="s")
    assert row["실험 버전"] == ex.VERSION and row["방 목록 수"] == 18 and row["과제 유형"] == "복합"
    assert (row["첫 방문 방 ID"], row["첫 방문 필수 조건 충족"], row["방문 횟수"]) == ("15", "미충족", 3)
    assert row["방문한 방 ID(순서)"] == "15 → 14 → 16" and row["조건 불충족 물주기"] == "수국 독서실"
    assert row["완료 여부"] == "완료" and row["물주기 완료"] == "예" and row["AI 입력 시간(초)"] == ""
    assert len(row["방 노출 순서"].split()) == 18


def test_ai_timing_split_and_give_up():
    t = ex.new_trial(ex.plan(ex.METHOD_AI, "복합 세트(권장)")[0])
    ex.start(t, n_rooms=18)
    ex.record_request(t, t["t0"] + 12.0, t["t0"] + 13.5, ["03", "04"])
    ex.record_request(t, t["t0"] + 20.0, t["t0"] + 21.0, ["03", "04"])
    ex.give_up(t)
    row = ex.to_row(t, participant="T", kind=ex.KIND_DEV, session_id="s")
    assert (row["AI 입력 시간(초)"], row["추천 대기 시간(초)"], row["요청 횟수"]) == ("12.0", "2.5", 2)
    assert row["추천 카드 순서"] == "03 04 | 03 04"
    assert row["완료 여부"] == "미완료" and row["물주기 완료"] == "아니오" and row["첫 방문 필수 조건 충족"] == "방문 없음"


def test_v1_rows_preserved_and_kept_apart(tmp_path):
    log = tmp_path / "log.csv"
    with open(log, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ex.FIELDS_V1)
        w.writeheader()
        w.writerow(V1_ROW)
    original = log.read_bytes()
    t = ex.new_trial(ex.plan(ex.METHOD_AI, "단순 세트")[0])
    ex.start(t, n_rooms=18)
    ex.record_visit(t, BY_ID["01"])
    ex.record_water(t, BY_ID["01"])
    t["rating"] = 5
    ex.append_row(ex.to_row(t, participant="P9", kind=ex.KIND_MEASURED, session_id="s"), log)
    assert (tmp_path / "log.v1-backup.csv").read_bytes() == original      # 원본 그대로 보존
    rows = ex.read_rows(log)
    assert [r["실험 버전"] for r in rows] == [ex.VERSION_V1, ex.VERSION]
    assert all(rows[0][k] == v for k, v in V1_ROW.items())                # 기존 값은 그대로
    v2 = {s["탐색 방식"]: s for s in ex.summarize(rows)}
    assert v2[ex.METHOD_DIRECT]["완료"] == "측정 대기" and v2[ex.METHOD_AI]["첫 방문 성공"] == "1/1"
    v1 = {s["탐색 방식"]: s for s in ex.summarize(rows, ex.VERSION_V1)}
    assert v1[ex.METHOD_DIRECT]["완료"] == "1/1" and v1[ex.METHOD_AI]["완료"] == "측정 대기"


def _label(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception, at.exception


def _click(at, key):
    at.button(key=key).click().run()
    assert not at.exception, at.exception


def _app(monkeypatch, tmp_path):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("DEMO_LOG_PATH", str(tmp_path / "log.csv"))
    monkeypatch.setenv("DEMO_FORCE_SAMPLE", "1")
    monkeypatch.setenv("DEMO_NO_STAGE", "1")        # 이동 무대(브라우저 전용) 대신 버튼. 무대는 tools/capture.py로 확인
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception, at.exception
    return at


def test_app_both_routes_on_18_rooms(tmp_path, monkeypatch):
    """직접 탐색(복합1: 물주기 불가 방 → 꽃 있는 방에 물 → 맞는 방) → AI 추천(복합2, 샘플 실행)."""
    at = _app(monkeypatch, tmp_path)
    _click(at, "to_lab")
    at.text_input(key="lab_participant").set_value("AUTO")
    at.radio(key="lab_kind").set_value(ex.KIND_DEV)
    at.radio(key="lab_first").set_value(ex.METHOD_DIRECT)
    _label(at, "실험 준비")

    _click(at, "lab_start")
    assert at.session_state.screen == "explore"
    assert len([b for b in at.button if (b.key or "").startswith("visit_explore_")]) == 18
    _click(at, "visit_explore_15")
    assert not [b for b in at.button if b.key == "water_btn"]      # 물주기 불가 방
    _click(at, "room_back"); _click(at, "visit_explore_14"); _click(at, "water_btn")
    assert at.session_state.lab["trials"][0]["status"] == "running"
    _click(at, "room_back"); _click(at, "visit_explore_16"); _click(at, "water_btn")
    _click(at, "room_to_lab")
    at.radio(key="lab_rate_1").set_value(4)
    _label(at, "기록하기")

    _click(at, "lab_start")
    assert at.session_state.screen == "recommend"
    assert at.session_state.lab["trials"][1]["watered"] == set()   # 시행별 물주기 초기 상태
    _click(at, "rec_ex_T"); _click(at, "ask_rec")
    _click(at, "visit_recommend_01"); _click(at, "water_btn"); _click(at, "room_to_lab")
    at.radio(key="lab_rate_2").set_value(5)
    _label(at, "기록하기")

    d, a = ex.read_rows(tmp_path / "log.csv")
    assert (d["탐색 방식"], d["완료 여부"], d["선택한 방"], d["첫 방문 필수 조건 충족"], d["방문 횟수"]) == (
        ex.METHOD_DIRECT, "완료", "숲속 책 오두막", "미충족", "3")
    assert d["방문한 방 ID(순서)"] == "15 → 14 → 16" and len(d["방 노출 순서"].split()) == 18
    assert (a["탐색 방식"], a["완료 여부"], a["선택한 방"], a["첫 방문 필수 조건 충족"], a["방문 횟수"]) == (
        ex.METHOD_AI, "완료", "햇살 꽃방", "충족", "1")
    assert a["모델 실행 모드"] == "샘플 실행" and a["추천 카드 순서"] == "01 08" and a["요청 횟수"] == "1"
    assert float(a["AI 입력 시간(초)"]) >= 0 and float(a["추천 대기 시간(초)"]) >= 0
    assert float(a["소요 시간(초)"]) >= float(a["AI 입력 시간(초)"]) + float(a["추천 대기 시간(초)"])
    assert all(r["기록 구분"] == ex.KIND_DEV and r["실험 버전"] == ex.VERSION for r in (d, a))
    assert at.session_state.watered == set()        # 실험의 물주기가 자유 체험 상태에 영향 없음


def test_app_new_sentence_flow_sample(monkeypatch, tmp_path):
    """새 문장 입력 → 조건 확인 → 추천 방 방문 → 물주기 완료 → 돌아오면 상태 갱신 (기존 6개 방)."""
    from intent import NEW_SENTENCE_CASE
    at = _app(monkeypatch, tmp_path)
    at.text_area(key="home_q").set_value(NEW_SENTENCE_CASE["input"]).run()
    _click(at, "ask_home")
    it = at.session_state.intent
    assert it.exclude_tags == ["꽃"] and it.preferred_decor_tags == ["책"] and it.require_can_water
    page = " ".join(m.value for m in at.markdown)
    assert "꽃 장식 제외" in page and "달빛 책방" in page and "눈물을 머금은 수국" in page
    assert not [b for b in at.button if (b.key or "") == "visit_recommend_07"]
    _click(at, "visit_recommend_03"); _click(at, "water_btn")
    assert at.session_state.watered == {"03"} and at.session_state.coins == 309
    _click(at, "room_back")
    assert "물주기 불가(이번 세션에서 이미 물을 줌)" in " ".join(m.value for m in at.markdown)


def test_app_18_rooms_shows_water_and_decor_separately(monkeypatch, tmp_path):
    from intent import FLOWER_ONLY_CASE
    at = _app(monkeypatch, tmp_path)
    at.session_state["rooms18"] = True
    at.run()
    at.text_area(key="home_q").set_value(FLOWER_ONLY_CASE["input"]).run()
    _click(at, "ask_home")
    page = " ".join(m.value for m in at.markdown)
    assert "꽃 장식 제외" in page and "지금 물주기 가능" in page
    # 수국 독서실: 물주기는 가능, 꽃 장식 때문에 제외 / 조용한 나무 서재: 꽃은 없지만 물주기 불가
    assert "<b>수국 독서실</b> <span class=\"chip ok\">🚿 물주기 가능</span> <span class=\"chip ex\">✕ 제외 장식: 꽃</span>" in page
    assert "<b>조용한 나무 서재</b> <span class=\"chip ex\">🚫 물주기 불가</span> <span class=\"chip ok\">제외 장식 없음</span>" in page
