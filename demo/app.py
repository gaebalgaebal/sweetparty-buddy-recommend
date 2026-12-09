"""짝꿍에게 추천받기 — 첫 물주기 퀘스트 데모 (독립 프로토타입, 가상 데이터).

화면: 내 방(home) → 짝꿍 추천(recommend) 또는 직접 둘러보기(explore) → 이웃 방(room).
비교 실험(lab)은 같은 방 목록·같은 방문/물주기 화면을 쓰되, 시행마다 물주기 상태를 따로 둔다.
"""
from __future__ import annotations

import html
import os
import random
import time
import uuid

import streamlit as st

import experiment as ex
from catalog import data_issues, load_rooms, load_rooms18, prop_label
from intent import (ALL_TAGS, DECOR_TAGS, MOOD_TAGS, TASK_SAMPLE_REQUESTS, Intent, all_cases, get_api_key, get_model, llm_intent,
                    sample_intent, sanitize)
from recommender import (DECOR_WEIGHT, MOOD_LABEL, MOOD_WEIGHT, TOP_N, can_water_now, load_fixture, recommend)
from scenes import REPRESENTATIVE, mascot_uri, scene_uri
from stage import room_stage

st.set_page_config(page_title="짝꿍에게 추천받기 데모", page_icon="🌷", layout="centered")

FIXTURE = load_fixture()
CASES = all_cases(FIXTURE)                      # 합의된 예시 A·B + 새 문장 C·D (기대값은 기존 6개 방 기준)
HOME_CASES = CASES[:3]
CASE_BY_ID = {c["id"]: c for c in CASES}
ROOMS: list[dict] = load_rooms()                # 기존 6곳: room-catalog.json (A·B 예시 재현용)
ROOMS18: list[dict] = load_rooms18()            # 비교 실험용 18곳 = 기존 6곳 + 확장 12곳
ROOM_BY_ID = {r["id"]: r for r in ROOMS18}
DATA_ISSUES = data_issues(ROOMS18)
START_COINS = 308  # 실사용 관찰(19:10~19:25) 기준 코인 값에서 시작하는 모의 값
EXAMPLE_LABEL = {"A": "예시 A · 밝은 꽃방", "B": "예시 B · 조용한 책방", "C": "새 문장 · 꽃 빼고 책방", "D": "꽃 빼고 물주기만"}

st.markdown("""<style>
.stApp{background:linear-gradient(180deg,#FFF8EF 0%,#FFF0F3 100%)}
.block-container{max-width:780px;padding-top:2.6rem;padding-bottom:4rem}
.scene{width:100%;display:block;border-radius:18px;box-shadow:0 4px 14px rgba(180,120,90,.18)}
.scene.wide{max-height:270px;object-fit:cover;object-position:center bottom}
.chip{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.82rem;font-weight:700;margin:2px 4px 2px 0}
.chip.mood{background:#EEE6FF;color:#5B3FB0}.chip.decor{background:#E3F1FF;color:#22609C}
.chip.ex{background:#FFE1E1;color:#B3261E}.chip.ok{background:#DDF5E3;color:#1B6B3A}
.chip.no{background:#ECECEC;color:#555}.chip.note{background:#FFF1CC;color:#7A5200}
.chip.real{background:#DDF5E3;color:#1B6B3A}.chip.sample{background:#FFE8C7;color:#8A4B00}.chip.fail{background:#FFE1E1;color:#B3261E}
.bubble-row{display:flex;gap:10px;align-items:flex-end;margin:.5rem 0 .2rem}
.bubble-row img{width:62px;height:62px;flex:none}
.bubble{background:#fff;border:2px solid #F3C9D4;border-radius:18px 18px 18px 4px;padding:9px 14px;font-weight:700;color:#4A3B33}
.me{background:#FDE7EE;border-radius:18px 18px 4px 18px;padding:9px 14px;margin:.3rem 0 .5rem 2.5rem;color:#4A3B33}
.quest{background:#fff;border:2px dashed #F2A7B8;border-radius:14px;padding:9px 14px;margin-bottom:.6rem;color:#4A3B33}
.room-title{font-size:1.15rem;font-weight:800;margin:0 0 2px;color:#3F322C}
.prop{font-size:.88rem;margin:3px 0;color:#4A3B33;line-height:1.35}
.src{font-size:.74rem;color:#8A7A70}
.reason{background:#FFF7DB;border-left:4px solid #F6B03C;border-radius:8px;padding:6px 10px;font-size:.92rem;margin:6px 0;color:#4A3B33}
.task{background:#EAF4FF;border:2px solid #9CC7F2;border-radius:14px;padding:9px 14px;margin-bottom:.4rem;color:#23405E}
.done{background:#E3F7E8;border:2px solid #8ED6A0;border-radius:14px;padding:12px 14px;font-weight:700;color:#1B6B3A;text-align:center;font-size:1.05rem}
</style>""", unsafe_allow_html=True)


# ---------------------------------------------------------------- 세션 상태
ss = st.session_state
DEFAULTS = {"screen": "home", "watered": set(), "coins": START_COINS, "query": "", "intent": None,
            "intent_source": "", "intent_notes": [], "call_status": "", "edit_ver": 0, "visit_id": None,
            "visit_via": "", "back": "home", "case_runs": {}, "log": [], "lab": None, "celebrate": False, "visit_seq": 0}
for _k, _v in DEFAULTS.items():
    if _k not in ss:
        ss[_k] = set() if isinstance(_v, set) else ({} if isinstance(_v, dict) else ([] if isinstance(_v, list) else _v))
