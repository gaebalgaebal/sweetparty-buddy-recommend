"""fixture 기대값 검증: 샘플 모드 의도 → 규칙 순위·점수·제외 이유, 후보 없음, 물주기 후 상태."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from intent import Intent, sample_intent, sanitize  # noqa: E402
from recommender import load_fixture, recommend  # noqa: E402

FX = load_fixture()
ROOMS = FX["rooms"]


@pytest.mark.parametrize("case", FX["cases"], ids=lambda c: c["id"])
def test_case_matches_fixture(case):
    it = sample_intent(case["input"], FX)
    assert it is not None and it.model_dump() == case["expected_intent"]
    res = recommend(ROOMS, it, set())
    assert [{"id": s.room["id"], "score": s.score} for s in res.top] == case["expected_top"]
    ex = case["expected_exclusion_example"]
    reasons = {e.room["id"]: e.reasons for e in res.excluded}
    assert ex["reason"] in reasons[ex["id"]]
    assert all(s.room["can_water"] for s in res.top)


def test_rank_change_between_cases():
    a = recommend(ROOMS, Intent(**FX["cases"][0]["expected_intent"]))
    b = recommend(ROOMS, Intent(**FX["cases"][1]["expected_intent"]))
    assert [s.room["id"] for s in a.top] == ["01", "02"]
    assert [s.room["id"] for s in b.top] == ["03", "04"]
    # A에서 05는 물주기 불가, B에서 06은 꽃 제외 + 05는 물주기 불가와 꽃 두 이유 모두
    b_ex = {e.room["id"]: e.reasons for e in b.excluded}
    assert b_ex["05"] == ["물주기 불가", "제외 조건: 꽃"]


def test_no_candidate_then_user_edit():
    it = Intent(preferred_mood_tags=["밝음"], exclude_tags=["꽃"], require_can_water=True)
    res = recommend(ROOMS, it)
    assert res.top == [] and res.no_candidate_reason
    # 제외 조건은 자동 완화하지 않음: 01·02·05·06 여전히 제외
    assert {e.room["id"] for e in res.excluded} == {"01", "02", "05", "06"}
    # 사용자가 직접 조건 수정(밝음 → 조용함)하면 후보가 생김
    edited = Intent(preferred_mood_tags=["조용함"], exclude_tags=["꽃"], require_can_water=True)
    assert [s.room["id"] for s in recommend(ROOMS, edited).top] == ["03", "04"]


def test_watering_updates_session_state():
    it = Intent(**FX["cases"][0]["expected_intent"])
    watered = {"01"}
    res = recommend(ROOMS, it, watered)
    # 01은 이미 물을 줘서 제외 → 봄빛 찻방 3점, 꽃이 핀 서재 1점(꽃)이 올라옴
    assert [(s.room["id"], s.score) for s in res.top] == [("02", 3), ("06", 1)]
    reasons = {e.room["id"]: e.reasons for e in res.excluded}
    assert reasons["01"] == ["물주기 불가(이번 세션에서 이미 물을 줌)"]
    # 초기 데이터는 변하지 않음
    assert ROOMS[0]["can_water"] is True


def test_watering_until_empty_leads_to_edit():
    it = Intent(**FX["cases"][1]["expected_intent"])
    res = recommend(ROOMS, it, {"03", "04"})
    # 03·04는 이미 물을 줬고 나머지는 모두 꽃 → 필수 조건 통과 방 0개
    assert res.top == [] and res.ranked == [] and "필수 조건" in res.no_candidate_reason
    # 긍정 선호 불일치로 후보가 없는 경우: A 조건에서 01·02 물 준 뒤 06(꽃 1점)만 남음
    a = recommend(ROOMS, Intent(**FX["cases"][0]["expected_intent"]), {"01", "02", "06"})
    assert a.top == [] and "일치" in a.no_candidate_reason


def test_sample_mode_rejects_other_text():
    assert sample_intent("아무 방이나 보여줘", FX) is None


def test_sanitize_conflict_prefers_exclusion():
    it, notes = sanitize(Intent(preferred_decor_tags=["꽃", "책"], exclude_tags=["꽃"]))
    assert it.preferred_decor_tags == ["책"] and notes
