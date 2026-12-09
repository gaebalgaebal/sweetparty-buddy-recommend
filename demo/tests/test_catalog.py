"""room-catalog.json 연결: fixture와 같은 방 속성, 소품 이름 근거, 누락 ID 처리."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from catalog import build_rooms, data_issues, load_catalog, load_rooms  # noqa: E402
from intent import NEW_SENTENCE_CASE, Intent, all_cases, sample_intent  # noqa: E402
from recommender import load_fixture, recommend  # noqa: E402

FX = load_fixture()
ROOMS = load_rooms()


def test_catalog_rooms_match_fixture():
    keys = ("id", "name", "mood_tags", "decor_tags", "can_water")
    assert [{k: r[k] for k in keys} for r in ROOMS] == FX["rooms"]
    assert data_issues(ROOMS) == []


def test_scores_unchanged_with_catalog_rooms():
    for case in all_cases(FX):
        res = recommend(ROOMS, Intent(**case["expected_intent"]))
        assert [{"id": s.room["id"], "score": s.score} for s in res.top] == case["expected_top"]


def test_case_a_evidence_names_props():
    res = recommend(ROOMS, Intent(**FX["cases"][0]["expected_intent"]))
    top = res.top[0]
    assert top.room["name"] == "햇살 꽃방"
    assert top.evidence["꽃"] == ["‘아름다운 레드 플라워 화분’", "‘봄을 알리는 방의 튤립 러그’"]
    assert top.evidence["나무"] == ["‘친구들이 보내준 편지가 도착하는 체리 나무 의자’"]
    assert "레드 플라워 화분" in top.headline and "지금 물주기 가능" in top.headline
    glass = next(e for e in res.excluded if e.room["name"] == "유리 온실")
    assert glass.reasons == ["물주기 불가"] and "물을 줄 수 없는" in glass.details[0]


def test_case_b_bookshelf_recommended_and_flower_excluded():
    res = recommend(ROOMS, Intent(**FX["cases"][1]["expected_intent"]))
    top = res.top[0]
    assert top.room["name"] == "달빛 책방"
    assert top.evidence["책"] == ["‘교과서를 넣는 큰 책장 체스트’", "‘주말은 독서♪ 읽다 만 책’"]
    study = next(e for e in res.excluded if e.room["name"] == "꽃이 핀 서재")
    assert study.reasons == ["제외 조건: 꽃"]
    assert study.details == ["꽃 장식: ‘눈물을 머금은 수국’"]


def test_original_six_unchanged_inside_18():
    from catalog import load_rooms18
    assert load_rooms18()[:6] == ROOMS


def test_new_sentence_sample_case():
    it = sample_intent(NEW_SENTENCE_CASE["input"], FX)
    assert it is not None and it.exclude_tags == ["꽃"] and "꽃" not in it.preferred_decor_tags
    assert it.require_can_water is True
    res = recommend(ROOMS, it)
    assert [s.room["name"] for s in res.top] == ["달빛 책방", "고요한 찻방"]
    assert "꽃이 핀 서재" in [e.room["name"] for e in res.excluded]


def test_missing_item_id_is_flagged_not_named():
    cat = copy.deepcopy(load_catalog())
    cat["rooms"][0]["placements"][0]["item_id"] = "R_UNKNOWN"
    rooms = build_rooms(cat)
    prop = rooms[0]["props"][0]
    assert prop["missing"] and prop["name"] is None
    assert any("R_UNKNOWN" in i for i in data_issues(rooms))
    res = recommend(rooms, Intent(**FX["cases"][0]["expected_intent"]))
    assert res.top[0].evidence["꽃"][0] == "이름 확인 필요(ID R_UNKNOWN)"
    assert res.top[0].score == 4  # 점수 규칙은 태그 기준 그대로