if "judge" not in ss:
    ss.judge = st.query_params.get("judge") == "1"
if "rooms18" not in ss:
    ss.rooms18 = st.query_params.get("rooms") == "18"

api_key = get_api_key()
FORCE_SAMPLE = os.environ.get("DEMO_FORCE_SAMPLE") == "1"
NO_STAGE = os.environ.get("DEMO_NO_STAGE") == "1"   # 자동 테스트용: 이동 무대 대신 버튼만


def esc(s: object) -> str:
    return html.escape(str(s))


def trial() -> dict | None:
    """진행 중인 비교 시행(없으면 None)."""
    lab = ss.lab
    if lab and lab["idx"] < len(lab["trials"]):
        return lab["trials"][lab["idx"]]
    return None


def running() -> dict | None:
    t = trial()
    return t if t and t["status"] == "running" else None


def live() -> dict | None:
    """측정 중이거나, 방금 조건 충족 방에서 물주기를 마친(기록 전) 시행."""
    t = trial()
    return t if t and t["status"] in ("running", "watered") else None


def cur_watered() -> set[str]:
    """시행 중에는 그 시행만의 물주기 상태를 쓴다(자유 체험·다른 시행과 분리)."""
    t = live()
    return t["watered"] if t else ss.watered


def active_rooms() -> list[dict]:
    """비교 실험은 항상 18곳. 자유 체험은 기본 6곳(A·B 예시), 사이드바에서 18곳으로 바꿀 수 있다."""
    return ROOMS18 if (live() or ss.rooms18) else ROOMS


def go(screen: str) -> None:
    ss.screen = screen


def reset_session() -> None:
    for k in list(ss.keys()):
        del ss[k]


def clear_request() -> None:
    ss.query, ss.intent, ss.intent_source, ss.intent_notes, ss.call_status = "", None, "", [], ""
    ss.edit_ver += 1
    ss.pop("rec_q", None)


def matching_case(text: str) -> str | None:
    norm = " ".join(text.split())
    for c in CASES:
        if " ".join(c["input"].split()) == norm:
            return c["id"]
    return None


def chip(text: str, kind: str) -> str:
    return f'<span class="chip {kind}">{esc(text)}</span>'


def water_chip(room: dict, watered: set[str]) -> str:
    if room["id"] in watered:
        return chip("💧 이미 물을 줌", "no")
    return chip("🚿 지금 물주기 가능", "ok") if room["can_water"] else chip("🚫 지금 물주기 불가", "ex")


def intent_chips(it: Intent) -> str:
    """AI가 읽은 조건을 짧은 칩으로."""
    out = [chip(MOOD_LABEL.get(t, t), "mood") for t in it.preferred_mood_tags]
    out += [chip(f"{t} 소품", "decor") for t in it.preferred_decor_tags]
    out += [chip(f"{t} 장식 제외" if t in DECOR_TAGS else f"{MOOD_LABEL.get(t, t)} 제외", "ex") for t in it.exclude_tags]
    if it.require_can_water:
        out.append(chip("지금 물주기 가능", "ok"))
    return " ".join(out) or chip("읽은 조건 없음", "no")


def scene_html(scene_id: str, alt: str, wide: bool = False) -> str:
    return f'<img class="scene{" wide" if wide else ""}" src="{scene_uri(scene_id)}" alt="{esc(alt)}"/>'


def bubble(text: str) -> None:
    st.markdown(f'<div class="bubble-row"><img src="{mascot_uri()}" alt="짝꿍 새싹이"/>'
                f'<div class="bubble">{esc(text)}</div></div>', unsafe_allow_html=True)


def room_info_html(room: dict, watered: set[str]) -> str:
    """두 경로(직접 탐색·AI 추천)가 똑같이 보여 주는 방 정보: 분위기·소품·물주기 상태."""
    mood = " ".join(chip(MOOD_LABEL.get(t, t), "mood") for t in room["mood_tags"])
    props = "".join(
        f'<div class="prop">• {esc(prop_label(p))} ' + " ".join(chip(t, "decor") for t in p["tags"]) + "</div>"
        for p in room["props"])
    return (f'<p class="room-title">{esc(room["name"])}</p>{water_chip(room, watered)} {mood}'
            f'<div style="margin-top:4px">{props}</div>')


# ---------------------------------------------------------------- 사이드바
with st.sidebar:
    st.subheader("실행 모드")
    if FORCE_SAMPLE:
        use_sample = True
        st.info("DEMO_FORCE_SAMPLE=1 — **샘플 모드**로 고정됩니다.")
    elif api_key:
        use_sample = st.toggle("샘플 모드로 실행", value=False,
                               help="켜면 모델을 호출하지 않고 준비된 예시 문장의 기대 의도를 사용합니다.")
    else:
        use_sample = True
        st.info("OPENAI_API_KEY가 없어 **샘플 모드**로 고정됩니다.")
    if use_sample:
        st.warning("🧪 **샘플 모드** — 예시 A·B와 새 문장만 준비된 의도로 해석합니다. 모델을 호출하지 않습니다.")
    else:
        st.success(f"🤖 **실제 모델 모드** — `{get_model()}` 구조화 출력")
    st.toggle("심사용 보기: 추천 근거 펼쳐 두기", key="judge")
    st.toggle("확장 방 목록(18곳)으로 체험", key="rooms18",
              help="끄면 기존 6곳(예시 A·B 기대값 기준). 비교 실험은 항상 18곳을 씁니다.")
    st.divider()
    st.subheader("이번 데모 세션 상태")
    st.metric("모의 코인", ss.coins, delta=ss.coins - START_COINS or None)
    st.write("물 준 방:", ", ".join(ROOM_BY_ID[i]["name"] for i in sorted(ss.watered)) or "없음")
    if ss.log:
        with st.expander("행동 기록"):
            for line in ss.log:
                st.caption(line)
    st.button("세션 초기화(초기 데이터)", on_click=reset_session, width="stretch")
    if DATA_ISSUES:
        st.divider()
        st.subheader("데이터 확인 항목")
        for issue in DATA_ISSUES:
            st.caption("⚠️ " + issue)
    st.divider()
    st.caption("독립 프로토타입입니다. 실제 헬로키티 스윗파티 앱·계정과 연결되지 않으며, 방·물주기·코인은 모두 가상 "
               "데이터와 모의 동작입니다. 방 그림과 짝꿍 ‘새싹이’는 이 데모를 위해 직접 그린 것입니다.")

if use_sample:
    mode_chip = chip("🧪 샘플 모드 · 모델 호출 없음", "sample")
else:
    mode_chip = chip(f"🤖 실제 모델 · {get_model()}", "real")
if ss.call_status == "failed":
    mode_chip += chip("⚠️ 방금 모델 호출 실패", "fail")
st.markdown(chip("독립 프로토타입 · 가상 데이터 · 실제 앱 미연동", "no") + mode_chip, unsafe_allow_html=True)


# ---------------------------------------------------------------- 비교 시행 배너
def give_up_trial() -> None:
    t = running()
    if t:
        ex.give_up(t)
        finish_trial(t)
        go("lab")


def trial_banner() -> None:
    t = running()
    if not t:
        return
    task = ex.TASKS[t["task_id"]]
    st.markdown(f'<div class="task">⏱️ <b>측정 중 · {t["order"]}번째 · {esc(t["method"])}</b><br>'
                f'과제 {esc(task["id"])}. {esc(task["text"])}</div>', unsafe_allow_html=True)
    st.button("포기하고 이 과제 끝내기", key="giveup", on_click=give_up_trial)


# ---------------------------------------------------------------- 요청 해석
def note_model_mode(label: str) -> None:
    t = running()
    if t and t["method"] == ex.METHOD_AI:
        modes = [m for m in t["model_mode"].split(" → ") if m]
        if not modes or modes[-1] != label:
            modes.append(label)
        t["model_mode"] = " → ".join(modes)


def run_parse(text: str) -> None:
    ss.query, ss.intent_notes = text, []
    case_id = matching_case(text)
    if use_sample:
        it = sample_intent(text, FIXTURE)
        if it is None:
            ss.intent, ss.intent_source, ss.call_status = None, "", "sample_miss"
            ss.intent_notes = ["샘플 모드에서는 준비된 예시 문장만 해석해요. 아래 **조건 직접 고르기**에서 조건을 정해 주세요."]
            note_model_mode("샘플 실행(해석 불가 문장)")
            return
        src, ss.call_status = f"샘플 실행 · 예시 {case_id}의 준비된 의도(모델 호출 없음)", "sample"
        note_model_mode("샘플 실행")
    else:
        try:
            it = llm_intent(text, api_key)  # type: ignore[arg-type]
        except Exception as e:  # noqa: BLE001
            ss.intent, ss.intent_source, ss.call_status = None, "", "failed"
            ss.intent_notes = [f"모델 호출에 실패했어요: `{type(e).__name__}: {str(e)[:200]}`. "
                               "사이드바에서 샘플 모드로 바꾸거나 아래에서 조건을 직접 정해 주세요."]
            note_model_mode("실제 모델 호출 실패")
            return
        src, ss.call_status = f"실제 모델 · {get_model()}", "real"
        note_model_mode(f"실제 모델({get_model()})")
    it, notes = sanitize(it)
    ss.intent, ss.intent_source, ss.intent_notes = it, src, notes
    ss.edit_ver += 1
    if case_id and not running():
        ss.case_runs[case_id] = {"intent": it.model_dump(), "source": src}
    ss.log.append(f"입력 해석({src}): {text[:24]}…")


def ask(text: str) -> None:
    """진행 상태를 보여 주며 해석하고 추천 화면으로. 측정 중이면 입력 시간과 추천 대기 시간을 나눠 남긴다."""
    t_submit = time.monotonic()
    label = "샘플 모드: 준비된 의도를 불러오는 중…" if use_sample else f"짝꿍이 문장을 읽는 중… (실제 모델 {get_model()} 호출)"
    with st.status(label, expanded=False) as status:
        run_parse(text)
        status.update(label="문장을 다 읽었어요" if ss.intent else "문장을 해석하지 못했어요",
                      state="complete" if ss.intent else "error")
    t = running()
    if t and t["method"] == ex.METHOD_AI:
        cards = [s.room["id"] for s in recommend(active_rooms(), ss.intent, t["watered"]).top] if ss.intent else []
        ex.record_request(t, t_submit, time.monotonic(), cards)
    ss.pending_q = text
    go("recommend")
    st.rerun()


def intent_editor(base: Intent | None) -> None:
    base = base or Intent()
    v = ss.edit_ver
    with st.form(f"edit_{v}"):
        st.caption("제외 조건과 물주기 조건은 자동으로 풀지 않아요. 바꾸려면 여기서 직접 수정하세요.")
        mood = st.multiselect("원하는 분위기", MOOD_TAGS, default=base.preferred_mood_tags, key=f"m{v}")
        decor = st.multiselect("원하는 소품", DECOR_TAGS, default=base.preferred_decor_tags, key=f"d{v}")
        excl = st.multiselect("빼고 싶은 태그", ALL_TAGS, default=base.exclude_tags, key=f"x{v}")
        water = st.checkbox("지금 물 줄 수 있는 곳만", value=base.require_can_water, key=f"w{v}")
        if st.form_submit_button("이 조건으로 다시 찾기", type="primary"):
            it, notes = sanitize(Intent(preferred_mood_tags=mood, preferred_decor_tags=decor,
                                        exclude_tags=excl, require_can_water=water))
            ss.intent, ss.intent_source, ss.intent_notes = it, "사용자가 직접 고른 조건(모델 해석 아님)", notes
            ss.call_status = "manual"
            ss.edit_ver += 1
            note_model_mode("조건 직접 수정")
            t = running()
            if t and t["method"] == ex.METHOD_AI:
                now = time.monotonic()
                ex.record_request(t, now, now, [s.room["id"] for s in recommend(active_rooms(), it, t["watered"]).top])
            ss.log.append("조건 직접 수정 후 다시 찾기")
            st.rerun()


# ---------------------------------------------------------------- 방문·물주기 (두 경로 공용)
def visit(room_id: str, via: str, back: str) -> None:
    room = ROOM_BY_ID[room_id]
    ss.visit_id, ss.visit_via, ss.back, ss.celebrate = room_id, via, back, False
    ss.visit_seq += 1                # 방문마다 무대를 새로 띄운다(방 전환 → 도착)
    t = running()
    if t:
        ex.record_visit(t, room)
    ss.log.append(f"{via} → {room['name']} 방문")
    go("room")


def do_water() -> None:
    """물주기 완료 처리(무대의 물주기 애니메이션이 끝난 뒤 호출). 두 탐색 방식이 같은 함수를 쓴다."""
    room = ROOM_BY_ID[ss.visit_id]
    t = running()
    if t:
        if can_water_now(room, t["watered"]):
            ex.record_water(t, room)     # 조건 충족 방이면 여기서 전체 시간이 멈춘다
        return
    if live() or not can_water_now(room, ss.watered):
        return
    ss.watered = ss.watered | {room["id"]}
    ss.coins += 1
    ss.celebrate = True
    ss.log.append(f"{room['name']}에 물 주기 → 코인 {ss.coins - 1}→{ss.coins}")


def room_card(room: dict, *, via: str, back: str, scored=None, rank: int | None = None, stacked: bool = False) -> None:
    watered = cur_watered()
    with st.container(border=True):
        if stacked:
            c1 = c2 = st.container()
        else:
            c1, c2 = st.columns([5, 7])
        c1.markdown(scene_html(room["id"], f"{room['name']} 미리보기(자체 제작 그림)"), unsafe_allow_html=True)
        with c2:
            if scored is not None:
                st.markdown(chip(f"추천 {rank}위 · {scored.score}점", "note"), unsafe_allow_html=True)
            st.markdown(room_info_html(room, watered), unsafe_allow_html=True)
            if scored is not None:
                st.markdown(f'<div class="reason"><b>추천 이유</b> · {esc(scored.headline or "필수 조건(제외·물주기)만 적용")}</div>',
                            unsafe_allow_html=True)
        st.button(f"{room['name']} 방문하기", key=f"visit_{back}_{room['id']}", type="primary",
                  width="stretch", on_click=visit, args=(room["id"], via, back))


# ---------------------------------------------------------------- 1. 내 방
def set_home_example(text: str) -> None:
    ss["home_q"] = text


def screen_home() -> None:
    done = bool(ss.watered)
    st.markdown('<div class="quest">🌷 <b>첫 물주기 퀘스트</b> · 이웃 방에 놀러 가서 꽃에 물을 주자! '
                + ("<b>완료 ✅</b>" if done else "(0/1)") + "</div>", unsafe_allow_html=True)
    st.markdown(scene_html("home", "내 방(자체 제작 그림)", wide=True), unsafe_allow_html=True)
    bubble("어떤 방에 가고 싶어? 한 줄로 말해 주면 지금 물 줄 수 있는 방을 찾아 줄게!")
    text = st.text_area("어떤 방에 가고 싶어?", key="home_q", height=80, label_visibility="collapsed",
                        placeholder="예) 조용한 책방에 가고 싶어. 꽃 장식은 빼고, 지금 물 줄 수 있는 곳만 보여줘.")
    st.caption("예시를 눌러 채우거나 직접 써 보세요.")
    cols = st.columns(len(HOME_CASES))
    for col, case in zip(cols, HOME_CASES):
        col.button(EXAMPLE_LABEL[case["id"]], key=f"home_ex_{case['id']}", on_click=set_home_example,
                   args=(case["input"],), width="stretch", help=case["input"])
    if st.button("🌱 짝꿍에게 추천받기", key="ask_home", type="primary", width="stretch"):
        if text.strip():
            ask(text.strip())
        else:
            st.warning("가고 싶은 방을 한 줄로 적어 주세요. 예시 버튼을 눌러도 돼요.")
    st.markdown("###### 다른 방법으로 가기")
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**바로 가기** " + chip("기존 방식 재현", "no"), unsafe_allow_html=True)
        st.caption("후보·미리보기 없이 이웃 방 하나로 바로 이동해요.")
        if st.button("바로 가기", key="quick", width="stretch"):
            visit(random.choice(active_rooms())["id"], "바로 가기", "home")
            st.rerun()
    with c2, st.container(border=True):
        st.markdown("**직접 둘러보기** " + chip("AI 없음", "no"), unsafe_allow_html=True)
        st.caption(f"방 {len(active_rooms())}곳의 분위기·소품·물주기 상태를 직접 보고 골라요.")
        st.button("방 목록 보기", key="to_explore", width="stretch", on_click=go, args=("explore",))
    st.button("🧪 직접 탐색 vs AI 추천 비교 실험", key="to_lab", width="stretch", on_click=go, args=("lab",))


# ---------------------------------------------------------------- 2. 짝꿍 추천
def set_rec_example(text: str) -> None:
    ss["rec_q"] = text


def request_box(expanded: bool) -> None:
    t = running()
    examples = HOME_CASES
    if t:  # 측정 중: 샘플 모드에서만 과제에 대응하는 준비 문장을 제공(자유 문장은 샘플로 해석할 수 없음)
        examples = [{"id": "T", **TASK_SAMPLE_REQUESTS[t["task_id"]]}] if use_sample else []
    if "pending_q" in ss:  # 위젯 생성 전에 입력창 값을 채운다
        ss["rec_q"] = ss.pop("pending_q")
    with st.expander("한 줄로 요청하기" if expanded else "다른 문장으로 다시 물어보기", expanded=expanded):
        text = st.text_area("어떤 방에 가고 싶어?", key="rec_q", height=80, label_visibility="collapsed",
                            placeholder="예) 밝고 꽃이 많은 방에 가고 싶어. 지금 물 줄 수 있는 곳만 보여줘.")
        if examples:
            cols = st.columns(len(examples))
            for col, case in zip(cols, examples):
                col.button(EXAMPLE_LABEL.get(case["id"], "준비 문장 넣기(샘플 모드)"), key=f"rec_ex_{case['id']}", on_click=set_rec_example,
                           args=(case["input"],), width="stretch", help=case["input"])
        if st.button("🌱 짝꿍에게 물어보기", key="ask_rec", type="primary", width="stretch"):
            if text.strip():
                ask(text.strip())
            else:
                st.warning("가고 싶은 방을 한 줄로 적어 주세요.")


def render_evidence(it: Intent, res) -> None:
    with st.expander("🔎 추천 근거 보기 (AI 해석 · 규칙 점수 · 제외 이유)", expanded=bool(ss.judge)):
        st.markdown(f"**① AI가 읽은 조건** · {esc(ss.intent_source)}")
        st.code(it.model_dump_json(), language="json", wrap_lines=True)
        st.markdown(f"**② 규칙 점수** · 분위기 일치 {MOOD_WEIGHT}점, 소품 일치 {DECOR_WEIGHT}점, 동점은 ID 순, 상위 {TOP_N}개 "
                    "— 순위는 AI가 아니라 코드가 계산")
        has_pos = bool(it.preferred_mood_tags or it.preferred_decor_tags)
        rows = []
        for i, s in enumerate(res.ranked, 1):
            ev = "; ".join(f"{tag}: {', '.join(names) or '확인 필요'}" for tag, names in s.evidence.items())
            rows.append({"순위": i, "방": s.room["name"], "점수": s.score,
                         "카드": "추천" if s in res.top else ("0점 제외" if s.score == 0 and has_pos else f"상위 {TOP_N}개 밖"),
                         "점수 근거": " / ".join(s.reasons) or "—", "해당 소품(가상 배치)": ev or "—"})
        if rows:
            st.table(rows)
        else:
            st.caption("필수 조건을 통과한 방이 없어요.")
        st.markdown(f"**③ 제외된 방 {len(res.excluded)}곳** · 필수 조건(물주기·제외 태그)은 점수 계산 전에 적용")
        st.caption("방마다 ‘지금 물주기’와 ‘제외할 장식’을 따로 판정해요.")
        rows_html = ""
        for e in res.excluded:
            water_out = next((r for r in e.reasons if r.startswith("물주기 불가")), None)
            decor = [(r.split(": ", 1)[1], d) for r, d in zip(e.reasons, e.details) if r.startswith("제외 조건: ")]
            water_chip_ = chip("🚫 " + water_out, "ex") if water_out else chip("🚿 물주기 가능", "ok")
            decor_chip = (" ".join(chip(f"✕ 제외 장식: {tag}", "ex") for tag, _ in decor) if decor
                          else chip("제외 장식 없음", "ok"))
            detail = " / ".join(d for _, d in decor)
            rows_html += (f"<div class='prop' style='margin:6px 0'><b>{esc(e.room['name'])}</b> {water_chip_} {decor_chip}"
                          + (f"<br><span class='src'>{esc(detail)}</span>" if detail else "") + "</div>")
        st.markdown(rows_html, unsafe_allow_html=True)
        if not res.excluded:
            st.caption("제외된 방이 없어요.")
        st.markdown('<span class="src">표시 구분 — 소품 이름: 공식 한국 도감 참조 · 어느 방에 무엇이 있는지, 태그, 물주기 상태: '
                    '이 데모의 가상 배치·상태</span>', unsafe_allow_html=True)


def screen_recommend() -> None:
    trial_banner()
    t = running()
    if not t:
        st.button("← 내 방으로", key="rec_home", on_click=go, args=("home",))
    it: Intent | None = ss.intent
    if ss.query:
        st.markdown(f'<div class="me">🗨️ {esc(ss.query)}</div>', unsafe_allow_html=True)
    else:
        bubble("어떤 방에 가고 싶어?")
    request_box(expanded=it is None and not ss.query)
    for n in ss.intent_notes:
        st.warning(n)
    if it is None:
        if ss.call_status in ("failed", "sample_miss"):
            st.subheader("조건 직접 고르기")
            intent_editor(None)
        return
    st.markdown(f'<div class="bubble-row"><img src="{mascot_uri()}" alt="짝꿍 새싹이"/><div class="bubble">이렇게 읽었어!<br>'
                f'{intent_chips(it)}<br><span class="src">{esc(ss.intent_source)}</span></div></div>', unsafe_allow_html=True)
    res = recommend(active_rooms(), it, cur_watered())
    if not res.top:
        st.error(f"추천할 방이 없어요. {res.no_candidate_reason}")
        st.info("조건을 직접 바꿔서 다시 찾아볼까요? 제외 조건은 자동으로 풀지 않아요.")
    for rank, s in enumerate(res.top, 1):
        room_card(s.room, via=f"짝꿍 추천 {rank}위", back="recommend", scored=s, rank=rank)
    render_evidence(it, res)
    with st.expander("조건 직접 수정", expanded=not res.top):
        intent_editor(it)
    if not t:
        with st.expander("예시 A·B·새 문장 검증 (기존 6개 방 · 동일한 초기 데이터)"):
            render_comparison()


def render_comparison() -> None:
    if not ss.case_runs:
        st.caption("예시 A·B와 새 문장을 각각 실행하면 여기서 결과를 나란히 비교해요. (기존 6개 방 기준)")
        return
    table = {r["id"]: {"ID": r["id"], "방": r["name"]} for r in ROOMS}
    checks = []
    for case in CASES:
        run = ss.case_runs.get(case["id"])
        key = f"새 문장 {case['id']}" if case["id"] in ("C", "D") else f"예시 {case['id']}"
        if not run:
            for row in table.values():
                row[key] = "미실행"
            continue
        res = recommend(ROOMS, Intent(**run["intent"]), set())  # 세션 물주기와 무관한 초기 상태
        top_ids = [s.room["id"] for s in res.top]
        for s in res.ranked:
            mark = f"{top_ids.index(s.room['id']) + 1}위 · " if s.room["id"] in top_ids else ""
            table[s.room["id"]][key] = f"{mark}{s.score}점"
        for e in res.excluded:
            table[e.room["id"]][key] = "✕ " + " · ".join(e.reasons)
        got = [{"id": s.room["id"], "score": s.score} for s in res.top]
        exx = case["expected_exclusion_example"]
        ex_ok = any(e.room["id"] == exx["id"] and exx["reason"] in e.reasons for e in res.excluded)
        ok = got == case["expected_top"] and ex_ok and run["intent"] == case["expected_intent"]
        checks.append((key, ok, run["source"]))
    st.dataframe(list(table.values()), hide_index=True, width="stretch")
    for key, ok, src in checks:
        (st.success if ok else st.error)(
            f"{key}: 기대값(의도·상위 2개·점수·제외 사례) {'일치' if ok else '불일치'} — {src}")


# ---------------------------------------------------------------- 3. 직접 둘러보기 (AI 없음)
def screen_explore() -> None:
    trial_banner()
    t = running()
    rooms = active_rooms()
    if t:   # 측정 중: 시행마다 섞은 노출 순서(기록됨)
        rooms = [ROOM_BY_ID[i] for i in t["exposure"]] or rooms
    else:
        st.button("← 내 방으로", key="exp_home", on_click=go, args=("home",))
    st.subheader("🏘️ 이웃 방 둘러보기")
    st.caption(f"AI 순위나 추천 이유 없이, 방 {len(rooms)}곳의 분위기·소품·물주기 상태를 직접 보고 골라요.")
    cols = st.columns(2)
    for i, room in enumerate(rooms):
        with cols[i % 2]:
            room_card(room, via="직접 탐색", back="explore", stacked=True)


# ---------------------------------------------------------------- 4. 이웃 방
def screen_room() -> None:
    trial_banner()
    t = live()
    room = ROOM_BY_ID[ss.visit_id]
    watered = cur_watered()
    already = room["id"] in watered
    st.caption(f"모의 방문 · {ss.visit_via}(으)로 도착 · 바닥을 눌러 캐릭터를 움직여요")
    if NO_STAGE:
        st.markdown(scene_html(room["id"], f"{room['name']}(자체 제작 그림)"), unsafe_allow_html=True)
        if can_water_now(room, watered):
            st.button("🌷 꽃에 물주기", key="water_btn", type="primary", width="stretch", on_click=do_water)
    else:
        nonce = f"v{ss.visit_seq}"
        event = room_stage(room, can_water=bool(room["can_water"]), already=already, nonce=nonce, key=f"stage_{nonce}")
        if event and event.get("event") == "watered" and event.get("nonce") == nonce and not already:
            do_water()
            st.rerun()
    st.markdown(room_info_html(room, watered), unsafe_allow_html=True)

    if t and t["status"] == "watered":
        st.markdown(f'<div class="done">💧 물주기 완료! · {esc(t["chosen"])} · 전체 {t["elapsed"]:.1f}초</div>',
                    unsafe_allow_html=True)
        st.button("돌아가서 기록하기", key="room_to_lab", type="primary", width="stretch", on_click=go, args=("lab",))
        return
    if already:
        if t:
            st.warning("물을 줬어요. 그런데 이 방은 과제의 필수 조건과 맞지 않아요. 돌아가서 다른 방을 찾아 주세요.")
        else:
            st.markdown(f'<div class="done">💧 물주기 완료! 꽃이 활짝 피었어요 🌼<br>모의 코인 {ss.coins - 1} → {ss.coins} · '
                        '첫 물주기 퀘스트 완료 ✅</div>', unsafe_allow_html=True)
            if ss.celebrate:
                st.toast("물주기 완료! 🌷")
                ss.celebrate = False
            st.caption("이 방은 이번 세션에서 다시 물을 줄 수 없어요. 돌아가면 방 상태가 ‘이미 물을 줌’으로 바뀌어 있어요.")
    elif not room["can_water"]:
        st.error("이 방은 지금 물을 줄 수 없어요. 돌아가서 다른 방을 골라 주세요.")

    back_label = {"recommend": "← 추천 목록으로 돌아가기", "explore": "← 방 목록으로 돌아가기", "home": "← 내 방으로 돌아가기"}[ss.back]
    c1, c2 = st.columns(2)
    c1.button(back_label, key="room_back", width="stretch", on_click=go, args=(ss.back,))
    if not t and ss.back != "home":
        c2.button("내 방으로", key="room_home", width="stretch", on_click=go, args=("home",))

    with st.expander("이 방의 데이터 출처 (도감 참조 / 가상 배치)"):
        st.markdown(f"**가상 배치·상태(이 데모가 정함)** — {esc(room['note'])}")
        for p in room["props"]:
            src = f" · 도감 테마 [{p['theme_name']}]({p['catalog_url']})" if p.get("catalog_url") else ""
            st.markdown(f"- 소품 {prop_label(p)} ({p['category'] or '분류 확인 필요'}){src}")
        if room["scene_refs"]:
            st.markdown("**배경 참고(공식 한국 도감 참조, 그림은 자체 제작)**")
            for p in room["scene_refs"]:
                st.markdown(f"- {p['role']}: {prop_label(p)}")
        rep_ = "대표 방(전용 배경)" if room["id"] in REPRESENTATIVE else "공통 스타일 배경"
        st.caption(f"방 그림·캐릭터·화분: 자체 제작 · {rep_}. 공식 이미지는 내장하지 않고 도감 링크로만 참조합니다.")


# ---------------------------------------------------------------- 5. 비교 실험
def finish_trial(t: dict) -> None:
    lab = ss.lab
    row = ex.to_row(t, participant=lab["participant"], kind=lab["kind"], session_id=lab["session_id"])
    ex.append_row(row)
    lab["rows"].append(row)
    t["status"] = "recorded"
    lab["idx"] += 1
    clear_request()


def start_trial() -> None:
    t = trial()
    clear_request()
    ids = [r["id"] for r in ROOMS18]
    exposure = ex.exposure_order(ids, f"{ss.lab['session_id']}-{t['order']}") if t["method"] == ex.METHOD_DIRECT else []
    ex.start(t, n_rooms=len(ids), exposure=exposure)
    go("explore" if t["method"] == ex.METHOD_DIRECT else "recommend")


def lab_setup() -> None:
    st.markdown(f"같은 가상 방 **{len(ROOMS18)}곳**에서 **직접 탐색**과 **AI 추천**을 한 번씩, 서로 다른 과제로 수행해요. "
                "방을 찾는 방법만 다르고, 방에 들어간 뒤의 이동·물주기는 같아요. ‘시작’부터 조건에 맞는 방의 물주기 완료까지 "
                "서버가 시간을 재고, 처음 연 방이 조건에 맞았는지와 열어 본 방 수를 남깁니다.")
    rows = [r for r in ex.read_rows() if r["실험 버전"] == ex.VERSION and r["기록 구분"] == ex.KIND_MEASURED]
    firsts = [r["탐색 방식"] for r in rows if str(r["진행 순서"]) == "1"]
    n_direct, n_ai = firsts.count(ex.METHOD_DIRECT), firsts.count(ex.METHOD_AI)
    with st.form("lab_setup"):
        participant = st.text_input("참가자 코드 (이름 대신 P1, P2처럼)", key="lab_participant")
        kind = st.radio("기록 구분", [ex.KIND_MEASURED, ex.KIND_DEV], index=None, key="lab_kind", horizontal=True,
                        help="개발·자동 실행은 ‘작동 확인’으로 남기고 실측 요약에서 제외합니다.")
        first_method = st.radio("먼저 할 방식", [ex.METHOD_DIRECT, ex.METHOD_AI], index=1 if n_direct > n_ai else 0,
                                key="lab_first", horizontal=True,
                                help=f"순서 균형용. 지금까지 v2 실측: 직접 먼저 {n_direct}명, AI 먼저 {n_ai}명")
        task_set = st.radio("과제 세트", list(ex.TASK_SETS), key="lab_set", horizontal=True,
                            help="복합 세트는 조건 3개짜리 과제 2개(난이도 비슷). 단순 세트는 조건 1개짜리 2개.")
        swap = st.checkbox("과제 순서 바꾸기 (세트의 두 번째 과제를 먼저)", key="lab_swap")
        st.caption(" / ".join(f"{name}: " + " + ".join(ex.TASKS[i]["title"] for i in ids) for name, ids in ex.TASK_SETS.items()))
        if st.form_submit_button("실험 준비", type="primary"):
            if not participant.strip() or kind is None:
                st.warning("참가자 코드와 기록 구분을 정해 주세요.")
            else:
                ss.lab = {"participant": participant.strip(), "kind": kind, "session_id": uuid.uuid4().hex[:6],
                          "trials": [ex.new_trial(s_) for s_ in ex.plan(first_method, task_set, swap)], "idx": 0, "rows": []}
                st.rerun()


def lab_intro(t: dict) -> None:
    task = ex.TASKS[t["task_id"]]
    how = (f"방 {len(ROOMS18)}곳의 목록에서 분위기·소품·물주기 상태를 직접 보고 고릅니다. AI 추천은 나오지 않아요."
           if t["method"] == ex.METHOD_DIRECT else
           "짝꿍에게 원하는 방을 한 줄로 말하고, 추천 카드와 이유를 보고 고릅니다.")
    st.markdown(f"#### {t['order']}번째 과제 · {t['method']}")
    st.markdown(f'<div class="task"><b>과제 {esc(task["id"])}</b> ({esc(task["kind"])})<br>{esc(task["text"])}</div>',
                unsafe_allow_html=True)
    st.caption(f"{how} 과제를 다 읽었으면 시작을 누르세요. 방에 들어가면 바닥을 눌러 화분 가까이로 간 뒤 물을 주면 끝나요. "
               "방을 잘못 골랐다면 돌아가서 다시 고를 수 있고, 그 시간도 포함돼요.")
    st.button("시작", key="lab_start", type="primary", width="stretch", on_click=start_trial)


def lab_rating(t: dict) -> None:
    task = ex.TASKS[t["task_id"]]
    st.markdown(f'<div class="done">💧 물주기 완료! · {esc(t["chosen"])} · 전체 {t["elapsed"]:.1f}초 · 열어 본 방 {len(t["visit_ids"])}곳</div>',
                unsafe_allow_html=True)
    room = next(r for r in ROOMS18 if r["name"] == t["chosen"])
    st.markdown("필수 조건 판정(코드): " + " ".join(chip(("✓ " if ok else "✗ ") + label, "ok" if ok else "ex")
                                               for label, ok in ex.must_checks(task, room)), unsafe_allow_html=True)
    with st.form("lab_rating"):
        rating = st.radio("고른 방이 내가 원한 방(분위기·취향)과 얼마나 맞았나요?", [1, 2, 3, 4, 5], index=None,
                          key=f"lab_rate_{t['order']}", horizontal=True,
                          format_func=lambda n: {1: "1 전혀", 2: "2", 3: "3 보통", 4: "4", 5: "5 매우"}[n])
        if st.form_submit_button("기록하기", type="primary"):
            if rating is None:
                st.warning("1~5점 중 하나를 골라 주세요.")
            else:
                t["rating"] = rating
                finish_trial(t)
                st.rerun()


def lab_records() -> None:
    rows = ex.read_rows()
    v2 = [r for r in rows if r["실험 버전"] == ex.VERSION]
    v1 = [r for r in rows if r["실험 버전"] != ex.VERSION]
    st.markdown(f"##### 실측 요약 · {ex.VERSION} (참가자 실측만)")
    st.dataframe(ex.summarize(rows), hide_index=True, width="stretch")
    if not any(r["기록 구분"] == ex.KIND_MEASURED for r in v2):
        st.info("이 실험(18개 방)에서 참가자가 직접 수행한 기록이 아직 없어요 — 실측 수치는 **측정 대기**입니다.")
    if v1:
        with st.expander(f"이전 실험 요약 · {ex.VERSION_V1} (보존, 위 요약에 섞지 않음)"):
            st.dataframe(ex.summarize(rows, ex.VERSION_V1), hide_index=True, width="stretch")
            st.caption("방 6곳, 방 안 이동 없이 버튼으로 물주기를 하던 때의 기록입니다. 첫 방문 성공 여부는 당시 기록하지 않았습니다.")
    n_meas = sum(r["기록 구분"] == ex.KIND_MEASURED for r in rows)
    with st.expander(f"전체 기록 {len(rows)}건 (실측 {n_meas} · 작동 확인 {len(rows) - n_meas})", expanded=bool(rows)):
        if rows:
            st.dataframe(rows, hide_index=True, width="stretch")
            st.download_button("CSV 내려받기", ex.to_csv_bytes(rows), file_name="experiment_log.csv", mime="text/csv")
            st.caption("‘작동 확인’ 행은 개발·자동 실행에서 나온 시간이며 비교 결과로 쓰지 않습니다. "
                       f"서버 파일: `{ex.log_path().name}` (배포 환경에서는 재시작 시 지워질 수 있어 CSV로 내려받아 두세요.)")


def end_lab() -> None:
    ss.lab = None
    clear_request()
    go("home")


def screen_lab() -> None:
    st.subheader("🧪 직접 탐색 vs AI 추천 비교")
    lab = ss.lab
    t = trial()
    if lab is None:
        st.button("← 내 방으로", key="lab_home", on_click=go, args=("home",))
        lab_setup()
    elif t is None:
        st.success(f"두 과제를 모두 마쳤어요. 참가자 {lab['participant']} · {lab['kind']}")
        st.dataframe([{k: str(v) for k, v in r.items()} for r in lab["rows"]], hide_index=True, width="stretch")
        st.button("실험 마치고 내 방으로", key="lab_done", type="primary", on_click=end_lab)
    elif t["status"] == "ready":
        st.caption(f"참가자 {lab['participant']} · {lab['kind']}")
        lab_intro(t)
        if lab["rows"]:
            st.dataframe([{k: str(v) for k, v in r.items()} for r in lab["rows"]], hide_index=True, width="stretch")
    elif t["status"] == "watered":
        lab_rating(t)
    else:  # running 중에 이 화면으로 온 경우
        trial_banner()
        st.button("과제로 돌아가기", key="lab_resume", on_click=go,
                  args=("explore" if t["method"] == ex.METHOD_DIRECT else "recommend",))
    st.divider()
    lab_records()



{"home": screen_home, "recommend": screen_recommend, "explore": screen_explore, "room": screen_room,
 "lab": screen_lab}[ss.screen]()
